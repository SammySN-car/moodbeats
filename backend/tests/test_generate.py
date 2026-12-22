"""POST /api/playlists/generate with the ML pipeline replaced by fixed answers."""

from types import SimpleNamespace

import pytest

from tests.conftest import TestSessionLocal, create_test_song
from utils.curation import (
    clean_explanations,
    clean_quality_score,
    clean_recommendations,
    format_song_context,
    resolve_ordered_ids,
)


@pytest.fixture
def library(test_user):
    from models import User

    db = TestSessionLocal()
    # Another user's songs take IDs 1..10, so a positional answer cannot pass for a real ID.
    other = User(name="Other", email="other@example.com", password_hash="x")
    db.add(other)
    db.commit()
    for i in range(10):
        create_test_song(db, other.id, title=f"Filler {i}")
    ids = [create_test_song(db, test_user.id, title=f"Song {i}").id for i in range(4)]
    db.close()
    return ids


@pytest.fixture
def pipeline(monkeypatch, library):
    """Rank the user's library in ID order and let each test choose the DJ's answer."""
    import routers.playlists as playlists

    def rank(prompt, user_songs, planner_plan=None, taste_vector=None):
        return [(1.0 - i * 0.1, s) for i, s in enumerate(sorted(user_songs, key=lambda s: s.id))]

    state = {"curation": {}}
    monkeypatch.setattr(playlists.settings, "PLANNER_ENABLED", False)
    monkeypatch.setattr(playlists, "faiss_service", SimpleNamespace(is_loaded=False))
    monkeypatch.setattr(playlists, "pytorch_database_rag_search", rank)
    monkeypatch.setattr(playlists, "generate_ai_dj_synthesis", lambda *a, **k: state["curation"])
    monkeypatch.setattr(playlists, "enrich_discovered_songs", lambda songs: songs)
    return state


def _generate(client, headers):
    response = client.post("/api/playlists/generate", headers=headers, json={"prompt": "rainy night"})
    assert response.status_code == 201, response.text
    return response.json()


def test_generate_keeps_the_djs_order_of_real_ids(test_client, auth_headers, library, pipeline):
    a, _, c, d = library
    pipeline["curation"] = {"playlist_title": "Rain", "ordered_library_ids": [c, a, str(d), c]}

    body = _generate(test_client, auth_headers)

    assert [item["song"]["id"] for item in body["items"]] == [c, a, d]
    assert body["name"] == "Rain"


def test_generate_survives_a_malformed_dj_answer(test_client, auth_headers, library, pipeline):
    """Each of these fields used to fail the request with a 500 after the playlist was saved."""
    pipeline["curation"] = {
        "playlist_title": None,
        "ordered_library_ids": ["abc", None, 999999],
        "track_explanations": ["not", "a", "dict"],
        "new_song_recommendations": ["just a string", {"title": "No artist"}, {"title": "T", "artist": "A"}],
        "quality_score": "8/10",
        "quality_notes": {"oops": 1},
    }

    body = _generate(test_client, auth_headers)

    assert [item["song"]["id"] for item in body["items"]] == library  # falls back to the ranking
    assert body["name"] == "AI Curated Playlist"
    assert body["track_explanations"] == {}
    assert [r["title"] for r in body["new_recommendations"]] == ["T"]
    assert body["quality_score"] == 8
    assert body["quality_notes"] is None


def test_generate_keeps_explanations_only_for_songs_in_the_playlist(test_client, auth_headers, library, pipeline):
    a, b, _, _ = library
    pipeline["curation"] = {
        "ordered_library_ids": [a, b],
        "track_explanations": {str(a): "opens soft", "song_id": "template text", "424242": "unknown"},
    }

    body = _generate(test_client, auth_headers)

    assert body["track_explanations"] == {str(a): "opens soft"}


def test_song_context_gives_the_model_the_database_ids():
    class S:
        def __init__(self, id):
            self.id, self.title, self.artist, self.mood, self.tempo, self.energy = id, "T", "A", "chill", None, 0.4

    context = format_song_context([(0.9, S(43)), (0.8, S(44))], max_songs=12)

    assert "id=43" in context and "id=44" in context  # a None tempo no longer raises either


def test_resolve_ordered_ids_maps_positions_and_drops_junk():
    assert resolve_ordered_ids([2, 1, 7], [43, 44, 45]) == [44, 43]
    assert resolve_ordered_ids("garbage", [43, 44]) == [43, 44]
    assert resolve_ordered_ids([], []) == []


def test_curation_cleaners():
    assert clean_quality_score(7.6) == 8
    assert clean_quality_score("12") == 10
    assert clean_quality_score(True) is None
    assert clean_explanations({"5": " ok ", "6": 3}, [5, 6]) == {5: "ok"}
    assert clean_recommendations([{"title": " X ", "artist": "Y", "reason": 4}]) == [
        {"title": "X", "artist": "Y", "reason": None}
    ]
