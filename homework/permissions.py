from collections.abc import Callable
from functools import wraps
from typing import Concatenate

from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.request import Request

from .models import Student, Teacher, User
from .services import Role, get_roles

# A DRF view method: (self, request, *view args) -> response. `P` carries the extra
# parameters (e.g. `pk`), so decorated methods keep their exact signature.
type ViewMethod[S, **P, R] = Callable[Concatenate[S, Request, P], R]


def role_required[S, **P, R](
    *roles: Role,
) -> Callable[[ViewMethod[S, P, R]], ViewMethod[S, P, R]]:
    """Allow a view method only for users with at least one of `roles`.

    Use on DRF view methods (`get`, `post`, `list`, `create`, ...):

        @role_required(Role.TEACHER)
        def post(self, request, pk): ...

    Responds 401 for anonymous requests and 403 for users without a matching role.
    Role checks cost no extra queries: ProfileTokenAuthentication preloads the profiles.
    """
    if not roles:
        raise ValueError("role_required needs at least one role")

    def decorator(view_method: ViewMethod[S, P, R]) -> ViewMethod[S, P, R]:
        @wraps(view_method)
        def wrapper(self: S, request: Request, /, *args: P.args, **kwargs: P.kwargs) -> R:
            user = request.user
            if not isinstance(user, User):  # AnonymousUser: no valid token was sent
                raise NotAuthenticated()
            if not set(roles) & set(get_roles(user)):
                allowed = " or ".join(role.value for role in roles)
                raise PermissionDenied(f"Only a {allowed} can perform this action.")
            return view_method(self, request, *args, **kwargs)

        return wrapper

    return decorator


def current_teacher(request: Request) -> Teacher:
    """The requesting user's Teacher profile (403 if they aren't a teacher)."""
    user = request.user
    if not isinstance(user, User) or not user.is_teacher:
        raise PermissionDenied("Only a teacher can perform this action.")
    return user.teacher_profile


def current_student(request: Request) -> Student:
    """The requesting user's Student profile (403 if they aren't a student)."""
    user = request.user
    if not isinstance(user, User) or not user.is_student:
        raise PermissionDenied("Only a student can perform this action.")
    return user.student_profile
