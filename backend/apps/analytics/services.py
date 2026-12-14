from apps.analytics.models import ActivityEvent


def activity_event_record(*, user, event: str, challenge_id: int | None = None) -> ActivityEvent:
    activity_event = ActivityEvent(user=user, event=event, challenge_id=challenge_id)
    activity_event.full_clean()
    activity_event.save()
    return activity_event
