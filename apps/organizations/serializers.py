from rest_framework import serializers

from apps.organizations.models import Department, Organization, StaffMembership


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "code", "description", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]


class DepartmentSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name", read_only=True)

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


class StaffMembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_full_name = serializers.CharField(source="user.full_name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)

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
