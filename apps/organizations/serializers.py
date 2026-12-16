from rest_framework import serializers

from apps.organizations.models import Department, Organization, StaffMembership


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "code",
            "description",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class DepartmentSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
    )

    class Meta:
        model = Department
        fields = [
            "id",
            "organization",
            "organization_name",
            "name",
            "code",
            "description",
            "is_active",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_organization(self, organization):
        if not organization.is_active:
            raise serializers.ValidationError(
                "Cannot create or move a department to an inactive organization."
            )
        return organization


class StaffMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )
    user_full_name = serializers.CharField(
        source="user.full_name",
        read_only=True,
    )
    department_name = serializers.CharField(
        source="department.name",
        read_only=True,
    )

    class Meta:
        model = StaffMembership
        fields = [
            "id",
            "user",
            "user_email",
            "user_full_name",
            "department",
            "department_name",
            "position",
            "is_head",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate(self, attrs):
        user = attrs.get(
            "user",
            self.instance.user if self.instance else None,
        )
        department = attrs.get(
            "department",
            self.instance.department if self.instance else None,
        )

        errors = {}

        if user is not None:
            if user.role not in ("STAFF", "ADMIN"):
                errors["user"] = (
                    "Only STAFF or ADMIN users can have staff memberships."
                )
            elif not user.is_active:
                errors["user"] = "Inactive users cannot be assigned to departments."

        if department is not None:
            if not department.is_active:
                errors["department"] = "Department is inactive."
            elif not department.organization.is_active:
                errors["department"] = (
                    "The department's organization is inactive."
                )

        if errors:
            raise serializers.ValidationError(errors)

        return attrs
