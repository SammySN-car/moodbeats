"""The real utils.spotify and ml.lyrics_fetcher modules (conftest mocks both), with HTTP faked."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKEND = Path(__file__).resolve().parent.parent


def _load(relative_path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, BACKEND / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def spotify():
    return _load("utils/spotify.py", "spotify_under_test")


@pytest.fixture
def lyrics():
    return _load("ml/lyrics_fetcher.py", "lyrics_under_test")


TRACK_ID = "0VjIjW4GlUZAMYd2vXMi3b"


def test_track_info_without_a_title_does_not_borrow_another_songs_metadata(spotify, monkeypatch):
    """When oEmbed fails, iTunes used to be searched for "Unknown Track" and its first hit kept."""

    def failing_get(url, **kwargs):
        raise ConnectionError("offline")

    searches = []
    monkeypatch.setattr(spotify.requests, "get", failing_get)
    monkeypatch.setattr(spotify, "search_itunes", lambda q, **k: searches.append(q) or [{"artistName": "Someone"}])

    info = spotify.fetch_spotify_track_info(f"spotify:track:{TRACK_ID}")

    assert searches == []
    assert info["title"] == "Unknown Track"
    assert info["artist"] == "Unknown Artist"
    assert info["preview_url"] is None
    assert info["spotify_url"] == f"https://open.spotify.com/track/{TRACK_ID}"


def test_track_info_asks_oembed_about_the_canonical_url(spotify, monkeypatch):
    calls = []

    def fake_get(url, params=None, **kwargs):
        calls.append((url, params))
        return SimpleNamespace(status_code=200, json=lambda: {"title": "Blinding Lights"})

    monkeypatch.setattr(spotify.requests, "get", fake_get)
    monkeypatch.setattr(spotify, "search_itunes", lambda q, **k: [{"artistName": "The Weeknd"}])

    info = spotify.fetch_spotify_track_info(f"https://open.spotify.com/track/{TRACK_ID}?si=abc&utm_source=copy")

    assert calls == [("https://open.spotify.com/oembed", {"url": f"https://open.spotify.com/track/{TRACK_ID}"})]
    assert (info["title"], info["artist"]) == ("Blinding Lights", "The Weeknd")


def test_lyrics_lookup_encodes_artist_and_title(lyrics, monkeypatch):
    urls = []

    def fake_get(url, timeout):
        urls.append(url)
        return SimpleNamespace(status_code=200, json=lambda: {"lyrics": "la la"})

    monkeypatch.setattr(lyrics.requests, "get", fake_get)

    assert lyrics.fetch_lyrics("AC/DC", "Who Made Who?") == "la la"
    assert urls == ["https://api.lyrics.ovh/v1/AC%2FDC/Who%20Made%20Who%3F"]
