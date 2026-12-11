from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ModelsList, NodeCatalogue, RunViewSet, WorkflowViewSet

router = DefaultRouter()
router.register("workflows", WorkflowViewSet)
router.register("runs", RunViewSet)

urlpatterns = [
    path("", include(router.urls)),
    path("models/", ModelsList.as_view()),
    path("nodes/", NodeCatalogue.as_view()),
]
