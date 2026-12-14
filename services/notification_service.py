"""Notification service encapsulating creation, listing, and read-state updates."""

from models import Notification, db


def create_notification(
    user_id: str,
    title: str,
    message: str,
    notif_type: str = "info",
    link: str | None = None,
) -> Notification:
    """Create and persist a user notification."""
    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notif_type=notif_type,
        link=link,
    )
    db.session.add(notif)
    db.session.commit()
    return notif


def list_user_notifications(user_id: str, limit: int = 10) -> list[Notification]:
    """Return most recent notifications for a user."""
    return (
        Notification.query.filter_by(user_id=user_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .all()
    )


def unread_count(user_id: str) -> int:
    """Count unread notifications for a user."""
    return Notification.query.filter_by(user_id=user_id, is_read=False).count()


def mark_read(user_id: str, notif_id: str) -> Notification | None:
    """Mark a single user notification as read; return None if not found."""
    notif = Notification.query.filter_by(id=notif_id, user_id=user_id).first()
    if notif is None:
        return None
    notif.is_read = True
    db.session.commit()
    return notif


def mark_all_read(user_id: str) -> int:
    """Mark all unread notifications for a user as read and return updated count."""
    updated = Notification.query.filter_by(user_id=user_id, is_read=False).update(
        {"is_read": True}, synchronize_session=False
    )
    db.session.commit()
    return int(updated or 0)
