from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ModelsList, WorkflowViewSet

router = DefaultRouter()
router.register("workflows", WorkflowViewSet)

urlpatterns = [
    path("", include(router.urls)),
    path("models/", ModelsList.as_view()),
]
