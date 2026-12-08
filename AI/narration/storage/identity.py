"""Canonical entity keys shared by repository operations, independent of persistence."""
import hashlib
from urllib.parse import urlsplit, urlunsplit

def _key(value: str) -> str:
    return " ".join(value.casefold().split())


def _id(kind: str, value: str) -> str:
    return f"{kind}:{hashlib.sha256(value.encode('utf-8')).hexdigest()[:24]}"


def _url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Source URL must be absolute HTTP(S)")
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/",
                       parsed.query, ""))


