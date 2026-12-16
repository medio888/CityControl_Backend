from apps.notifications.models import Notification


def create_notification(
    recipient,
    title: str,
    message: str,
    report=None,
    event_type: str = Notification.EventType.GENERAL,
) -> Notification:
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        report=report,
        event_type=event_type,
    )
