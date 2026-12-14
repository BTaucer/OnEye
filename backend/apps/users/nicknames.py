import random

# (masculine, feminine, neuter) forms so the adjective agrees with the noun.
ADJECTIVES: list[tuple[str, str, str]] = [
    ("Brzi", "Brza", "Brzo"),
    ("Mudri", "Mudra", "Mudro"),
    ("Hrabri", "Hrabra", "Hrabro"),
    ("Tihi", "Tiha", "Tiho"),
    ("Veseli", "Vesela", "Veselo"),
    ("Mali", "Mala", "Malo"),
    ("Snazni", "Snazna", "Snazno"),
    ("Pametni", "Pametna", "Pametno"),
    ("Sretni", "Sretna", "Sretno"),
    ("Znatizeljni", "Znatiželjna", "Znatiželjno"),
    ("Ljubazni", "Ljubazna", "Ljubazno"),
    ("Oprezni", "Oprezna", "Oprezno"),
    ("Vedri", "Vedra", "Vedro"),
    ("Plavi", "Plava", "Plavo"),
    ("Zeleni", "Zelena", "Zeleno"),
    ("Zlatni", "Zlatna", "Zlatno"),
]

NOUNS: dict[int, list[str]] = {
    0: ["Lisac", "Medvjed", "Sokol", "Delfin", "Jazavac", "Orao", "Vuk", "Zec", "Galeb", "Ris"],
    1: ["Sova", "Lasta", "Vidra", "Kuna", "Zvijezda", "Munja", "Jela", "Ptica", "Vjeverica"],
    2: ["Janje", "Pile", "More", "Sunce", "Oblak", "Zrno", "Perce", "Jato"],
}


def nickname_generate(*, rng: random.Random | None = None) -> str:
    """Croatian adjective + noun + number, e.g. "BrziLisac42" or "TihaSova7"."""
    rng = rng or random.SystemRandom()
    gender = rng.choice(list(NOUNS))
    adjective = rng.choice(ADJECTIVES)[gender]
    return f"{adjective}{rng.choice(NOUNS[gender])}{rng.randint(1, 9999)}"
