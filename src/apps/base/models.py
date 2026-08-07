from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone
from shortuuid.django_fields import ShortUUIDField

User = get_user_model()


def upload_path(instance, filename):
    """Upload path for files"""
    return "/".join([str(instance.pk), filename])


class TimeAuditModel(models.Model):
    """Time Audit model"""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UserAuditModel(models.Model):
    """User audit model"""

    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="%(app_label)s_%(class)s_created_by",
        null=True,
        blank=True,
        serialize=False,
    )
    updated_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        related_name="%(app_label)s_%(class)s_updated_by",
        null=True,
        blank=True,
        serialize=False,
    )

    class Meta:
        abstract = True


class BaseUserModel(TimeAuditModel, UserAuditModel):
    """Base User model mixin"""

    idx = ShortUUIDField(primary_key=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.updated_at = timezone.now()
        super().save(*args, **kwargs)


class BaseModel(TimeAuditModel):
    """Base model"""

    idx = ShortUUIDField(primary_key=True, editable=False)

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.updated_at = timezone.now()
        super().save(*args, **kwargs)


class Config(BaseModel):
    """
    This is used to store configuration values. This just stores a key value pair
    """

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    value = models.TextField(null=True, blank=True)

    def __str__(self):
        return self.name


class SEOBaseModel(models.Model):
    """SEO base model"""

    meta_title = models.CharField(max_length=255, null=True, blank=True)
    meta_description = models.TextField(null=True, blank=True, max_length=160)
    meta_keywords = models.TextField(null=True, blank=True, max_length=254)
    slug = models.SlugField(max_length=200, null=True)
    seo_image = models.ImageField(
        upload_to=upload_path,
        null=True,
        blank=True,
        help_text="Image for SEO purposes, will be used in social media previews.",
    )

    class Meta:
        abstract = True


class Country(models.Model):
    """Country model"""

    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=3, unique=True)
    meta = models.JSONField(default=dict, blank=True, null=True)

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Countries"
        ordering = ["name"]
