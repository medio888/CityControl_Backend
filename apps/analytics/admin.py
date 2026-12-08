from django.contrib import admin

from apps.analytics.models import AuditLog

admin.site.register(AuditLog)
