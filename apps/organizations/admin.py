from django.contrib import admin

from apps.organizations.models import Department, Organization, StaffMembership

admin.site.register(Organization)
admin.site.register(Department)
admin.site.register(StaffMembership)
