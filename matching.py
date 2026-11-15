from __future__ import annotations

import re
import unicodedata


def _tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[\w]+", normalized, flags=re.UNICODE)


def matched_need_terms(situation: str, needs: list[str]) -> list[str]:
    words = _tokens(situation)
    matches: list[str] = []
    for need in needs:
        phrase = _tokens(need)
        if not phrase:
            continue
        if any(words[index:index + len(phrase)] == phrase for index in range(len(words) - len(phrase) + 1)):
            matches.append(need)
    return matches


def region_is_supported(region: str, supported_regions: list[str]) -> bool:
    if not supported_regions:
        return True
    region_key = " ".join(_tokens(region))
    if not region_key:
        # Keep local leads visible when the user skips the optional location.
        return True
    supported_keys = [" ".join(_tokens(item)) for item in supported_regions]
    return any(
        region_key == item or region_key in item or item in region_key
        for item in supported_keys
    )
