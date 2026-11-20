"""Manual, localized affiliate-offer drafts; no publishing occurs here."""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

from market_localization import MarketContextError, build_localized_market_copies
MAX_SOCIAL_TITLE_CHARS = 72


class SocialCopyError(ValueError):
    """Raised when a product is missing fields needed for a safe content draft."""


def _text(value: Any) -> str:
    if value is None:
        return ""
    try:
        if math.isnan(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = re.sub(r"\s+", " ", str(value)).strip()
    return "" if text.casefold() in {"nan", "<na>"} else text


def _category_hashtag(value: Any) -> str:
    category = _text(value)
    if not category:
        return ""
    ascii_text = unicodedata.normalize("NFKD", category).encode("ascii", "ignore").decode("ascii")
    stop_words = {"e", "de", "da", "do", "das", "dos", "para"}
    words = [
        word
        for word in re.findall(r"[A-Za-z0-9]+", ascii_text)
        if word.casefold() not in stop_words
    ]
    if not words:
        return ""
    tag = "#" + "".join(word[:1].upper() + word[1:] for word in words[:3])
    return tag if len(tag) <= 30 else ""


def build_manual_copies(row: Any) -> dict[str, str]:
    """Create localized channel drafts and preserve the submitted affiliate URL.

    Copy generation is a review-only operation. The shared builder validates
    market, language, link and program-specific approvals. Image authorization
    is required later for a Pinterest Pin, not for text-only drafts. This
    function never publishes or calls a network service.
    """
    try:
        copies = build_localized_market_copies(row)
    except MarketContextError as exc:
        raise SocialCopyError(str(exc)) from None
    except Exception:
        raise SocialCopyError("Não foi possível ler os dados deste produto.") from None

    category_tag = _category_hashtag(row.get("categoria"))
    hashtags = copies["hashtags"]
    if category_tag and category_tag.casefold() not in {tag.casefold() for tag in hashtags.split()}:
        hashtags = f"{hashtags} {category_tag}"
        for key in ("instagram", "tiktok"):
            copies[key] = copies[key].replace(copies["hashtags"], hashtags)
    copies["hashtags"] = hashtags
    return copies
