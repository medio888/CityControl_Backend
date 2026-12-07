from django.contrib import admin

from apps.reports.models import AssignmentHistory, Category, Report, ReportStatusHistory

admin.site.register(Category)
admin.site.register(Report)
admin.site.register(ReportStatusHistory)
admin.site.register(AssignmentHistory)
