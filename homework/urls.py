from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AssignmentViewSet, LoginView, RegisterView

router = SimpleRouter()
router.register("assignments", AssignmentViewSet, basename="assignment")

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    *router.urls,
]
