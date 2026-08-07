from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenObtainSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.tokens import RefreshToken

from .models import MediaBlock, ModuleRecord, Navigation, Page, Post, TenantMember

User = get_user_model()


class PageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Page
        fields = "__all__"


class PostSerializer(serializers.ModelSerializer):
    class Meta:
        model = Post
        fields = "__all__"


class NavigationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Navigation
        fields = "__all__"


class MediaBlockSerializer(serializers.ModelSerializer):
    class Meta:
        model = MediaBlock
        fields = "__all__"


class ModuleRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModuleRecord
        fields = (
            "id",
            "module_key",
            "resource_type",
            "title",
            "slug",
            "status",
            "visibility",
            "published_at",
            "sort_order",
            "data",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "module_key",
            "resource_type",
            "created_at",
            "updated_at",
        )

    def validate_data(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Data must be a JSON object.")
        return value

    def validate(self, attrs):
        view = self.context.get("view")
        module_key = view.kwargs.get("module_key") if view else None
        resource_type = view.kwargs.get("resource_type") if view else None
        slug = attrs.get("slug", getattr(self.instance, "slug", None))
        duplicate = ModuleRecord.objects.filter(
            module_key=module_key,
            resource_type=resource_type,
            slug=slug,
        )
        if self.instance:
            duplicate = duplicate.exclude(pk=self.instance.pk)
        if slug and duplicate.exists():
            raise serializers.ValidationError(
                {"slug": "This slug already exists in the module resource."}
            )
        status_value = attrs.get("status", getattr(self.instance, "status", None))
        if status_value == ModuleRecord.STATUS_PUBLISHED and not attrs.get(
            "published_at", getattr(self.instance, "published_at", None)
        ):
            attrs["published_at"] = timezone.now()
        return attrs


class PublicModuleSubmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModuleRecord
        fields = ("id", "title", "data", "created_at")
        read_only_fields = ("id", "created_at")

    def validate_data(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Data must be a JSON object.")
        return value


class TenantMemberSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantMember
        fields = ("id", "email", "role", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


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
        data = super().validate(attrs)
        data["tenant_key"] = refresh["tenant_key"]
        data["role"] = refresh["role"]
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
        validate_password(attrs["password"], user=User(email=member.email))
        attrs["member"] = member
        return attrs

    def save(self):
        member = self.validated_data["member"]
        user, _ = User.objects.using("default").get_or_create(
            email=member.email.lower()
        )
        user.set_password(self.validated_data["password"])
        user.is_active = True
        user.save(
            using="default", update_fields=["password", "is_active", "updated_at"]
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
