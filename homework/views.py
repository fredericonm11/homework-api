from django.contrib.auth.signals import user_logged_in
from django.db.models import ProtectedError
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.authtoken.models import Token
from rest_framework.authtoken.serializers import AuthTokenSerializer
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer
from rest_framework.views import APIView

from .models import Assignment, User
from .permissions import current_teacher, role_required
from .serializers import (
    AssignmentSerializer,
    AuthResponseSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .services import Role


def _log_in(request: Request, user: User) -> dict:
    """Record the login and return the user's API token.

    Token auth bypasses django.contrib.auth.login(), so send its signal ourselves; this
    updates `last_login` and runs any other login receivers, as a session login would.
    """
    user_logged_in.send(sender=user.__class__, request=request, user=user)
    token, _ = Token.objects.get_or_create(user=user)
    return {"token": token.key, "user": UserSerializer(user).data}


class RegisterView(APIView):
    """Open sign-up for both roles, to keep the demo easy to try (see README)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["auth"],
        summary="Register a student or teacher",
        request=RegisterSerializer,
        responses={201: AuthResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(_log_in(request, user), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        tags=["auth"],
        summary="Log in and get an API token",
        request=AuthTokenSerializer,
        responses={200: AuthResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = AuthTokenSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return Response(_log_in(request, serializer.validated_data["user"]))


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"


@extend_schema_view(
    list=extend_schema(summary="List assignments (any logged-in user)"),
    create=extend_schema(summary="Create an assignment (teachers only)"),
    destroy=extend_schema(
        summary="Delete an assignment (only the teacher who created it)",
        responses={
            204: None,
            403: OpenApiResponse(description="Not a teacher, or not the assignment's creator"),
            409: OpenApiResponse(description="The assignment already has submissions"),
        },
    ),
)
@extend_schema(tags=["assignments"])
class AssignmentViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Assignment.objects.select_related("created_by__user")
    serializer_class = AssignmentSerializer

    @role_required(Role.TEACHER)
    def create(self, request: Request, *args, **kwargs) -> Response:
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer: BaseSerializer[Assignment]) -> None:
        serializer.save(created_by=current_teacher(self.request))

    @role_required(Role.TEACHER)
    def destroy(self, request: Request, *args, **kwargs) -> Response:
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance: Assignment) -> None:
        if instance.created_by_id != current_teacher(self.request).pk:
            raise PermissionDenied("Only the teacher who created this assignment can delete it.")
        try:
            instance.delete()
        except ProtectedError as exc:
            raise Conflict("This assignment has submissions and can't be deleted.") from exc
