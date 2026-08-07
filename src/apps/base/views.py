from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated

from .models import Config
from .tasks import test_celery


@never_cache
def ping_view(request):
    """Ping the server"""
    pong_count = Config.objects.all().count()
    return HttpResponse(f"pong {pong_count}")


@never_cache
def health_view(request):
    return HttpResponse("ok", content_type="text/plain")


@never_cache
def test_celery_view(request):
    celery_says = test_celery.apply()
    return HttpResponse(f"{celery_says.result}")


class BasePrivateModelViewSet(viewsets.ModelViewSet):
    """Base viewset for all private apis"""

    queryset = None
    permission_classes = [IsAuthenticated]
    filter_backends = [
        DjangoFilterBackend,
        filters.SearchFilter,
        filters.OrderingFilter,
    ]
    ordering_fields = ["created_at", "updated_at"]

    def get_store(self):
        if getattr(self, "swagger_fake_view", False):
            return None
        return getattr(self.request, "store", None)


class BasePublicModelViewSet(viewsets.ReadOnlyModelViewSet):
    """Base viewset for all public apis"""

    queryset = None
    permission_classes = [AllowAny]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
