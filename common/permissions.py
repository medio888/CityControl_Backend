from rest_framework.permissions import BasePermission


class IsAdminRole(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role == "ADMIN" or user.is_superuser)
        )


class IsStaffOrAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role in ("STAFF", "ADMIN") or user.is_superuser)
        )


class IsVerifiedResidentOrStaff(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.role in ("STAFF", "ADMIN") or user.is_superuser:
            return True
        return user.role == "RESIDENT" and user.is_email_verified
