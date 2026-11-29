from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from .models import Assignment, Teacher, User
from .services import Role, get_roles, register_user


class UserSerializer(serializers.ModelSerializer):
    roles = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "roles"]

    def get_roles(self, user: User) -> list[str]:
        return [role.value for role in get_roles(user)]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={"input_type": "password"})
    role = serializers.ChoiceField(choices=[r.value for r in Role], write_only=True)

    class Meta:
        model = User
        fields = ["username", "password", "first_name", "last_name", "role"]

    def validate(self, attrs: dict) -> dict:
        # Run Django's password validators (length, common passwords, similarity to username).
        candidate = User(
            username=attrs["username"],
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data: dict) -> User:
        return register_user(
            username=validated_data["username"],
            password=validated_data["password"],
            role=Role(validated_data["role"]),
            first_name=validated_data.get("first_name", ""),
            last_name=validated_data.get("last_name", ""),
        )


class AuthResponseSerializer(serializers.Serializer):
    """Returned by register and login. Send the token as `Authorization: Token <token>`."""

    token = serializers.CharField()
    user = UserSerializer()


class TeacherSummarySerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = Teacher
        fields = ["id", "name"]


class AssignmentSerializer(serializers.ModelSerializer):
    created_by = TeacherSummarySerializer(read_only=True)

    class Meta:
        model = Assignment
        fields = ["id", "name", "description", "due_date", "created_by", "created_at"]
        read_only_fields = ["id", "created_by", "created_at"]

    def validate_due_date(self, value):
        if value is not None and value <= timezone.now():
            raise serializers.ValidationError("Due date must be in the future.")
        return value
