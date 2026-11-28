from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token


class ProfileTokenAuthentication(TokenAuthentication):
    """Token auth that loads the user's role profiles in the same query as the token.

    `request.user.is_student` / `is_teacher` (and the profiles themselves) then cost no
    extra queries in permission checks or views. Missing profiles are cached as "none".

    Mirrors DRF's `TokenAuthentication.authenticate_credentials`, changing only the
    `select_related`; re-check it against DRF when upgrading.
    """

    def authenticate_credentials(self, key: str) -> tuple:
        try:
            token = Token.objects.select_related(
                "user", "user__student_profile", "user__teacher_profile"
            ).get(key=key)
        except Token.DoesNotExist as exc:
            raise exceptions.AuthenticationFailed(_("Invalid token.")) from exc

        if not token.user.is_active:
            raise exceptions.AuthenticationFailed(_("User inactive or deleted."))

        return (token.user, token)
