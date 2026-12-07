from apps.analytics.models import AuditLog


def log_audit_event(actor, action: str, target_type: str, target_id: str, metadata: dict | None = None):
    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target_type=target_type,
        target_id=str(target_id),
        metadata=metadata or {},
    )
