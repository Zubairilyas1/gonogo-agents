"""Canonical URLs and card ids.

The same product reached through different links (http/https, www., a trailing
slash, tracking parameters) must get the same card id:

    card id = "card_" + first 12 hex characters of sha1(canonical URL)
"""

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PARAMS = {"ref", "ref_src", "fbclid", "gclid", "mc_cid", "mc_eid"}


def canonical_url(url: str) -> str | None:
    """Normalised http(s) URL, or None if it is not a usable web address."""
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    host = parts.hostname.lower().removeprefix("www.")
    if parts.port and parts.port not in (80, 443):
        host = f"{host}:{parts.port}"
    path = parts.path.rstrip("/") or ""
    query = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_PARAMS
    )
    return urlunsplit(("https", host, path, urlencode(query), ""))


def card_id_for(canonical: str) -> str:
    return "card_" + hashlib.sha1(canonical.encode()).hexdigest()[:12]
