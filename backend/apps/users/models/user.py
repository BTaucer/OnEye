import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models

from apps.users.nicknames import nickname_generate

nickname_validator = RegexValidator(
    r"^[\w -]{3,30}$",
    "Nadimak smije imati 3 do 30 slova, brojeva, razmaka, _ ili -.",
)


class UserQuerySet(models.QuerySet):
    def visible_to(self, user) -> "UserQuerySet":
        if user is None:  # system actor: everything
            return self
        if not user.is_authenticated:
            return self.none()
        if user.is_staff:
            return self
        return self.filter(pk=user.pk)

    def active(self) -> "UserQuerySet":
        return self.filter(is_active=True)


class UserManager(BaseUserManager.from_queryset(UserQuerySet)):
    use_in_migrations = True

    def create_user(self, email: str, nickname: str | None = None, **extra) -> "User":
        user = self.model(
            email=self.normalize_email(email).lower(),
            nickname=nickname or nickname_generate(),
            **extra,
        )
        user.set_unusable_password()
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra) -> "User":
        user = self.create_user(email, is_staff=True, is_superuser=True, **extra)
        if password:
            user.set_password(password)
            user.save(update_fields=["password"])
        return user


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    google_sub = models.CharField(max_length=255, unique=True, null=True, blank=True)
    nickname = models.CharField(max_length=30, unique=True, validators=[nickname_validator])
    pseudonym = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    consented_at = models.DateTimeField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    def __str__(self) -> str:
        return self.email

    @property
    def has_consented(self) -> bool:
        return self.consented_at is not None
