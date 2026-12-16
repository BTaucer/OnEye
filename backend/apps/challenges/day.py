"""A round is open for a whole calendar day in the project time zone (Europe/Zagreb)."""

from datetime import date, datetime, time, timedelta

from django.utils import timezone


def day_bounds(*, day: date) -> tuple[datetime, datetime]:
    """`(opens_at, closes_at)`: 00:00 of `day` and 00:00 of the next day; correct on 23 and 25 hour days."""

    def midnight(d: date) -> datetime:
        return timezone.make_aware(datetime.combine(d, time.min))

    return midnight(day), midnight(day + timedelta(days=1))
