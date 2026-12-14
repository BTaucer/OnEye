from django.core.management.base import BaseCommand, CommandError

from apps.core.exceptions import ApplicationError
from apps.game.services import round_advance_due


class Command(BaseCommand):
    help = "Advance challenges whose selection or voting time has ended."

    def handle(self, *args, **options) -> None:
        try:
            done = round_advance_due(user=None)
        except ApplicationError as exc:
            raise CommandError(exc.message) from exc
        skipped = [line for line in done if "preskočeno" in line]
        for line in done:
            self.stdout.write(self.style.WARNING(line) if line in skipped else line)
        self.stdout.write(self.style.SUCCESS(f"Advanced {len(done) - len(skipped)} step(s), skipped {len(skipped)}."))
