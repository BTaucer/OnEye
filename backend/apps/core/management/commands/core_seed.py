"""Seed demo data: staff user, consented players, AI/real placeholder images, today's round in `selection`
and drafts for the next 2 days (08:00 / 16:00 / 21:00, 4 AI + 4 real images each).

Idempotent: users and images are reused (matched by e-mail / seed title); today's round and the drafts are created only if
missing. `--reset-round` deletes today's round (and everything hanging off it) and creates a fresh one.
"""

import io
import random
from datetime import datetime, time, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFilter

from apps.challenges.selectors import challenge_list
from apps.challenges.services import challenge_create, challenge_delete
from apps.contents.models import Content
from apps.contents.selectors import content_list
from apps.contents.services import content_create
from apps.core.exceptions import ApplicationError
from apps.game.services import round_open
from apps.users.selectors import user_find_by_email
from apps.users.services import user_consent_give, user_create, user_make_staff

ADMIN_EMAIL = "admin@oneye.local"
PLAYER_COUNT = 8
AI_COUNT = 12  # 4 per day: today and the next 2 days
REAL_COUNT = 12
PER_DAY = 4
DRAFT_DAYS = 2
SIZE = (768, 768)


def _image_generate(*, seed: int) -> bytes:
    """Distinct abstract picture (gradient + translucent shapes + blur). Same recipe for AI and real."""
    rng = random.Random(seed)

    def colour() -> tuple[int, int, int]:
        return (rng.randrange(256), rng.randrange(256), rng.randrange(256))

    top, bottom = colour(), colour()
    img = Image.new("RGB", SIZE)
    draw = ImageDraw.Draw(img)
    for y in range(SIZE[1]):
        t = y / (SIZE[1] - 1)
        draw.line([(0, y), (SIZE[0], y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    overlay = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for _ in range(rng.randrange(8, 16)):
        x, y = rng.randrange(SIZE[0]), rng.randrange(SIZE[1])
        r = rng.randrange(40, 220)
        box = [x - r, y - r, x + r, y + r]
        fill = (*colour(), rng.randrange(70, 200))
        if rng.random() < 0.5:
            odraw.ellipse(box, fill=fill)
        else:
            odraw.rectangle(box, fill=fill)
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB").filter(ImageFilter.GaussianBlur(rng.choice([1, 3, 6])))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=88)  # layers: allow PIL encode to a buffer, not a model save
    return buffer.getvalue()


class Command(BaseCommand):
    help = "Seed demo users, placeholder images, today's challenge (selection) and drafts for the next 2 days."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--reset-round", action="store_true", help="Delete today's round and create a fresh one.")

    def handle(self, *args, reset_round: bool, **options) -> None:
        try:
            admin = self._user_ensure(email=ADMIN_EMAIL, staff=True)
            for n in range(1, PLAYER_COUNT + 1):
                self._user_ensure(email=f"igrac{n}@oneye.local")
            ai_ids = self._contents_ensure(admin=admin, origin=Content.Origin.AI, count=AI_COUNT)
            real_ids = self._contents_ensure(admin=admin, origin=Content.Origin.REAL, count=REAL_COUNT)
            self._round_ensure(admin=admin, ai_ids=ai_ids, real_ids=real_ids, reset=reset_round)
        except ApplicationError as exc:
            raise CommandError(exc.message) from exc

    def _user_ensure(self, *, email: str, staff: bool = False):
        user = user_find_by_email(user=None, email=email)
        if user is None:
            user = user_create(email=email)
            self.stdout.write(f"Created user {email}")
        user_consent_give(user=user)
        if staff and not user.is_staff:
            user = user_make_staff(email=email)
        return user

    def _contents_ensure(self, *, admin, origin: str, count: int) -> list[int]:
        # Titles are internal only (never sent to players) and do not hint at the origin.
        prefix = "seed-a" if origin == Content.Origin.AI else "seed-b"
        existing = {c.title: c.id for c in content_list(user=None, filters={"origin": origin}) if c.title.startswith(prefix)}
        for n in range(1, count + 1):
            title = f"{prefix}-{n}"
            if title in existing:
                continue
            seed = n * 7919 + (0 if origin == Content.Origin.AI else 104729)
            upload = SimpleUploadedFile(f"{title}.jpg", _image_generate(seed=seed), content_type="image/jpeg")
            content = content_create(user=admin, image=upload, origin=origin, title=title, category="demo")
            existing[title] = content.id
            self.stdout.write(f"Created {origin} image {title}")
        return [existing[f"{prefix}-{n}"] for n in range(1, count + 1)]

    def _round_ensure(self, *, admin, ai_ids: list[int], real_ids: list[int], reset: bool) -> None:
        today = timezone.localdate()
        current = challenge_list(user=None).filter(date=today).first()
        if current is not None and reset:
            challenge_delete(user=admin, challenge_id=current.id)
            self.stdout.write(f"Deleted round {current.id} ({today})")
            current = None
        if current is not None:
            self.stdout.write(f"Round for {today} already exists (status {current.status}); use --reset-round to recreate.")
        else:
            now = timezone.now()
            end_of_day = timezone.make_aware(datetime.combine(today, time(23, 59)))
            selection_ends = max(end_of_day - timedelta(hours=3), now + timedelta(hours=2))
            voting_ends = max(end_of_day, selection_ends + timedelta(hours=2))
            challenge = challenge_create(
                user=admin,
                data={
                    "date": today,
                    "title": f"Dnevni izazov {today:%d.%m.%Y.}",
                    "ai_option_ids": ai_ids[:PER_DAY],
                    "real_content_ids": real_ids[:PER_DAY],
                    "selection_starts_at": now - timedelta(minutes=1),
                    "selection_ends_at": selection_ends,
                    "voting_ends_at": voting_ends,
                    "jury_size": None,
                },
            )
            round_open(user=admin, challenge_id=challenge.id)
            self.stdout.write(self.style.SUCCESS(f"Round {challenge.id} ({today}) is open for selection until {selection_ends:%H:%M}."))
        for offset in range(1, DRAFT_DAYS + 1):
            self._draft_ensure(admin=admin, day=today + timedelta(days=offset), ai_ids=ai_ids, real_ids=real_ids, offset=offset)

    def _draft_ensure(self, *, admin, day, ai_ids: list[int], real_ids: list[int], offset: int) -> None:
        if challenge_list(user=None).filter(date=day).exists():
            return
        first, last = offset * PER_DAY, (offset + 1) * PER_DAY

        def at(hour: int) -> datetime:
            return timezone.make_aware(datetime.combine(day, time(hour)))

        challenge = challenge_create(
            user=admin,
            data={
                "date": day,
                "title": f"Dnevni izazov {day:%d.%m.%Y.}",
                "ai_option_ids": ai_ids[first:last],
                "real_content_ids": real_ids[first:last],
                "selection_starts_at": at(8),
                "selection_ends_at": at(16),
                "voting_ends_at": at(21),
                "jury_size": None,
            },
        )
        self.stdout.write(f"Draft {challenge.id} ({day}) scheduled: 08:00 / 16:00 / 21:00.")
