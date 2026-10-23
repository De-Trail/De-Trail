import re


def split(text: str) -> list[tuple[int, str]]:

    stripped = text.strip()
    return [(0, stripped)] if stripped else []
