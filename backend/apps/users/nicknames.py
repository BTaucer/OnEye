import random

NICKNAME_MIN = 10000
NICKNAME_MAX = 99999


def nickname_generate(*, rng: random.Random | None = None) -> str:
    """"Player NNNNN" with a random 5-digit number (10000-99999), e.g. "Player 48213"."""
    rng = rng or random.SystemRandom()
    return f"Player {rng.randint(NICKNAME_MIN, NICKNAME_MAX)}"
