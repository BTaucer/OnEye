from django.core.management.base import BaseCommand, CommandError

from apps.core.exceptions import ApplicationError
from apps.users.services import user_make_staff


class Command(BaseCommand):
    help = "Promote an existing user to staff (admin) by e-mail."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--email", required=True)

    def handle(self, *args, email: str, **options) -> None:
        try:
            user = user_make_staff(email=email.lower())
        except ApplicationError as e:
            raise CommandError(e.message) from e
        self.stdout.write(self.style.SUCCESS(f"{user.email} is now staff."))
