from __future__ import annotations

import re
import unicodedata


def normalized_name(value: str) -> str:
    """Normalize spelling, without discarding meaningful words."""
    # NFKD does not transliterate Polish ł/Ł.
    value = value.casefold().replace("ł", "l")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(character for character in value if not unicodedata.combining(character))
    return re.sub(r"[\W_]+", " ", value, flags=re.UNICODE).strip()


