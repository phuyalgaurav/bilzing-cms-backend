from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_yasg import openapi
from drf_yasg.views import get_schema_view
from rest_framework import permissions

schema_view = get_schema_view(
    openapi.Info(
        title="Bilzing CMS API",
        default_version="v1",
        description=(
            "Tenant admin and public headless CMS endpoints.\\n\\n"
            "### Rate limits\\n"
            "Limits are per tenant and authenticated user (or visitor IP). A `429` "
            "response includes `rate_limit.scope`, `rate_limit.rate`, "
            "`rate_limit.retry_after_seconds`, and a `Retry-After` header.\\n\\n"
            "- Tenant API: 1,200/min\\n"
            "- Public reads: 600/min\\n"
            "- Public submissions: 120/min\\n"
            "- Admin changes: 240/min\\n"
            "- Sign-in/token refresh: 20/min\\n"
            "- Password recovery: 6/hour\\n"
            "- Invitation acceptance: 12/hour"
        ),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
    authentication_classes=[],
)


urlpatterns = [
    path(settings.ADMIN_URL + "/", admin.site.urls),
    path("api/v1/", include("apps.cms.urls")),
    path(
        "swagger/",
        schema_view.with_ui("swagger", cache_timeout=0),
        name="schema-swagger-ui",
    ),
    path(
        "redoc/",
        schema_view.with_ui("redoc", cache_timeout=0),
        name="schema-redoc",
    ),
] + [
    path("", include("apps.base.urls")),
]

if "debug_toolbar" in settings.INSTALLED_APPS:
    from debug_toolbar.toolbar import debug_toolbar_urls  # type: ignore

    urlpatterns += debug_toolbar_urls()

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
