from dataclasses import dataclass

from django.conf import settings
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from apps.core.exceptions import ApplicationError


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str


def google_identity_verify(*, credential: str) -> GoogleIdentity:
    """Verify a Google Identity Services ID token and return who it belongs to."""
    if not settings.GOOGLE_CLIENT_ID:
        raise ApplicationError("Google prijava nije podešena.")
    try:
        claims = id_token.verify_oauth2_token(
            credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID
        )
    except ValueError as e:
        raise ApplicationError("Google prijava nije uspjela.") from e
    if not claims.get("email") or not claims.get("email_verified"):
        raise ApplicationError("Google račun nema potvrđenu e-poštu.")
    return GoogleIdentity(sub=claims["sub"], email=claims["email"].lower())
