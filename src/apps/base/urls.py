from django.urls import path
from . import views

urlpatterns = [
    path("ping/", views.ping_view, name="ping"),
    path("test-celery/", views.test_celery_view, name="test_celery"),
]
