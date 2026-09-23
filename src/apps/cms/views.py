import copy
import csv
import json
import uuid
from io import StringIO
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.cache import patch_cache_control, patch_vary_headers
from django.utils.text import slugify
from rest_framework import filters, pagination, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.tenants.capabilities import (
    ROLE_ACTION_CHOICES,
    ROLE_CHOICES,
    public_request_allowed,
    public_resource_allowed,
    role_permissions_for,
    role_permissions_from_selections,
    role_policy_selection,
)
from apps.tenants.context import tenant_context
from apps.tenants.databases import register_tenant_database
from apps.tenants.domains import normalize_hostname, runtime_url
from apps.tenants.experiences import (
    public_experience_catalogue,
    validate_experience,
    validate_published_experience,
)
from apps.tenants.models import TenantDomain, TenantSite
from apps.tenants.modules import MODULE_CATALOG
from apps.tenants.site_manifest import build_site_manifest
from apps.tenants.site_snapshots import create_published_site_snapshot
from apps.tenants.theme import validate_site_theme
from apps.users.models import CustomUser

from .analytics import analytics_summary
from .audit import delete_record_context, move_record_context, record_activity
from .hero_validation import hero_source_error
from .media import (
    MEDIA_PRESETS,
    collect_media_ids,
    media_public_approval_error,
    media_preset_warnings,
    media_rights_error,
    media_rights_warnings,
    media_usage,
    public_media_dto,
    replace_site_media_placement,
    site_media_placement_targets,
)
from .models import (
    CmsRecordActivity,
    CmsRecordAttachment,
    CmsRecordNote,
    CmsRecordTag,
    CmsTag,
    MediaBlock,
    Navigation,
    Page,
    Post,
    TenantMember,
    TenantRole,
)
from .module_api import (
    CANONICAL_RESOURCE_PATHS,
    MODULE_APIS,
    module_api_payload,
    resource_transition_timestamp,
    resource_workflow,
)
from .permissions import (
    HasResourceAction,
    IsPlatformDeveloper,
    IsTenantAdmin,
    IsTenantEditor,
    IsTenantViewer,
    PublicReadOrResourceAction,
    TenantAdminAPIContentPermission,
    has_tenant_action,
    require_lifecycle_action,
    require_tenant_action,
)
from .public_site import public_site_feature_payloads
from .resource_models import (
    AnalyticsEvents,
    AttendanceRecords,
    DocumentVersions,
    StockMovements,
    resource_model,
)
from .resource_serializers import (
    AttendanceRecordsSerializer,
    DocumentVersionsSerializer,
    StockMovementsSerializer,
    resource_serializer,
)
from .serializers import (
    AcceptTenantInvitationSerializer,
    CmsRecordActivitySerializer,
    CmsRecordAttachmentSerializer,
    CmsRecordNoteSerializer,
    CmsRecordTagSerializer,
    MediaBlockSerializer,
    NavigationSerializer,
    PageSerializer,
    PostSerializer,
    TenantMemberSerializer,
    TenantPasswordResetConfirmSerializer,
    TenantPasswordResetRequestSerializer,
    TenantRolePolicySerializer,
    TenantTokenObtainPairSerializer,
    TenantTokenRefreshSerializer,
)
from .throttling import (
    RATE_LIMIT_POLICIES,
    AdminMutationThrottle,
    AuthenticationThrottle,
    InvitationThrottle,
    PasswordRecoveryThrottle,
    PublicReadThrottle,
    TenantClientThrottle,
)
from .workflows import run_connected_workflow


def enabled_module_contract(request, module_key):
    if module_key not in MODULE_CATALOG or not request.tenant.has_module(module_key):
        raise NotFound("This module is not enabled for the tenant.")
    return MODULE_APIS[module_key]


class AdminActivityPagination(pagination.PageNumberPagination):
    page_size = 30
    page_size_query_param = "page_size"
    max_page_size = 100


class AdminActivityView(APIView):
    """Tenant-scoped, permission-aware audit history for the admin workspace."""

    permission_classes = [TenantAdminAPIContentPermission]
    throttle_classes = [TenantClientThrottle]

    def get(self, request):
        resource_paths = list(
            CmsRecordActivity.objects.values_list("resource_path", flat=True).distinct()
        )
        allowed_paths = [
            resource_path
            for resource_path in resource_paths
            if has_tenant_action(request, resource_path, "view")
            and (
                resource_path != "members"
                or IsTenantAdmin().has_permission(request, self)
            )
        ]
        queryset = CmsRecordActivity.objects.filter(resource_path__in=allowed_paths)

        facets = {
            "resource_paths": sorted(allowed_paths),
            "events": sorted(
                queryset.values_list("event", flat=True).distinct()
            ),
            "actors": sorted(
                actor
                for actor in queryset.exclude(actor_email="")
                .values_list("actor_email", flat=True)
                .distinct()
            ),
        }

        search = str(request.query_params.get("search", "")).strip()
        if search:
            queryset = queryset.filter(
                Q(resource_path__icontains=search)
                | Q(record_slug__icontains=search)
                | Q(event__icontains=search)
                | Q(actor_email__icontains=search)
            )
        for field in ("resource_path", "event", "actor_email"):
            value = str(request.query_params.get(field, "")).strip()
            if value:
                queryset = queryset.filter(**{field: value})

        paginator = AdminActivityPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        response = paginator.get_paginated_response(
            CmsRecordActivitySerializer(page, many=True).data
        )
        response.data["facets"] = facets
        return response


class AnalyticsSummaryView(APIView):
    """Tenant-scoped traffic and conversion metrics for the CMS dashboard."""

    permission_classes = [IsTenantViewer]
    throttle_classes = [TenantClientThrottle]

    def get(self, request):
        enabled_module_contract(request, "analytics")
        try:
            days = int(request.query_params.get("days", 30))
        except (TypeError, ValueError):
            raise ValidationError({"days": "Use 7, 30, 90, 180, or 365."})
        if days not in {7, 30, 90, 180, 365}:
            raise ValidationError({"days": "Use 7, 30, 90, 180, or 365."})
        response = Response(
            analytics_summary(
                AnalyticsEvents.objects.all(), days, request.tenant.enabled_modules
            )
        )
        patch_cache_control(response, private=True, no_store=True)
        return response


def checked_resource(
    request, module_key=None, resource_type=None, capability=None, resource_path=None
):
    if resource_path:
        try:
            module_key, resource_type = CANONICAL_RESOURCE_PATHS[resource_path]
        except KeyError as exc:
            raise NotFound("This resource is not available for the tenant.") from exc
    contract = enabled_module_contract(request, module_key)
    if resource_type not in contract.resources or resource_type in contract.dedicated:
        raise NotFound("This resource is not available at this endpoint.")
    if capability and resource_type not in getattr(contract, capability):
        raise NotFound("This resource is not available to the public site.")
    if capability in {"public_read", "public_create"} and not public_resource_allowed(
        request.tenant,
        module_key,
        resource_type,
        "read" if capability == "public_read" else "create",
    ):
        raise NotFound("This resource is not available to the public site.")
    return module_key, resource_type, contract


def contextual_resource(request, resource_path, record_slug):
    """Resolve an enabled concrete module record for shared staff tooling."""

    try:
        module_key, resource_type = CANONICAL_RESOURCE_PATHS[resource_path]
        model = resource_model(module_key, resource_type)
    except (KeyError, ValueError) as exc:
        raise NotFound("Shared record tools are not available for this resource.") from exc
    enabled_module_contract(request, module_key)
    try:
        record = model.objects.get(slug=record_slug)
    except model.DoesNotExist as exc:
        raise NotFound("The resource record does not exist.") from exc
    return record


class TenantTokenObtainPairView(TokenObtainPairView):
    serializer_class = TenantTokenObtainPairSerializer
    throttle_classes = [AuthenticationThrottle]


class RateLimitPolicyView(APIView):
    """Expose the current public API throttling contract."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        return Response(
            {
                "detail": "Rate limits are enforced per tenant and user or visitor IP.",
                "limits": RATE_LIMIT_POLICIES,
                "rate_limited_response": {
                    "status": 429,
                    "code": "rate_limited",
                    "headers": [
                        "Retry-After",
                        "X-RateLimit-Scope",
                        "X-RateLimit-Limit",
                    ],
                },
            }
        )


class TenantTokenRefreshView(TokenRefreshView):
    serializer_class = TenantTokenRefreshSerializer
    throttle_classes = [AuthenticationThrottle]


class AcceptTenantInvitationView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [InvitationThrottle]

    def post(self, request):
        serializer = AcceptTenantInvitationSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        return Response(serializer.save(), status=status.HTTP_200_OK)


class TenantPasswordResetRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordRecoveryThrottle]

    def post(self, request):
        serializer = TenantPasswordResetRequestSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "If that account exists, a password reset email was sent."},
            status=status.HTTP_200_OK,
        )


class TenantPasswordResetConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordRecoveryThrottle]

    def post(self, request):
        serializer = TenantPasswordResetConfirmSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": "Your password has been updated."},
            status=status.HTTP_200_OK,
        )


class TenantAdminConfigView(APIView):
    """Public, non-secret runtime branding for the canonical admin app."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        tenant = request.tenant
        public_domain = (
            tenant.domains.filter(
                kind=TenantDomain.CUSTOM, is_verified=True
            ).order_by("-is_primary", "hostname").first()
            or tenant.domains.filter(
                kind=TenantDomain.DEMO, is_verified=True
            ).order_by("-is_primary", "hostname").first()
        )
        response = Response(
            {
                "tenant_key": tenant.tenant_key,
                "name": tenant.name,
                "admin_theme": tenant.admin_theme,
                "module_preset": tenant.module_preset,
                "enabled_modules": tenant.enabled_modules,
                "experience_catalogue": public_experience_catalogue(),
                "site_experience": tenant.site_experience,
                "site_draft_experience": tenant.site_draft_experience,
                "sidebar_navigation": tenant.sidebar_navigation,
                "dashboard_widgets": tenant.dashboard_widgets,
                "public_site_url": (
                    runtime_url(public_domain.hostname, local_port=3000)
                    if public_domain
                    else None
                ),
            }
        )
        patch_cache_control(response, private=True, no_store=True)
        patch_vary_headers(response, ("X-Tenant-Key",))
        return response


class PublicSiteManifestView(APIView):
    """Resolve a verified hostname for the shared public consumer frontend."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        hostname = normalize_hostname(request.query_params.get("hostname", ""))
        if not hostname:
            raise ValidationError({"hostname": "A valid hostname is required."})
        mapping = (
            TenantDomain.objects.using("default")
            .select_related("tenant")
            .filter(
                hostname=hostname,
                is_verified=True,
                tenant__is_active=True,
            )
            .first()
        )
        if not mapping:
            raise NotFound("No active public site is mapped to this hostname.")
        if mapping.kind == TenantDomain.ADMIN:
            raise NotFound("This hostname is not a public consumer site.")
        preview = False
        preview_token = request.query_params.get("preview", "")
        if preview_token:
            try:
                preview_data = signing.loads(preview_token, salt="site-preview", max_age=3600)
                preview = preview_data.get("tenant_key") == mapping.tenant.tenant_key
            except signing.BadSignature:
                raise ValidationError({"preview": "This preview link is invalid or expired."})
        access_token = request.headers.get("X-Site-Access", "")
        access_granted = False
        if access_token:
            try:
                access_data = signing.loads(access_token, salt="site-access", max_age=60 * 60 * 24 * 30)
                access_granted = (
                    access_data.get("tenant_key") == mapping.tenant.tenant_key
                    and access_data.get("version") == mapping.tenant.site_access_version
                )
            except signing.BadSignature:
                access_granted = False
        if mapping.tenant.site_access != "public" and not preview and not access_granted:
            return Response(
                {"detail": "This site requires access before its public manifest can be read.", "access": mapping.tenant.site_access},
                status=status.HTTP_403_FORBIDDEN,
            )
        response = Response(build_site_manifest(mapping.tenant, preview=preview))
        if preview or mapping.tenant.site_access != "public" or access_token:
            patch_cache_control(response, private=True, no_store=True)
        else:
            patch_cache_control(response, public=True, max_age=60, s_maxage=300, stale_while_revalidate=60)
        patch_vary_headers(response, ("Host",))
        return response


class PublicSiteAccessView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def post(self, request):
        hostname = normalize_hostname(request.data.get("hostname", ""))
        mapping = TenantDomain.objects.using("default").select_related("tenant").filter(
            hostname=hostname, is_verified=True, tenant__is_active=True
        ).exclude(kind=TenantDomain.ADMIN).first()
        if not mapping:
            raise NotFound("No active public site is mapped to this hostname.")
        tenant = mapping.tenant
        password = request.data.get("password", "")
        if tenant.site_access == "password_protected":
            valid = bool(tenant.site_password_hash and check_password(password, tenant.site_password_hash))
        elif tenant.site_access in {"authenticated", "invite_only"}:
            user = CustomUser.objects.using("default").filter(email__iexact=request.data.get("email", ""), is_active=True).first()
            alias = register_tenant_database(tenant.tenant_key)
            with tenant_context(tenant.tenant_key):
                member = TenantMember.objects.using(alias).filter(email__iexact=user.email, is_active=True).first() if user else None
            valid = bool(user and member and user.check_password(password))
        else:
            raise ValidationError({"detail": "This site does not require an access grant."})
        if not valid:
            return Response({"detail": "The supplied credentials are incorrect."}, status=status.HTTP_403_FORBIDDEN)
        token = signing.dumps(
            {"tenant_key": tenant.tenant_key, "version": tenant.site_access_version},
            salt="site-access",
        )
        return Response({"access_token": token})


class SiteBuilderView(APIView):
    """Tenant-admin managed public-site configuration for the shared renderer."""

    permission_classes = [IsPlatformDeveloper]
    throttle_classes = [TenantClientThrottle, AdminMutationThrottle]

    def get(self, request):
        tenant = request.tenant
        return Response(self._payload(tenant))

    def patch(self, request):
        tenant = request.tenant
        fields = ("site_layout", "site_seo", "site_footer", "site_hero", "site_theme", "site_experience", "site_access")
        changes = {key: request.data[key] for key in fields if key in request.data}
        for key in ("site_layout", "site_seo", "site_footer", "site_hero", "site_theme"):
            if key in changes and not isinstance(changes[key], dict):
                raise ValidationError({key: "This value must be a JSON object."})
        if "site_layout" in changes:
            self._validate_layout(changes["site_layout"])
        if "site_hero" in changes:
            self._validate_hero(changes["site_hero"])
        if {"site_layout", "site_hero"}.intersection(changes):
            self._validate_media_references(
                tenant,
                changes.get("site_layout", tenant.site_draft_layout or tenant.site_layout),
                changes.get("site_hero", tenant.site_draft_hero or tenant.site_hero),
            )
        if "site_theme" in changes:
            changes["site_theme"] = validate_site_theme(
                changes["site_theme"],
                tenant.site_draft_theme or tenant.site_theme,
            )
        if "site_experience" in changes:
            try:
                changes["site_experience"] = validate_experience(changes["site_experience"], allow_unshipped=True)
            except ValueError as exc:
                raise ValidationError({"site_experience": str(exc)}) from exc
        if "site_access" in changes and changes["site_access"] not in {
            "public", "password_protected", "authenticated", "invite_only"
        }:
            raise ValidationError({"site_access": "Unsupported site access policy."})
        update_fields = []
        for key, value in changes.items():
            target = f"site_draft_{key.removeprefix('site_')}" if key not in {"site_access"} else key
            setattr(tenant, target, value)
            update_fields.append(target)
        password = request.data.get("site_password")
        if password is not None:
            if password and len(password) < 8:
                raise ValidationError({"site_password": "Use at least 8 characters."})
            tenant.site_password_hash = make_password(password) if password else ""
            tenant.site_access_version += 1
            update_fields.extend(["site_password_hash", "site_access_version"])
        if update_fields:
            tenant.save(using="default", update_fields=[*update_fields, "updated_at"])
        return Response(self._payload(tenant))

    @staticmethod
    def _validate_layout(layout):
        pages = layout.get("pages", {})
        if not isinstance(pages, dict):
            raise ValidationError({"site_layout": "pages must be an object keyed by URL path."})
        navigation = layout.get("navigation", {})
        if not isinstance(navigation, dict):
            raise ValidationError({"site_layout": "navigation must be an object."})
        if "directory_enabled" in navigation and not isinstance(
            navigation["directory_enabled"], bool
        ):
            raise ValidationError(
                {"site_layout": "navigation directory_enabled must be true or false."}
            )
        for path, page in pages.items():
            if not isinstance(path, str) or not path.startswith("/") or not isinstance(page, dict):
                raise ValidationError({"site_layout": "Every page must use an absolute path and object value."})
            for key in ("enabled", "show_read", "show_create", "show_in_navigation"):
                if key in page and not isinstance(page[key], bool):
                    raise ValidationError({"site_layout": f"{path} {key} must be true or false."})
            for key in ("title", "description", "navigation_label"):
                if key in page and not isinstance(page[key], str):
                    raise ValidationError({"site_layout": f"{path} {key} must be text."})
            if "seo" in page and not isinstance(page["seo"], dict):
                raise ValidationError({"site_layout": f"{path} seo must be an object."})
            sections = page.get("sections", [])
            if not isinstance(sections, list):
                raise ValidationError({"site_layout": f"{path} sections must be a list."})
            ids = set()
            for section in sections:
                if not isinstance(section, dict) or not isinstance(section.get("id"), str) or not isinstance(section.get("type"), str):
                    raise ValidationError({"site_layout": f"Every {path} section needs string id and type values."})
                if section["id"] in ids:
                    raise ValidationError({"site_layout": f"Section id {section['id']} is duplicated on {path}."})
                ids.add(section["id"])

    @staticmethod
    def _validate_hero(hero):
        if hero.get("mode", "standard") not in {"standard", "custom"}:
            raise ValidationError({"site_hero": "mode must be standard or custom."})
        for key in ("eyebrow", "title", "body", "image_url", "image_alt", "cta_label", "cta_href", "bundle_url", "variant", "source"):
            if key in hero and not isinstance(hero[key], str):
                raise ValidationError({"site_hero": f"{key} must be text."})
        if len(hero.get("source", "").encode("utf-8")) > 250_000:
            raise ValidationError({"site_hero": "Sandbox source must be 250 KB or smaller."})
        for key in ("image_url", "bundle_url"):
            value = hero.get(key, "")
            if value and urlsplit(value).scheme != "https":
                raise ValidationError({"site_hero": f"{key} must use HTTPS."})
        href = hero.get("cta_href", "")
        if href and not (href.startswith("/") and not href.startswith("//")) and urlsplit(href).scheme != "https":
            raise ValidationError({"site_hero": "cta_href must be a same-site path or HTTPS URL."})
        height = hero.get("height", 520)
        if not isinstance(height, int) or not 320 <= height <= 900:
            raise ValidationError({"site_hero": "height must be between 320 and 900 pixels."})

    @classmethod
    def _validate_hero_for_publish(cls, hero):
        cls._validate_hero(hero)
        if hero.get("mode", "standard") != "custom":
            return
        if error := hero_source_error(hero.get("source", "")):
            raise ValidationError({"site_hero": error})

    @staticmethod
    def _validate_media_references(tenant, *values):
        media_ids = set().union(*(collect_media_ids(value) for value in values))
        if not media_ids:
            return
        alias = register_tenant_database(tenant.tenant_key)
        with tenant_context(tenant.tenant_key):
            media = {
                str(item.asset_id): item
                for item in MediaBlock.objects.using(alias).filter(
                    asset_id__in=media_ids,
                    status=MediaBlock.STATUS_ACTIVE,
                )
            }
        missing = sorted(media_ids - set(media))
        if missing:
            raise ValidationError(
                {"media": f"Unknown media asset IDs: {', '.join(missing)}."}
            )
        non_images = sorted(
            asset_id
            for asset_id, item in media.items()
            if not isinstance(item.metadata, dict)
            or item.metadata.get("kind") != "image"
        )
        if non_images:
            raise ValidationError(
                {"media": f"These placements require images: {', '.join(non_images)}."}
            )
        rights_errors = {
            asset_id: error
            for asset_id, item in media.items()
            if (error := media_rights_error(item))
        }
        if rights_errors:
            raise ValidationError(
                {
                    "media": "; ".join(
                        f"{asset_id}: {error}"
                        for asset_id, error in sorted(rights_errors.items())
                    )
                }
            )

    def post(self, request):
        tenant = request.tenant
        action = request.data.get("action")
        if action == "preview":
            token = signing.dumps({"tenant_key": tenant.tenant_key}, salt="site-preview")
            domain = tenant.domains.filter(kind=TenantDomain.DEMO, is_verified=True).values_list("hostname", flat=True).first()
            if not domain:
                raise ValidationError({"detail": "Add a verified demo domain before previewing."})
            return Response({"preview_url": f"http{'s' if not settings.DEBUG else ''}://{domain}{':3000' if settings.DEBUG else ''}/?preview={token}"})
        if action != "publish":
            raise ValidationError({"action": "Use preview or publish."})
        with transaction.atomic(using="default"):
            tenant = TenantSite.objects.using("default").select_for_update().get(
                pk=request.tenant.pk
            )
            try:
                validate_published_experience(
                    tenant.site_draft_experience, previous=tenant.site_experience
                )
            except ValueError as exc:
                raise ValidationError({"site_experience": str(exc)}) from exc
            self._validate_hero_for_publish(tenant.site_draft_hero)
            self._validate_media_references(
                tenant, tenant.site_draft_layout, tenant.site_draft_hero
            )
            for suffix in ("layout", "seo", "footer", "hero", "theme", "experience"):
                setattr(tenant, f"site_{suffix}", getattr(tenant, f"site_draft_{suffix}"))
            tenant.save(using="default", update_fields=["site_layout", "site_seo", "site_footer", "site_hero", "site_theme", "site_experience", "updated_at"])
            create_published_site_snapshot(tenant, request.user)
        return Response(self._payload(tenant))

    @staticmethod
    def _configuration_diff(tenant, draft_layout):
        live_layout = tenant.site_layout if isinstance(tenant.site_layout, dict) else {}
        draft_layout = draft_layout if isinstance(draft_layout, dict) else {}
        live_pages = live_layout.get("pages", {})
        draft_pages = draft_layout.get("pages", {})
        if not isinstance(live_pages, dict):
            live_pages = {}
        if not isinstance(draft_pages, dict):
            draft_pages = {}

        def effective_routes(layout, pages):
            authored_routes = {
                path
                for path, page in pages.items()
                if isinstance(path, str)
                and isinstance(page, dict)
                and page.get("enabled") is not False
            }
            generated_routes = {
                feature["path"]
                for feature in public_site_feature_payloads(
                    tenant, layout, include_unavailable=True
                )
                if feature["enabled"]
            }
            return authored_routes | generated_routes

        live_routes = effective_routes(live_layout, live_pages)
        draft_routes = effective_routes(draft_layout, draft_pages)
        shared_authored_pages = {
            path
            for path in live_pages.keys() & draft_pages.keys()
            if isinstance(live_pages[path], dict) and isinstance(draft_pages[path], dict)
        }
        section_mappings = []
        for path in sorted(shared_authored_pages):
            live_sections = live_pages[path].get("sections", [])
            draft_sections = draft_pages[path].get("sections", [])
            live_by_id = {
                section.get("id"): section
                for section in live_sections
                if isinstance(section, dict) and isinstance(section.get("id"), str)
            }
            draft_by_id = {
                section.get("id"): section
                for section in draft_sections
                if isinstance(section, dict) and isinstance(section.get("id"), str)
            }
            if live_by_id != draft_by_id:
                section_mappings.append({
                    "path": path,
                    "retained": sorted(live_by_id.keys() & draft_by_id.keys()),
                    "added": sorted(draft_by_id.keys() - live_by_id.keys()),
                    "removed": sorted(live_by_id.keys() - draft_by_id.keys()),
                    "changed": sorted(
                        section_id
                        for section_id in live_by_id.keys() & draft_by_id.keys()
                        if live_by_id[section_id] != draft_by_id[section_id]
                    ),
                })
        fields = (
            ("site_experience", "experience"),
            ("site_theme", "theme"),
            ("site_layout", "page layout"),
            ("site_seo", "SEO"),
            ("site_footer", "footer"),
            ("site_hero", "hero"),
        )
        changed_fields = [
            {"key": key, "label": label}
            for key, label in fields
            if getattr(tenant, key)
            != (
                draft_layout
                if key == "site_layout"
                else getattr(tenant, f"site_draft_{key.removeprefix('site_')}")
                or getattr(tenant, key)
            )
        ]
        return {
            "changed_fields": changed_fields,
            "added_routes": sorted(draft_routes - live_routes),
            "removed_routes": sorted(live_routes - draft_routes),
            "section_mappings": section_mappings,
        }

    @staticmethod
    def _publication_diagnostics(tenant, layout):
        blockers = []

        def record_error(field, error):
            detail = getattr(error, "detail", None)
            if isinstance(detail, dict):
                for key, value in detail.items():
                    messages = value if isinstance(value, (list, tuple)) else [value]
                    blockers.extend(
                        {"field": str(key), "message": str(message)}
                        for message in messages
                    )
            else:
                blockers.append({"field": field, "message": str(detail or error)})

        validators = (
            ("site_experience", lambda: validate_published_experience(
                tenant.site_draft_experience, previous=tenant.site_experience
            )),
            ("site_layout", lambda: SiteBuilderView._validate_layout(layout)),
            ("site_hero", lambda: SiteBuilderView._validate_hero_for_publish(tenant.site_draft_hero or tenant.site_hero or {})),
            ("media", lambda: SiteBuilderView._validate_media_references(tenant, layout, tenant.site_draft_hero or tenant.site_hero or {})),
        )
        for field, validate in validators:
            try:
                validate()
            except (ValueError, ValidationError) as exc:
                record_error(field, exc)

        pages = layout.get("pages", {}) if isinstance(layout, dict) else {}
        page_paths = {
            path for path, page in pages.items()
            if isinstance(path, str) and isinstance(page, dict) and page.get("enabled") is not False
        } if isinstance(pages, dict) else set()
        features = public_site_feature_payloads(tenant, layout, include_unavailable=True)
        missing_page_capabilities = [
            {"path": path, "title": feature["title"], "module": feature["module"]}
            for feature in features
            for path in sorted({feature["configuredPath"], feature["path"]} & page_paths)
            if not feature["available"]
        ]
        return {
            "ready": not blockers,
            "blockers": blockers,
            "configured_routes_without_capabilities": missing_page_capabilities,
            "feature_inventory": [
                {
                    "path": feature["path"],
                    "title": feature["title"],
                    "module": feature["module"],
                    "module_enabled": feature["moduleEnabled"],
                    "available": feature["available"],
                }
                for feature in features
            ],
        }

    @staticmethod
    def _payload(tenant):
        layout = tenant.site_draft_layout or tenant.site_layout or {}
        if not isinstance(layout, dict):
            layout = {}
        configuration_diff = SiteBuilderView._configuration_diff(tenant, layout)
        publication_diagnostics = SiteBuilderView._publication_diagnostics(tenant, layout)
        return {
            "site": {"name": tenant.name, "tenant_key": tenant.tenant_key},
            "site_layout": layout,
            "site_seo": tenant.site_draft_seo or tenant.site_seo,
            "site_footer": tenant.site_draft_footer or tenant.site_footer,
            "site_hero": tenant.site_draft_hero or tenant.site_hero,
            "site_theme": tenant.site_draft_theme or tenant.site_theme or tenant.admin_theme,
            "site_experience": tenant.site_draft_experience or tenant.site_experience,
            "experience_catalogue": public_experience_catalogue(),
            "site_access": tenant.site_access,
            "has_site_password": bool(tenant.site_password_hash),
            "manifest_version": tenant.site_manifest_version,
            "site_features": public_site_feature_payloads(
                tenant, layout, include_unavailable=True
            ),
            "site_configuration_diff": configuration_diff,
            "site_publish_diagnostics": publication_diagnostics,
            "domains": [
                {"id": domain.id, "hostname": domain.hostname, "kind": domain.kind, "is_primary": domain.is_primary, "is_verified": domain.is_verified, "required_dns": ({"type": "CNAME", "name": domain.hostname, "value": settings.SHARED_CONSUMER_CNAME_TARGET} if domain.kind == TenantDomain.CUSTOM and settings.SHARED_CONSUMER_CNAME_TARGET else None)}
                for domain in tenant.domains.all()
            ],
        }


PLACEMENT_COMPARISON_FIELDS = (
    "alt",
    "alt_text",
    "caption",
    "decorative",
    "focal_point",
    "media_id",
    "preset",
)


class SiteMediaPlacementView(APIView):
    """Manage public image choices without exposing layout JSON or hero JSX."""

    permission_classes = [IsTenantViewer]
    throttle_classes = [TenantClientThrottle, AdminMutationThrottle]
    resource_path = "media"

    @staticmethod
    def _draft_values(tenant):
        return (
            copy.deepcopy(tenant.site_draft_layout or tenant.site_layout or {}),
            copy.deepcopy(tenant.site_draft_hero or tenant.site_hero or {}),
        )

    @classmethod
    def _payload(cls, tenant):
        layout, hero = cls._draft_values(tenant)
        targets = site_media_placement_targets(layout, hero)
        live_targets = site_media_placement_targets(
            tenant.site_layout or {}, tenant.site_hero or {}
        )
        media_ids = {
            str(item["target"].get("media_id"))
            for item in targets.values()
            if item["target"].get("media_id")
        }
        alias = register_tenant_database(tenant.tenant_key)
        with tenant_context(tenant.tenant_key):
            assets = {
                str(item.asset_id): public_media_dto(item)
                for item in MediaBlock.objects.using(alias).filter(
                    asset_id__in=media_ids,
                    status=MediaBlock.STATUS_ACTIVE,
                )
            }

        placements = []
        for placement_id, item in targets.items():
            target = item["target"]
            media_id = str(target.get("media_id") or "")
            live_item = live_targets.get(placement_id, {})
            live_target = live_item.get("target", {})
            inherited_alt = target.get("alt_text") or target.get("alt")
            alt_mode = (
                "decorative"
                if target.get("decorative") is True
                else "override"
                if isinstance(inherited_alt, str) and inherited_alt
                else "inherit"
            )
            def comparison_value(value, key, default_preset):
                if key == "preset":
                    return value.get(key) or default_preset
                if key == "focal_point":
                    return value.get(key) or {"x": 0.5, "y": 0.5}
                if key == "caption":
                    return value.get(key) or ""
                return value.get(key)

            published = all(
                comparison_value(target, key, item["preset"]["key"])
                == comparison_value(
                    live_target,
                    key,
                    live_item.get("preset", {}).get("key", item["preset"]["key"]),
                )
                for key in PLACEMENT_COMPARISON_FIELDS
            )
            placements.append(
                {
                    "id": placement_id,
                    "page": item["page"],
                    "section_id": item["section_id"],
                    "section_type": item["section_type"],
                    "label": item["label"],
                    "detail": item["detail"],
                    "slot_name": item["path"][1] if item["root"] == "hero" and len(item["path"]) == 2 and item["path"][0] == "media_slots" else "",
                    "preset": item["preset"],
                    "media_id": media_id,
                    "asset": assets.get(media_id),
                    "warnings": (
                        media_preset_warnings(assets.get(media_id), item["preset"])
                        + media_rights_warnings(assets.get(media_id))
                    )
                    if media_id
                    else [],
                    "alt_mode": alt_mode,
                    "alt_text": str(inherited_alt or ""),
                    "caption": str(target.get("caption") or ""),
                    "focal_point": target.get("focal_point") or {"x": 0.5, "y": 0.5},
                    "published": published,
                }
            )
        placements.sort(
            key=lambda item: (
                item["page"] != "/",
                item["page"],
                item["label"],
                item["detail"],
            )
        )
        return {
            "placements": placements,
            "presets": list(MEDIA_PRESETS.values()),
            "has_unpublished_changes": any(
                not item["published"] for item in placements
            ),
            "manifest_version": tenant.site_manifest_version,
        }

    @staticmethod
    def _validate_asset(tenant, media_id):
        if not media_id:
            return ""
        try:
            asset_id = str(uuid.UUID(str(media_id)))
        except (TypeError, ValueError):
            raise ValidationError(
                {"media_id": "Choose an image from the media library."}
            )
        alias = register_tenant_database(tenant.tenant_key)
        with tenant_context(tenant.tenant_key):
            asset = (
                MediaBlock.objects.using(alias)
                .filter(asset_id=asset_id, status=MediaBlock.STATUS_ACTIVE)
                .first()
            )
        if not asset:
            raise ValidationError({"media_id": "That media asset is unavailable."})
        if not isinstance(asset.metadata, dict) or asset.metadata.get("kind") != "image":
            raise ValidationError({"media_id": "This placement requires an image."})
        return asset_id

    def get(self, request):
        require_tenant_action(request, self.resource_path, "view")
        return Response(self._payload(request.tenant))

    def patch(self, request):
        require_tenant_action(request, self.resource_path, "edit")
        placement_id = str(request.data.get("placement_id") or "")
        alt_mode = str(request.data.get("alt_mode") or "inherit")
        alt_text = str(request.data.get("alt_text") or "").strip()
        caption = str(request.data.get("caption") or "").strip()
        preset = str(request.data.get("preset") or "").strip()
        focal_point = request.data.get("focal_point") or {"x": 0.5, "y": 0.5}
        if alt_mode not in {"inherit", "override", "decorative"}:
            raise ValidationError(
                {"alt_mode": "Use inherit, override, or decorative."}
            )
        if alt_mode == "override" and not alt_text:
            raise ValidationError(
                {"alt_text": "Write the contextual alternative text."}
            )
        if preset and preset not in MEDIA_PRESETS:
            raise ValidationError({"preset": "Choose a supported image role."})
        if len(caption) > 300:
            raise ValidationError({"caption": "Keep the caption under 300 characters."})
        if not isinstance(focal_point, dict):
            raise ValidationError({"focal_point": "Choose a focal point for this image."})
        try:
            focal_point = {
                "x": float(focal_point.get("x")),
                "y": float(focal_point.get("y")),
            }
        except (TypeError, ValueError):
            raise ValidationError({"focal_point": "Focal coordinates must be numbers."})
        if not all(0 <= focal_point[key] <= 1 for key in ("x", "y")):
            raise ValidationError({"focal_point": "Focal coordinates must be between 0 and 1."})

        with transaction.atomic(using="default"):
            tenant = (
                TenantSite.objects.using("default")
                .select_for_update()
                .get(pk=request.tenant.pk)
            )
            layout, hero = self._draft_values(tenant)
            placement = site_media_placement_targets(layout, hero).get(placement_id)
            if not placement:
                raise ValidationError(
                    {"placement_id": "This placement changed. Refresh and try again."}
                )
            preset = preset or placement["preset"]["key"]
            media_id = self._validate_asset(tenant, request.data.get("media_id"))
            try:
                if placement["root"] == "layout":
                    tenant.site_draft_layout = replace_site_media_placement(
                        layout,
                        placement["path"],
                        media_id,
                        alt_mode,
                        alt_text,
                        preset=preset,
                        caption=caption,
                        focal_point=focal_point,
                    )
                    fields = ["site_draft_layout", "updated_at"]
                else:
                    tenant.site_draft_hero = replace_site_media_placement(
                        hero,
                        placement["path"],
                        media_id,
                        alt_mode,
                        alt_text,
                        preset=preset,
                        caption=caption,
                        focal_point=focal_point,
                    )
                    fields = ["site_draft_hero", "updated_at"]
            except KeyError:
                raise ValidationError(
                    {"placement_id": "This placement changed. Refresh and try again."}
                )
            tenant.save(using="default", update_fields=fields)
        return Response(self._payload(tenant))

    def post(self, request):
        action = request.data.get("action")
        if action == "preview":
            require_tenant_action(request, self.resource_path, "view")
            tenant = request.tenant
            token = signing.dumps(
                {"tenant_key": tenant.tenant_key}, salt="site-preview"
            )
            domain = (
                tenant.domains.filter(kind=TenantDomain.DEMO, is_verified=True)
                .values_list("hostname", flat=True)
                .first()
            )
            if not domain:
                raise ValidationError(
                    {"detail": "Add a verified demo domain before previewing."}
                )
            return Response(
                {
                    "preview_url": (
                        f"http{'s' if not settings.DEBUG else ''}://{domain}"
                        f"{':3000' if settings.DEBUG else ''}/?preview={token}"
                    )
                }
            )
        if action != "publish":
            raise ValidationError({"action": "Use preview or publish."})
        require_tenant_action(request, self.resource_path, "publish")

        with transaction.atomic(using="default"):
            tenant = (
                TenantSite.objects.using("default")
                .select_for_update()
                .get(pk=request.tenant.pk)
            )
            draft_layout, draft_hero = self._draft_values(tenant)
            live_layout = copy.deepcopy(tenant.site_layout or {})
            live_hero = copy.deepcopy(tenant.site_hero or {})
            for placement in site_media_placement_targets(
                draft_layout, draft_hero
            ).values():
                target = placement["target"]
                alt_mode = (
                    "decorative"
                    if target.get("decorative") is True
                    else "override"
                    if target.get("alt_text") or target.get("alt")
                    else "inherit"
                )
                try:
                    if placement["root"] == "layout":
                        live_layout = replace_site_media_placement(
                            live_layout,
                            placement["path"],
                            str(target.get("media_id") or ""),
                            alt_mode,
                            str(target.get("alt_text") or target.get("alt") or ""),
                            preset=str(target.get("preset") or placement["preset"]["key"]),
                            caption=str(target.get("caption") or ""),
                            focal_point=target.get("focal_point") or {"x": 0.5, "y": 0.5},
                        )
                    else:
                        live_hero = replace_site_media_placement(
                            live_hero,
                            placement["path"],
                            str(target.get("media_id") or ""),
                            alt_mode,
                            str(target.get("alt_text") or target.get("alt") or ""),
                            preset=str(target.get("preset") or placement["preset"]["key"]),
                            caption=str(target.get("caption") or ""),
                            focal_point=target.get("focal_point") or {"x": 0.5, "y": 0.5},
                        )
                except KeyError:
                    raise ValidationError(
                        {
                            "detail": "The live site structure changed. Ask a developer to reconcile the draft before publishing media."
                        }
                    )
            SiteBuilderView._validate_media_references(
                tenant, live_layout, live_hero
            )
            tenant.site_layout = live_layout
            tenant.site_hero = live_hero
            tenant.save(
                using="default",
                update_fields=["site_layout", "site_hero", "updated_at"],
            )
            create_published_site_snapshot(tenant, request.user)
        return Response(self._payload(tenant))


class ReactRendererView(SiteBuilderView):
    """Small developer-only contract; never loads module or domain editors."""

    @staticmethod
    def _payload(tenant):
        return {
            "site_hero": tenant.site_draft_hero or tenant.site_hero,
            "manifest_version": tenant.site_manifest_version,
        }

    def patch(self, request):
        if set(request.data) != {"site_hero"}:
            raise ValidationError({"detail": "Only site_hero can be edited here."})
        hero = request.data["site_hero"]
        if not isinstance(hero, dict):
            raise ValidationError({"site_hero": "Use a JSON object."})
        self._validate_hero(hero)
        if hero.get("mode") != "custom" or not hero.get("source", "").strip():
            raise ValidationError({"site_hero": "Provide custom React source."})
        tenant = request.tenant
        self._validate_media_references(
            tenant, tenant.site_draft_layout or tenant.site_layout, hero
        )
        tenant.site_draft_hero = hero
        tenant.save(using="default", update_fields=["site_draft_hero", "updated_at"])
        return Response(self._payload(tenant))

    def post(self, request):
        action = request.data.get("action")
        if action == "preview":
            tenant = request.tenant
            token = signing.dumps({"tenant_key": tenant.tenant_key}, salt="site-preview")
            domain = tenant.domains.filter(kind=TenantDomain.DEMO, is_verified=True).values_list("hostname", flat=True).first()
            if not domain:
                raise ValidationError({"detail": "Add a verified demo domain before previewing."})
            return Response({"preview_url": f"http{'s' if not settings.DEBUG else ''}://{domain}{':3000' if settings.DEBUG else ''}/?preview={token}"})
        if action != "publish":
            raise ValidationError({"action": "Use preview or publish."})
        with transaction.atomic(using="default"):
            tenant = TenantSite.objects.using("default").select_for_update().get(
                pk=request.tenant.pk
            )
            hero = tenant.site_draft_hero
            self._validate_hero_for_publish(hero)
            self._validate_media_references(tenant, tenant.site_layout, hero)
            if hero.get("mode") != "custom" or not hero.get("source", "").strip():
                raise ValidationError({"site_hero": "Save React source before publishing."})
            # Only publish React code; leave unrelated drafts and published data alone.
            layout = copy.deepcopy(tenant.site_layout or {})
            if not isinstance(layout, dict):
                raise ValidationError({"site_layout": "Published layout must be an object."})
            self._validate_layout(layout)
            pages = layout.setdefault("pages", {})
            home = pages.setdefault("/", {})
            sections = home.setdefault("sections", [])
            existing = next((item for item in sections if item.get("type") in {"hero", "custom_hero"}), None)
            if existing is not None:
                existing["type"] = "custom_hero"
            else:
                section_id = "developer-react"
                existing_ids = {item["id"] for item in sections}
                while section_id in existing_ids:
                    section_id += "-react"
                sections.insert(0, {"id": section_id, "type": "custom_hero"})
            self._validate_layout(layout)
            tenant.site_hero = hero
            tenant.site_layout = layout
            tenant.save(using="default", update_fields=["site_hero", "site_layout", "updated_at"])
            create_published_site_snapshot(tenant, request.user)
        return Response(self._payload(tenant))


class SiteDomainView(APIView):
    permission_classes = [IsTenantEditor]
    throttle_classes = [TenantClientThrottle, AdminMutationThrottle]

    def post(self, request):
        hostname = normalize_hostname(request.data.get("hostname", ""))
        if not hostname or hostname.endswith(".localhost"):
            raise ValidationError({"hostname": "Enter a valid customer-owned hostname."})
        domain, created = TenantDomain.objects.using("default").get_or_create(
            hostname=hostname,
            defaults={"tenant": request.tenant, "kind": TenantDomain.CUSTOM, "is_verified": False},
        )
        if domain.tenant_id != request.tenant.id:
            raise ValidationError({"hostname": "This hostname is already assigned to another tenant."})
        return Response({"id": domain.id, "hostname": domain.hostname, "kind": domain.kind, "is_primary": domain.is_primary, "is_verified": domain.is_verified, "created": created}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    def delete(self, request, domain_id):
        domain = request.tenant.domains.filter(pk=domain_id, kind=TenantDomain.CUSTOM).first()
        if not domain:
            raise NotFound("Custom domain not found.")
        domain.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class TenantCapabilitiesView(APIView):
    """Public, tenant-specific contract for consumer frontend feature discovery."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        tenant = request.tenant
        response = Response(
            {
                "version": "v1",
                "tenant": {
                    "key": tenant.tenant_key,
                    "name": tenant.name,
                    "module_preset": tenant.module_preset,
                    "enabled_modules": tenant.enabled_modules,
                    "experience": tenant.site_experience,
                },
                "admin": {
                    "url": tenant.admin_url,
                    "available": bool(tenant.admin_url),
                },
                "endpoints": {
                    "tenant_config": "/api/v1/tenant-config/",
                    "capabilities": "/api/v1/tenant-capabilities/",
                    "public_modules": "/api/v1/public/modules/",
                    "rate_limits": "/api/v1/rate-limits/",
                },
                "modules": [
                    module_api_payload(module_key, public=True, tenant=tenant)
                    for module_key in tenant.enabled_modules
                    if module_key in MODULE_APIS
                    and module_api_payload(
                        module_key, public=True, tenant=tenant
                    )["resources"]
                ],
            }
        )
        patch_cache_control(
            response,
            public=True,
            max_age=60,
            s_maxage=300,
            stale_while_revalidate=60,
        )
        patch_vary_headers(response, ("X-Tenant-Key",))
        return response


class AdminModuleDirectoryView(APIView):
    permission_classes = [IsTenantViewer]
    throttle_classes = [TenantClientThrottle]

    def get(self, request):
        return Response(
            [
                module_api_payload(module_key, request=request)
                for module_key in request.tenant.enabled_modules
                if module_key in MODULE_APIS
            ]
        )


class TenantRolePolicyView(APIView):
    """Let a tenant Super Admin manage staff permissions inside the CMS."""

    permission_classes = [IsTenantAdmin]
    throttle_classes = [TenantClientThrottle, AdminMutationThrottle]

    def _payload(self, request):
        labels = dict(ROLE_CHOICES)
        enabled_modules = [
            key for key in request.tenant.enabled_modules if key in MODULE_APIS
        ]
        stored = {
            item.name: item.permissions
            for item in TenantRole.objects.filter(
                name__in=[role for role, _label in ROLE_CHOICES]
            )
        }
        roles = []
        for role, label in ROLE_CHOICES:
            if role == TenantRole.SUPER_ADMIN:
                continue
            selection = role_policy_selection(
                stored.get(role, role_permissions_for(request.tenant, role)),
                enabled_modules,
            )
            roles.append({"key": role, "label": label, **selection})
        return {
            "roles": roles,
            "available_modules": [
                {"key": key, "label": MODULE_CATALOG[key][0]}
                for key in enabled_modules
            ],
            "available_actions": [
                {"key": key, "label": label}
                for key, label in ROLE_ACTION_CHOICES
            ],
            "protected_role": {
                "key": TenantRole.SUPER_ADMIN,
                "label": labels[TenantRole.SUPER_ADMIN],
                "detail": "Always has full access and cannot be restricted.",
            },
        }

    def get(self, request):
        enabled_module_contract(request, "user_management")
        return Response(self._payload(request))

    def put(self, request):
        enabled_module_contract(request, "user_management")
        serializer = TenantRolePolicySerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        selections = {
            item["key"]: {
                "modules": item["modules"],
                "actions": item["actions"],
            }
            for item in serializer.validated_data["roles"]
        }
        policies = role_permissions_from_selections(selections)
        with transaction.atomic(using=request.tenant_id):
            for role, permissions in policies.items():
                role_policy, _ = TenantRole.objects.update_or_create(
                    name=role, defaults={"permissions": permissions}
                )
                record_activity(
                    request,
                    "members",
                    role_policy,
                    "permissions_updated",
                    {
                        "modules": selections.get(role, {}).get("modules", []),
                        "actions": selections.get(role, {}).get("actions", []),
                    },
                )
        request.tenant.role_permissions = policies
        request.tenant.save(using="default", update_fields=["role_permissions", "updated_at"])
        return Response(self._payload(request))


def validate_resource_publish_media(module_key, resource_type, record):
    """Workflow actions must enforce the same rights gate as editor saves."""
    if (module_key, resource_type) == ("blog", "notices"):
        if not record.title.strip() or not record.body.strip():
            raise ValidationError({"body": "A public notice needs a title and notice text."})
        if record.expires_at and record.expires_at < timezone.localdate():
            raise ValidationError({"expires_at": "An expired notice cannot be published."})
        for media in record.attachments.all():
            if error := media_public_approval_error(
                media, allowed_kinds={"document", "image"}
            ):
                raise ValidationError({"attachment_media_ids": error})
        return
    if (module_key, resource_type) == ("document_management", "publications"):
        if not record.title.strip():
            raise ValidationError({"title": "A public publication needs a title."})
        if record.expires_at and record.expires_at < timezone.localdate():
            raise ValidationError({"expires_at": "An expired publication cannot be published."})
        media = record.file_media
        if error := media_public_approval_error(media, allowed_kinds={"document"}):
            raise ValidationError({"file_media_id": error})
        return
    media_field = {
        ("team_management", "team-members"): "photo_media",
        ("service_catalog", "services"): "media",
        ("admissions", "programs"): "featured_media",
    }.get((module_key, resource_type))
    if not media_field:
        return
    media = getattr(record, media_field, None)
    if not media:
        return
    if media.status != MediaBlock.STATUS_ACTIVE:
        raise ValidationError({media_field: "Choose an active image asset before publishing."})
    if not isinstance(media.metadata, dict) or media.metadata.get("kind") != "image":
        raise ValidationError({media_field: "Choose an image asset before publishing."})
    if error := media_rights_error(media):
        raise ValidationError({media_field: error})


class AdminResourceActionView(APIView):
    """Apply a resource-specific workflow transition for a tenant record."""

    permission_classes = [TenantAdminAPIContentPermission]
    throttle_classes = [TenantClientThrottle, AdminMutationThrottle]

    @transaction.atomic
    def post(self, request, resource_path, slug, action):
        module_key, resource_type, _ = checked_resource(
            request, resource_path=resource_path
        )
        model = resource_model(module_key, resource_type)
        try:
            instance = model.objects.get(slug=slug)
        except model.DoesNotExist as exc:
            raise NotFound("The resource record does not exist.") from exc
        require_tenant_action(
            request,
            resource_path,
            "workflow" if action.startswith("set-") else "publish",
        )
        workflow_target = None
        if action == "publish":
            validate_resource_publish_media(module_key, resource_type, instance)
            instance.status = model.STATUS_PUBLISHED
            if hasattr(instance, "visibility"):
                instance.visibility = model.VISIBILITY_PUBLIC
            instance.published_at = timezone.now()
        elif action == "unpublish":
            instance.status = model.STATUS_DRAFT
            if hasattr(instance, "visibility"):
                instance.visibility = model.VISIBILITY_PRIVATE
            instance.published_at = None
        elif action == "archive":
            instance.status = model.STATUS_ARCHIVED
            if hasattr(instance, "visibility"):
                instance.visibility = model.VISIBILITY_PRIVATE
            instance.published_at = None
        elif action.startswith("set-"):
            target = action.removeprefix("set-")
            allowed = {value for value, _ in resource_workflow(module_key, resource_type)}
            if target not in allowed:
                raise ValidationError({"action": "This workflow transition is not valid."})
            if not hasattr(instance, "operational_status"):
                raise ValidationError({"action": "This resource has no operational workflow."})
            instance.operational_status = target
            workflow_target = target
            timestamp_field = resource_transition_timestamp(
                module_key, resource_type, target
            )
            if timestamp_field and not getattr(instance, timestamp_field):
                setattr(instance, timestamp_field, timezone.now())
        else:
            raise NotFound("This resource action is not available.")
        instance.save()
        if workflow_target:
            run_connected_workflow(resource_path, instance, workflow_target, request)
        record_activity(request, resource_path, instance, action)
        return Response(resource_serializer(module_key, resource_type)(instance).data)


def bulk_resource(request, resource_path):
    module_key, resource_type, _ = checked_resource(request, resource_path=resource_path)
    return module_key, resource_type, resource_model(module_key, resource_type)


class AdminResourceBulkView(APIView):
    """Apply one safe shared bulk action to selected concrete module records."""

    permission_classes = [TenantAdminAPIContentPermission]

    @transaction.atomic
    def post(self, request, resource_path):
        module_key, resource_type, model = bulk_resource(request, resource_path)
        action = str(request.data.get("action", ""))
        require_tenant_action(request, resource_path, "bulk")
        if action.startswith("set-"):
            require_tenant_action(request, resource_path, "workflow")
        elif action == "delete":
            require_tenant_action(request, resource_path, "delete")
        elif action in {"publish", "unpublish", "archive"}:
            require_tenant_action(request, resource_path, "publish")
        slugs = request.data.get("slugs", [])
        if not isinstance(slugs, list) or not slugs:
            raise ValidationError({"slugs": "Select at least one record."})
        records = list(model.objects.filter(slug__in=slugs))
        if len(records) != len(set(slugs)):
            raise ValidationError({"slugs": "One or more selected records do not exist."})
        if action == "delete":
            for record in records:
                record_activity(request, resource_path, record, "bulk_deleted")
                delete_record_context(resource_path, record.slug)
            model.objects.filter(slug__in=slugs).delete()
            return Response(status=status.HTTP_204_NO_CONTENT)

        if action == "publish":
            for record in records:
                validate_resource_publish_media(module_key, resource_type, record)

        for record in records:
            workflow_target = None
            if action == "publish":
                record.status = model.STATUS_PUBLISHED
                if hasattr(record, "visibility"):
                    record.visibility = model.VISIBILITY_PUBLIC
                record.published_at = timezone.now()
            elif action == "unpublish":
                record.status = model.STATUS_DRAFT
                if hasattr(record, "visibility"):
                    record.visibility = model.VISIBILITY_PRIVATE
                record.published_at = None
            elif action == "archive":
                record.status = model.STATUS_ARCHIVED
                if hasattr(record, "visibility"):
                    record.visibility = model.VISIBILITY_PRIVATE
                record.published_at = None
            elif action.startswith("set-") and hasattr(record, "operational_status"):
                target = action.removeprefix("set-")
                allowed = {value for value, _ in resource_workflow(module_key, resource_type)}
                if target not in allowed:
                    raise ValidationError({"action": "This workflow transition is not valid."})
                record.operational_status = target
                workflow_target = target
                timestamp_field = resource_transition_timestamp(
                    module_key, resource_type, target
                )
                if timestamp_field and not getattr(record, timestamp_field):
                    setattr(record, timestamp_field, timezone.now())
            else:
                raise ValidationError({"action": "This bulk action is not available."})
            record.save()
            if workflow_target:
                run_connected_workflow(resource_path, record, workflow_target, request)
            record_activity(request, resource_path, record, f"bulk_{action}")
        return Response(resource_serializer(module_key, resource_type)(records, many=True).data)


class AdminResourceExportView(APIView):
    permission_classes = [TenantAdminAPIContentPermission]

    def get(self, request, resource_path):
        require_tenant_action(request, resource_path, "export")
        _, _, model = bulk_resource(request, resource_path)
        requested_slugs = request.query_params.getlist("slug")
        queryset = model.objects.all()
        if requested_slugs:
            queryset = queryset.filter(slug__in=requested_slugs)
        field_names = [
            field.name
            for field in model._meta.fields
            if field.name not in {"id", "created_at", "updated_at"}
        ]
        stream = StringIO()
        writer = csv.DictWriter(stream, fieldnames=field_names)
        writer.writeheader()
        for record in queryset:
            row = {}
            for field_name in field_names:
                value = getattr(record, field_name)
                if hasattr(value, "pk"):
                    value = value.pk
                elif isinstance(value, (dict, list)):
                    value = json.dumps(value)
                if isinstance(value, str) and value.lstrip().startswith(
                    ("=", "+", "-", "@")
                ):
                    value = f"'{value}"
                row[field_name] = value if value is not None else ""
            writer.writerow(row)
        response = HttpResponse(stream.getvalue(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{resource_path}.csv"'
        return response


class AdminResourceImportView(APIView):
    permission_classes = [TenantAdminAPIContentPermission]

    def post(self, request, resource_path):
        require_tenant_action(request, resource_path, "import")
        module_key, resource_type, _ = bulk_resource(request, resource_path)
        upload = request.FILES.get("file")
        if not upload:
            raise ValidationError({"file": "Upload a CSV file."})
        if upload.size > 5 * 1024 * 1024:
            raise ValidationError({"file": "CSV files cannot exceed 5 MB."})
        try:
            rows = list(csv.DictReader(upload.read().decode("utf-8-sig").splitlines()))
        except UnicodeDecodeError as exc:
            raise ValidationError({"file": "CSV files must be UTF-8 encoded."}) from exc
        if not rows:
            raise ValidationError({"file": "The CSV file has no data rows."})
        if len(rows) > 5000:
            raise ValidationError({"file": "CSV files cannot exceed 5,000 rows."})
        created = []
        errors = {}
        with transaction.atomic():
            for row_number, row in enumerate(rows, start=2):
                payload = {key: value for key, value in row.items() if value not in (None, "")}
                serializer = resource_serializer(module_key, resource_type)(
                    data=payload, context={"request": request}
                )
                if not serializer.is_valid():
                    errors[row_number] = serializer.errors
                    continue
                require_lifecycle_action(
                    request, resource_path, serializer.validated_data
                )
                created.append(serializer.save())
            if errors:
                transaction.set_rollback(True)
                raise ValidationError({"rows": errors})
        for record in created:
            record_activity(request, resource_path, record, "imported")
        return Response(
            resource_serializer(module_key, resource_type)(created, many=True).data,
            status=status.HTTP_201_CREATED,
        )


class RecordContextView(APIView):
    """Read the reusable staff context attached to a concrete module record."""

    permission_classes = [TenantAdminAPIContentPermission]

    def get(self, request, resource_path, slug):
        require_tenant_action(request, resource_path, "view")
        record = contextual_resource(request, resource_path, slug)
        lookup = {"resource_path": resource_path, "record_slug": record.slug}
        return Response(
            {
                "tags": CmsRecordTagSerializer(
                    CmsRecordTag.objects.filter(**lookup).select_related("tag"), many=True
                ).data,
                "notes": CmsRecordNoteSerializer(
                    CmsRecordNote.objects.filter(**lookup), many=True
                ).data,
                "attachments": CmsRecordAttachmentSerializer(
                    CmsRecordAttachment.objects.filter(**lookup), many=True
                ).data,
                "activity": CmsRecordActivitySerializer(
                    CmsRecordActivity.objects.filter(**lookup), many=True
                ).data,
            }
        )


class RecordTagView(APIView):
    permission_classes = [TenantAdminAPIContentPermission]

    def post(self, request, resource_path, slug):
        require_tenant_action(request, resource_path, "edit")
        record = contextual_resource(request, resource_path, slug)
        name = str(request.data.get("name", "")).strip()
        if not name:
            raise ValidationError({"name": "Provide a tag name."})
        tag_slug = slugify(name)
        if not tag_slug:
            raise ValidationError({"name": "Provide a valid tag name."})
        tag, _ = CmsTag.objects.get_or_create(
            slug=tag_slug,
            defaults={"name": name, "color": str(request.data.get("color", ""))},
        )
        assignment, _ = CmsRecordTag.objects.get_or_create(
            resource_path=resource_path,
            record_slug=record.slug,
            tag=tag,
        )
        record_activity(request, resource_path, record, "tagged", {"tag": tag.name})
        return Response(CmsRecordTagSerializer(assignment).data, status=status.HTTP_201_CREATED)

    def delete(self, request, resource_path, slug, tag_slug):
        require_tenant_action(request, resource_path, "edit")
        record = contextual_resource(request, resource_path, slug)
        deleted, _ = CmsRecordTag.objects.filter(
            resource_path=resource_path,
            record_slug=record.slug,
            tag__slug=tag_slug,
        ).delete()
        if not deleted:
            raise NotFound("The tag is not attached to this record.")
        record_activity(request, resource_path, record, "tag_removed", {"tag": tag_slug})
        return Response(status=status.HTTP_204_NO_CONTENT)


class RecordNoteView(APIView):
    permission_classes = [TenantAdminAPIContentPermission]

    def post(self, request, resource_path, slug):
        require_tenant_action(request, resource_path, "edit")
        record = contextual_resource(request, resource_path, slug)
        serializer = CmsRecordNoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = serializer.save(
            resource_path=resource_path,
            record_slug=record.slug,
            author_email=request.user.email,
        )
        record_activity(request, resource_path, record, "note_added")
        return Response(CmsRecordNoteSerializer(note).data, status=status.HTTP_201_CREATED)


class RecordAttachmentView(APIView):
    permission_classes = [TenantAdminAPIContentPermission]

    def post(self, request, resource_path, slug):
        require_tenant_action(request, resource_path, "edit")
        record = contextual_resource(request, resource_path, slug)
        serializer = CmsRecordAttachmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        attachment = serializer.save(
            resource_path=resource_path,
            record_slug=record.slug,
            uploaded_by_email=request.user.email,
        )
        record_activity(request, resource_path, record, "attachment_added", {"title": attachment.title})
        return Response(
            CmsRecordAttachmentSerializer(attachment).data,
            status=status.HTTP_201_CREATED,
        )

    def delete(self, request, resource_path, slug, attachment_id):
        require_tenant_action(request, resource_path, "edit")
        record = contextual_resource(request, resource_path, slug)
        try:
            attachment = CmsRecordAttachment.objects.get(
                pk=attachment_id,
                resource_path=resource_path,
                record_slug=record.slug,
            )
        except CmsRecordAttachment.DoesNotExist as exc:
            raise NotFound("The attachment does not exist.") from exc
        stored_file = attachment.file
        attachment.delete()
        if stored_file:
            stored_file.delete(save=False)
        record_activity(request, resource_path, record, "attachment_removed")
        return Response(status=status.HTTP_204_NO_CONTENT)


class PublicModuleDirectoryView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        response = Response(
            [
                module_api_payload(module_key, public=True, tenant=request.tenant)
                for module_key in request.tenant.enabled_modules
                if module_key in MODULE_APIS
                and module_api_payload(module_key, public=True, tenant=request.tenant)["resources"]
            ]
        )
        patch_cache_control(
            response,
            public=True,
            max_age=60,
            s_maxage=300,
            stale_while_revalidate=60,
        )
        patch_vary_headers(response, ("X-Tenant-Key",))
        return response


class TenantMemberViewSet(viewsets.ModelViewSet):
    queryset = TenantMember.objects.all()
    serializer_class = TenantMemberSerializer
    permission_classes = [IsTenantAdmin]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["email", "role"]
    ordering_fields = ["email", "role", "created_at", "updated_at"]

    def initial(self, request, *args, **kwargs):
        enabled_module_contract(request, "user_management")
        return super().initial(request, *args, **kwargs)

    def perform_create(self, serializer):
        instance = serializer.save()
        record_activity(self.request, "members", instance, "created")

    def perform_update(self, serializer):
        instance = serializer.instance
        changes = {
            key: {"from": getattr(instance, key, None), "to": value}
            for key, value in serializer.validated_data.items()
            if getattr(instance, key, None) != value
        }
        instance = serializer.save()
        record_activity(self.request, "members", instance, "updated", changes)

    def perform_destroy(self, instance):
        if instance.email.lower() == self.request.tenant.admin_email.lower():
            raise ValidationError("The primary tenant administrator cannot be removed.")
        record_activity(self.request, "members", instance, "deleted")
        super().perform_destroy(instance)


class AdminSupportViewSet(viewsets.ModelViewSet):
    permission_classes = [HasResourceAction]
    filter_backends = [filters.OrderingFilter]
    ordering_fields = ["created_at", "updated_at"]
    ordering = ["-created_at"]
    parent_filters = ()

    @property
    def canonical_path(self):
        return self.resource_path

    def get_permissions(self):
        self.permission_action = (
            "view"
            if self.request.method in {"GET", "HEAD", "OPTIONS"}
            else "delete"
            if self.request.method == "DELETE"
            else "create"
            if self.action == "create"
            else "edit"
        )
        return [permission() for permission in self.permission_classes]

    def initial(self, request, *args, **kwargs):
        enabled_module_contract(request, self.required_module)
        return super().initial(request, *args, **kwargs)

    def get_queryset(self):
        queryset = super().get_queryset()
        filters_to_apply = {
            field: self.request.query_params[field]
            for field in self.parent_filters
            if self.request.query_params.get(field)
        }
        return queryset.filter(**filters_to_apply)


class StockMovementsViewSet(AdminSupportViewSet):
    required_module = "inventory"
    resource_path = "stock-items"
    queryset = StockMovements.objects.all()
    serializer_class = StockMovementsSerializer
    parent_filters = ("stock_item",)

    def perform_destroy(self, instance):
        with transaction.atomic():
            stock_item = instance.stock_item.__class__.objects.select_for_update().get(
                pk=instance.stock_item_id
            )
            next_quantity = (stock_item.quantity or 0) - instance.quantity_delta
            if next_quantity < 0:
                raise ValidationError(
                    {"quantity": "Deleting this movement would make stock negative."}
                )
            stock_item.quantity = next_quantity
            stock_item.save(update_fields=("quantity", "updated_at"))
            super().perform_destroy(instance)


class DocumentVersionsViewSet(AdminSupportViewSet):
    required_module = "document_management"
    resource_path = "documents"
    queryset = DocumentVersions.objects.all()
    serializer_class = DocumentVersionsSerializer
    parent_filters = ("document",)

    def perform_destroy(self, instance):
        stored_file = instance.file
        super().perform_destroy(instance)
        if stored_file:
            stored_file.delete(save=False)


class AttendanceRecordsViewSet(AdminSupportViewSet):
    required_module = "student_management"
    resource_path = "students"
    queryset = AttendanceRecords.objects.all()
    serializer_class = AttendanceRecordsSerializer
    parent_filters = ("student", "class_record")


class TenantModelViewSet(viewsets.ModelViewSet):
    permission_classes = [PublicReadOrResourceAction]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering_fields = ["created_at", "updated_at"]
    required_module = None
    resource_path = None

    def get_throttles(self):
        if self.request.method in {"GET", "HEAD", "OPTIONS"} and not (
            self.request.user and self.request.user.is_authenticated
        ):
            return [PublicReadThrottle()]
        throttles = [TenantClientThrottle()]
        if self.request.method not in {"GET", "HEAD", "OPTIONS"}:
            throttles.append(AdminMutationThrottle())
        return throttles

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        is_safe_success = (
            request.method in {"GET", "HEAD", "OPTIONS"}
            and response.status_code == 200
        )
        is_authenticated = bool(
            request.user and request.user.is_authenticated
        )
        if is_safe_success and not is_authenticated:
            patch_cache_control(
                response,
                public=True,
                max_age=60,
                s_maxage=300,
                stale_while_revalidate=60,
            )
            patch_vary_headers(response, ("X-Tenant-Key", "Authorization"))
        elif is_safe_success and is_authenticated:
            patch_cache_control(
                response,
                private=True,
                no_cache=True,
                no_store=True,
            )
        return response

    def get_permissions(self):
        self.permission_action = (
            "view"
            if self.request.method in {"GET", "HEAD", "OPTIONS"}
            else "delete"
            if self.request.method == "DELETE"
            else "create"
            if self.action == "create"
            else "edit"
        )
        return [permission() for permission in self.permission_classes]

    def initial(self, request, *args, **kwargs):
        if self.required_module and not request.tenant.has_module(self.required_module):
            from rest_framework.exceptions import NotFound

            raise NotFound("This module is not enabled for the tenant.")
        if not (request.user and request.user.is_authenticated):
            if self.required_module and self.resource_path and not public_request_allowed(
                request.tenant, self.required_module, self.resource_path, request.method
            ):
                raise NotFound("This resource is not available to the public site.")
        return super().initial(request, *args, **kwargs)

    def get_queryset(self):
        queryset = self.queryset.all()
        if not IsTenantViewer().has_permission(self.request, self):
            model_fields = {field.name for field in queryset.model._meta.fields}
            if "status" in model_fields:
                queryset = queryset.filter(status="published")
            if "visibility" in model_fields:
                queryset = queryset.filter(visibility="public")
        return queryset

    def perform_create(self, serializer):
        require_lifecycle_action(
            self.request, self.resource_path, serializer.validated_data
        )
        instance = serializer.save()
        record_activity(self.request, self.resource_path, instance, "created")

    def perform_update(self, serializer):
        instance = serializer.instance
        old_identifier = str(getattr(instance, "slug", "") or instance.pk)
        require_lifecycle_action(
            self.request,
            self.resource_path,
            serializer.validated_data,
            serializer.instance,
        )
        changes = {
            key: {"from": getattr(instance, key, None), "to": value}
            for key, value in serializer.validated_data.items()
            if getattr(instance, key, None) != value
        }
        instance = serializer.save()
        new_identifier = str(getattr(instance, "slug", "") or instance.pk)
        move_record_context(self.resource_path, old_identifier, new_identifier)
        record_activity(self.request, self.resource_path, instance, "updated", changes)

    def perform_destroy(self, instance):
        identifier = str(getattr(instance, "slug", "") or instance.pk)
        record_activity(self.request, self.resource_path, instance, "deleted")
        delete_record_context(self.resource_path, identifier)
        super().perform_destroy(instance)


class PageViewSet(TenantModelViewSet):
    required_module = "website_pages"
    queryset = Page.objects.select_related("featured_media")
    serializer_class = PageSerializer
    search_fields = ["title", "slug", "excerpt"]
    lookup_field = "slug"
    resource_path = "pages"


class PostViewSet(TenantModelViewSet):
    required_module = "blog"
    queryset = Post.objects.select_related("featured_media")
    serializer_class = PostSerializer
    search_fields = ["title", "slug", "excerpt", "author_name"]
    lookup_field = "slug"
    resource_path = "posts"


class NavigationViewSet(TenantModelViewSet):
    required_module = "website_pages"
    queryset = Navigation.objects.all()
    serializer_class = NavigationSerializer
    search_fields = ["name", "slug"]
    lookup_field = "slug"
    resource_path = "navigations"


class MediaBlockViewSet(TenantModelViewSet):
    required_module = "media_library"
    queryset = MediaBlock.objects.all()
    serializer_class = MediaBlockSerializer
    search_fields = ["title", "alt_text"]
    resource_path = "media"

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.query_params.get("archived") == "true" or getattr(self, "action", "") == "restore":
            return queryset.filter(status=MediaBlock.STATUS_ARCHIVED)
        return queryset.filter(status=MediaBlock.STATUS_ACTIVE)

    @action(detail=True, methods=["post"])
    def restore(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.status = MediaBlock.STATUS_ACTIVE
        instance.save(update_fields=["status", "updated_at"])
        record_activity(request, self.resource_path, instance, "restored")
        return Response(self.get_serializer(instance).data)

    def perform_destroy(self, instance):
        usage = media_usage(self.request.tenant, instance.asset_id)
        if usage:
            raise ValidationError(
                {
                    "detail": "This media asset is still used by the website.",
                    "usage": usage,
                }
            )
        instance.status = MediaBlock.STATUS_ARCHIVED
        instance.save(update_fields=["status", "updated_at"])
