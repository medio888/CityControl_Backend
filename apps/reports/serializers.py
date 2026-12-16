from rest_framework import serializers

from apps.reports.models import (
    AssignmentHistory,
    Category,
    Report,
    ReportStatus,
    ReportStatusHistory,
)
from apps.reports.services.workflow import validate_bishkek_coordinates


class CategorySerializer(serializers.ModelSerializer):
    default_department_name = serializers.CharField(
        source="default_department.name",
        read_only=True,
    )

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "default_department",
            "default_department_name",
            "sla_hours",
            "is_active",
        ]

    def validate_default_department(self, department):
        if department is not None and (
            not department.is_active
            or not department.organization.is_active
        ):
            raise serializers.ValidationError(
                "Cannot use an inactive department."
            )

        return department


class ReportStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_email = serializers.EmailField(
        source="changed_by.email",
        read_only=True,
    )

    class Meta:
        model = ReportStatusHistory
        fields = [
            "id",
            "from_status",
            "to_status",
            "changed_by",
            "changed_by_email",
            "comment",
            "created_at",
        ]


class AssignmentHistorySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(
        source="department.name",
        read_only=True,
    )
    assignee_email = serializers.EmailField(
        source="assignee.email",
        read_only=True,
    )
    assigned_by_email = serializers.EmailField(
        source="assigned_by.email",
        read_only=True,
    )

    class Meta:
        model = AssignmentHistory
        fields = [
            "id",
            "report",
            "department",
            "department_name",
            "assignee",
            "assignee_email",
            "assigned_by",
            "assigned_by_email",
            "note",
            "created_at",
        ]


class ReportSerializer(serializers.ModelSerializer):
    author_email = serializers.EmailField(
        source="author.email",
        read_only=True,
    )
    category_name = serializers.CharField(
        source="category.name",
        read_only=True,
    )
    department_name = serializers.CharField(
        source="department.name",
        read_only=True,
    )
    assignee_email = serializers.EmailField(
        source="assignee.email",
        read_only=True,
    )
    is_overdue = serializers.BooleanField(read_only=True)
    status_history = ReportStatusHistorySerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Report
        fields = [
            "id",
            "public_number",
            "author",
            "author_email",
            "category",
            "category_name",
            "title",
            "description",
            "address",
            "latitude",
            "longitude",
            "status",
            "rejection_reason",
            "resolution_note",
            "department",
            "department_name",
            "assignee",
            "assignee_email",
            "due_at",
            "resolved_at",
            "closed_at",
            "is_overdue",
            "created_at",
            "updated_at",
            "status_history",
        ]

        read_only_fields = [
            "id",
            "public_number",
            "author",
            "status",
            "rejection_reason",
            "resolution_note",
            "department",
            "assignee",
            "due_at",
            "resolved_at",
            "closed_at",
            "created_at",
            "updated_at",
        ]

    def validate_category(self, category):
        if not category.is_active:
            raise serializers.ValidationError(
                "This category is inactive."
            )

        return category

    def validate(self, attrs):
        lat = attrs.get("latitude")
        lon = attrs.get("longitude")

        if lat is not None and lon is not None:
            try:
                validate_bishkek_coordinates(lat, lon)
            except ValueError as exc:
                raise serializers.ValidationError(
                    {"coordinates": str(exc)}
                ) from exc

        return attrs


class ChangeStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=ReportStatus.choices,
    )
    comment = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
    resolution_note = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )


class AssignReportSerializer(serializers.Serializer):
    department = serializers.IntegerField(
        required=False,
        allow_null=True,
    )
    assignee = serializers.IntegerField(
        required=False,
        allow_null=True,
    )
    note = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )
