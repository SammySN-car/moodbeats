"""Turn the AI DJ's JSON answer into data the API can store and return.

The model's output is untrusted: IDs may be strings, positions or unknown songs, explanations may
be keyed by anything, the score may be "8/10". Everything is checked here so a malformed answer
degrades the playlist instead of failing the request after the playlist row was already written."""

import re
from typing import Any


def format_song_context(ranked_songs: list, max_songs: int) -> str:
    """One numbered line per candidate, carrying the database ID the model must answer with."""
    lines = []
    for i, (score, song) in enumerate(ranked_songs[:max_songs], start=1):
        lines.append(
            f'{i}. id={song.id} "{song.title}" by {song.artist} | Mood: {song.mood} | '
            f"BPM: {(song.tempo or 0):.0f} | Energy: {(song.energy or 0):.2f} | Relevance: {score:.4f}"
        )
    return "\n".join(lines)


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        return int(value.strip())
    return None


def resolve_ordered_ids(raw_ids: Any, ranked_ids: list[int]) -> list[int]:
    """Map the model's ordering onto real candidate IDs: known IDs first, else 1-based positions.

    Unknown values and repeats are dropped. If nothing usable remains the ranking order is used,
    so a library that matched never yields an empty playlist."""
    known = set(ranked_ids)
    ordered: list[int] = []
    if isinstance(raw_ids, list):
        for raw in raw_ids:
            value = _as_int(raw)
            if value is None:
                continue
            if value in known:
                song_id = value
            elif 1 <= value <= len(ranked_ids):
                song_id = ranked_ids[value - 1]
            else:
                continue
            if song_id not in ordered:
                ordered.append(song_id)
    return ordered or list(ranked_ids)


def clean_explanations(raw: Any, song_ids: list[int]) -> dict[int, str]:
    """Keep explanations whose key is one of the playlist's song IDs and whose text is a string."""
    if not isinstance(raw, dict):
        return {}
    allowed = set(song_ids)
    cleaned: dict[int, str] = {}
    for key, text in raw.items():
        song_id = _as_int(key)
        if song_id in allowed and isinstance(text, str) and text.strip():
            cleaned[song_id] = text.strip()
    return cleaned


def clean_quality_score(raw: Any) -> int | None:
    """A 1-10 score from 7, 7.5, "7" or "7/10"; anything else is None."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int | float):
        value = float(raw)
    elif isinstance(raw, str):
        match = re.match(r"\s*(\d+(?:\.\d+)?)", raw)
        if not match:
            return None
        value = float(match.group(1))
    else:
        return None
    return max(0, min(10, round(value)))


def clean_recommendations(raw: Any) -> list[dict]:
    """Suggestions that have a non-empty title and artist, with string fields only."""
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        title, artist = item.get("title"), item.get("artist")
        if not (isinstance(title, str) and title.strip() and isinstance(artist, str) and artist.strip()):
            continue
        reason = item.get("reason")
        cleaned.append(
            {"title": title.strip(), "artist": artist.strip(), "reason": reason if isinstance(reason, str) else None}
        )
    return cleaned


def clean_text(raw: Any, default: str, max_length: int) -> str:
    return raw.strip()[:max_length] if isinstance(raw, str) and raw.strip() else default
