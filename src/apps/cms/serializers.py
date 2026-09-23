from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.db import transaction
from django.utils.crypto import constant_time_compare
from rest_framework import serializers
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenObtainSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken

from apps.tenants.capabilities import ROLE_ACTION_CHOICES, ROLE_CHOICES
from apps.tenants.modules import MODULE_CATALOG
from apps.tenants.services.account_email import (
    password_reset_version,
    send_member_invitation,
    send_member_password_reset,
)

from .media import (
    TECHNICAL_METADATA_FIELDS,
    inspect_media_file,
    media_usage,
    media_rights_error,
    public_media_dto,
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

User = get_user_model()


class TenantRolePolicyItemSerializer(serializers.Serializer):
    key = serializers.ChoiceField(
        choices=[role for role, _label in ROLE_CHOICES if role != "super_admin"]
    )
    modules = serializers.ListField(child=serializers.CharField(), allow_empty=True)
    actions = serializers.ListField(
        child=serializers.ChoiceField(choices=ROLE_ACTION_CHOICES), allow_empty=True
    )

    def validate_modules(self, modules):
        enabled = set(self.context["request"].tenant.enabled_modules)
        requested = set(modules)
        unknown = sorted(requested - set(MODULE_CATALOG))
        disabled = sorted((requested & set(MODULE_CATALOG)) - enabled)
        if unknown:
            raise serializers.ValidationError(
                f"Unknown module keys: {', '.join(unknown)}."
            )
        if disabled:
            raise serializers.ValidationError(
                f"These modules are not enabled: {', '.join(disabled)}."
            )
        if len(modules) != len(set(modules)):
            raise serializers.ValidationError("A module can only be selected once.")
        return modules


class TenantRolePolicySerializer(serializers.Serializer):
    roles = TenantRolePolicyItemSerializer(many=True)

    def validate_roles(self, roles):
        expected = {role for role, _label in ROLE_CHOICES if role != "super_admin"}
        supplied = [item["key"] for item in roles]
        if len(supplied) != len(set(supplied)):
            raise serializers.ValidationError("Each role can only appear once.")
        missing = sorted(expected - set(supplied))
        if missing:
            raise serializers.ValidationError(
                f"Include every editable role. Missing: {', '.join(missing)}."
            )
        return roles


def revoke_refresh_tokens(user):
    for outstanding in OutstandingToken.objects.using("default").filter(user=user):
        BlacklistedToken.objects.using("default").get_or_create(token=outstanding)


class CmsTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = CmsTag
        fields = ("id", "name", "slug", "color", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class CmsRecordTagSerializer(serializers.ModelSerializer):
    tag = CmsTagSerializer(read_only=True)

    class Meta:
        model = CmsRecordTag
        fields = ("id", "tag", "created_at")
        read_only_fields = fields


class CmsRecordNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = CmsRecordNote
        fields = (
            "id",
            "body",
            "author_email",
            "assigned_to",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "author_email", "created_at", "updated_at")


class CmsRecordAttachmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = CmsRecordAttachment
        fields = (
            "id",
            "title",
            "file",
            "metadata",
            "uploaded_by_email",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "uploaded_by_email", "created_at", "updated_at")


class CmsRecordActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = CmsRecordActivity
        fields = (
            "id",
            "resource_path",
            "record_slug",
            "event",
            "actor_email",
            "changes",
            "created_at",
        )
        read_only_fields = fields


class FeaturedMediaSerializer(serializers.ModelSerializer):
    featured_media_id = serializers.SlugRelatedField(
        source="featured_media",
        slug_field="asset_id",
        queryset=MediaBlock.objects.filter(status=MediaBlock.STATUS_ACTIVE),
        allow_null=True,
        required=False,
    )
    featured_media = serializers.SerializerMethodField()

    def get_featured_media(self, instance):
        media = instance.featured_media
        request = self.context.get("request")
        if media and request is not None and not request.user.is_authenticated and media_rights_error(media):
            return None
        return public_media_dto(media) if media else None

    def validate(self, attrs):
        attrs = super().validate(attrs)
        media = (
            attrs["featured_media"]
            if "featured_media" in attrs
            else getattr(self.instance, "featured_media", None)
        )
        if media and (
            not isinstance(media.metadata, dict)
            or media.metadata.get("kind") != "image"
        ):
            raise serializers.ValidationError(
                {"featured_media_id": "Featured media must be an image."}
            )
        status = attrs.get("status", getattr(self.instance, "status", "draft"))
        if media and status == "published" and (error := media_rights_error(media)):
            raise serializers.ValidationError({"featured_media_id": error})
        return attrs


class PageSerializer(FeaturedMediaSerializer):
    class Meta:
        model = Page
        fields = (
            "id",
            "title",
            "slug",
            "status",
            "published_at",
            "excerpt",
            "featured_image",
            "featured_media_id",
            "featured_media",
            "content",
            "seo",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "featured_image", "created_at", "updated_at")


class PostSerializer(FeaturedMediaSerializer):
    class Meta:
        model = Post
        fields = (
            "id",
            "title",
            "slug",
            "status",
            "published_at",
            "excerpt",
            "content",
            "author_name",
            "featured_image",
            "featured_media_id",
            "featured_media",
            "tags",
            "notice_category",
            "notice_locale",
            "notice_pinned",
            "notice_expires_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "featured_image", "created_at", "updated_at")


class NavigationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Navigation
        fields = "__all__"


class MediaBlockSerializer(serializers.ModelSerializer):
    usage = serializers.SerializerMethodField()

    class Meta:
        model = MediaBlock
        fields = "__all__"
        read_only_fields = ("asset_id", "status", "usage")

    def get_usage(self, instance):
        request = self.context.get("request")
        tenant = getattr(request, "tenant", None)
        return media_usage(tenant, instance.asset_id) if tenant else []

    def validate_metadata(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Metadata must be a JSON object.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        uploaded_file = attrs.get("file")
        current_metadata = self.instance.metadata if self.instance else {}
        if not isinstance(current_metadata, dict):
            current_metadata = {}
        supplied_metadata = attrs.get("metadata", current_metadata)
        metadata = {
            key: value
            for key, value in supplied_metadata.items()
            if key not in TECHNICAL_METADATA_FIELDS
        }

        if uploaded_file:
            metadata.update(inspect_media_file(uploaded_file))
        else:
            metadata.update(
                {
                    key: current_metadata[key]
                    for key in TECHNICAL_METADATA_FIELDS
                    if key in current_metadata
                }
            )
        attrs["metadata"] = metadata
        return attrs


class TenantMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantMember
        fields = ("id", "email", "role", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_email(self, value):
        return value.lower().strip()

    def validate(self, attrs):
        if self.instance:
            tenant = self.context["request"].tenant
            is_primary_admin = self.instance.email.lower() == tenant.admin_email.lower()
            next_email = attrs.get("email", self.instance.email).lower()
            next_role = attrs.get("role", self.instance.role)
            next_is_active = attrs.get("is_active", self.instance.is_active)
            if is_primary_admin and (
                next_email != tenant.admin_email.lower()
                or next_role != TenantRole.SUPER_ADMIN
                or not next_is_active
            ):
                raise serializers.ValidationError(
                    "The primary tenant administrator must remain an active "
                    "Super Admin."
                )
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        with transaction.atomic(using=request.tenant_id):
            member = super().create(validated_data)
            send_member_invitation(request.tenant, member.email)
        return member


class TenantTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = TokenObtainSerializer.validate(self, attrs)
        request = self.context["request"]
        member = TenantMember.objects.filter(
            email__iexact=self.user.email, is_active=True
        ).first()
        if not member:
            raise serializers.ValidationError(
                "This user is not an active member of the tenant."
            )
        refresh = self.get_token(self.user)
        refresh["tenant_key"] = request.tenant_id
        refresh["role"] = member.role
        data.update(
            refresh=str(refresh),
            access=str(refresh.access_token),
            role=member.role,
            is_developer=self.user.is_staff,
            tenant_key=request.tenant_id,
        )
        return data


class TenantTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        refresh = RefreshToken(attrs["refresh"])
        request = self.context["request"]
        if refresh.get("tenant_key") != request.tenant_id:
            raise serializers.ValidationError(
                "The refresh token belongs to another tenant."
            )
        user = (
            User.objects.using("default")
            .filter(pk=refresh.get("user_id"), is_active=True)
            .first()
        )
        member = (
            TenantMember.objects.filter(
                email__iexact=user.email, is_active=True
            ).first()
            if user
            else None
        )
        if not member:
            raise serializers.ValidationError(
                "This user is not an active member of the tenant."
            )
        refresh["role"] = member.role
        data = super().validate({"refresh": str(refresh)})
        data["tenant_key"] = refresh["tenant_key"]
        data["role"] = member.role
        data["is_developer"] = user.is_staff
        return data


class AcceptTenantInvitationSerializer(serializers.Serializer):
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        try:
            payload = signing.loads(
                attrs["token"], salt="tenant-admin-invite", max_age=60 * 60 * 24 * 7
            )
        except signing.BadSignature as exc:
            raise serializers.ValidationError(
                "The invitation is invalid or expired."
            ) from exc
        request = self.context["request"]
        if payload.get("tenant") != request.tenant_id:
            raise serializers.ValidationError(
                "The invitation belongs to another tenant."
            )
        member = TenantMember.objects.filter(
            email__iexact=payload.get("email", ""), is_active=True
        ).first()
        if not member:
            raise serializers.ValidationError(
                "The invited tenant member is not active."
            )
        if User.objects.using("default").filter(email__iexact=member.email).exists():
            raise serializers.ValidationError(
                "This invitation has already been accepted. Sign in instead."
            )
        validate_password(attrs["password"], user=User(email=member.email))
        attrs["member"] = member
        return attrs

    def save(self):
        member = self.validated_data["member"]
        with transaction.atomic(using="default"):
            user, created = User.objects.using("default").get_or_create(
                email=member.email.lower()
            )
            if not created:
                raise serializers.ValidationError(
                    "This invitation has already been accepted. Sign in instead."
                )
            user.set_password(self.validated_data["password"])
            user.is_active = True
            user.save(
                using="default",
                update_fields=["password", "is_active", "updated_at"],
            )
        refresh = RefreshToken.for_user(user)
        refresh["tenant_key"] = self.context["request"].tenant_id
        refresh["role"] = member.role
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "tenant_key": self.context["request"].tenant_id,
            "role": member.role,
        }


class TenantPasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def save(self):
        email = self.validated_data["email"].lower().strip()
        member = TenantMember.objects.filter(
            email__iexact=email, is_active=True
        ).first()
        user = (
            User.objects.using("default")
            .filter(email__iexact=email, is_active=True)
            .first()
        )
        if member and user:
            send_member_password_reset(self.context["request"].tenant, email)


class TenantPasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        try:
            payload = signing.loads(
                attrs["token"], salt="tenant-password-reset", max_age=60 * 60
            )
        except signing.BadSignature as exc:
            raise serializers.ValidationError(
                "The password reset link is invalid or expired."
            ) from exc
        request = self.context["request"]
        if payload.get("tenant") != request.tenant_id:
            raise serializers.ValidationError(
                "The password reset link belongs to another tenant."
            )
        member = TenantMember.objects.filter(
            email__iexact=payload.get("email", ""), is_active=True
        ).first()
        user = (
            User.objects.using("default")
            .filter(email__iexact=payload.get("email", ""), is_active=True)
            .first()
        )
        if not member or not user:
            raise serializers.ValidationError("This CMS account is not active.")
        if not constant_time_compare(
            payload.get("credential_version", ""), password_reset_version(user)
        ):
            raise serializers.ValidationError(
                "The password reset link is invalid or has already been used."
            )
        validate_password(attrs["password"], user=user)
        attrs["user"] = user
        return attrs

    def save(self):
        user = self.validated_data["user"]
        user.set_password(self.validated_data["password"])
        user.save(using="default", update_fields=["password", "updated_at"])
        revoke_refresh_tokens(user)
        return user
