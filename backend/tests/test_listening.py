import pytest

from tests.conftest import create_test_song


def test_record_play_event(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "Play Me")
    song_id = song.id
    db.close()

    response = test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": song_id, "event_type": "play", "duration_listened": 30.0},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["play_count"] == 1


def test_record_skip_event(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "Skip Me")
    song_id = song.id
    db.close()

    response = test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": song_id, "event_type": "skip", "duration_listened": 5.0},
    )
    assert response.status_code == 200
    assert response.json()["skip_count"] == 1


def test_record_save_event(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "Save Me")
    song_id = song.id
    db.close()

    response = test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": song_id, "event_type": "save", "duration_listened": 0},
    )
    assert response.status_code == 200
    assert response.json()["saved"] is True


def test_record_unsave_event(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "Unsave Me")
    song_id = song.id
    db.close()

    # Save first
    test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": song_id, "event_type": "save", "duration_listened": 0},
    )
    # Then unsave
    response = test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": song_id, "event_type": "unsave", "duration_listened": 0},
    )
    assert response.status_code == 200
    assert response.json()["saved"] is False


def test_listening_history(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "History Song")
    song_id = song.id
    db.close()

    test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": song_id, "event_type": "play", "duration_listened": 30.0},
    )

    response = test_client.get("/api/listening/history", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert data[0]["event_type"] == "play"


def test_listening_history_orders_same_timestamp_events_newest_first(test_client, test_user, auth_headers):
    from datetime import datetime

    from models import ListeningEvent
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "Tie")
    moment = datetime(2026, 1, 1, 12, 0, 0)
    for event_type in ("play", "skip", "save"):
        db.add(ListeningEvent(user_id=test_user.id, song_id=song.id, event_type=event_type, created_at=moment))
    db.commit()
    db.close()

    history = test_client.get("/api/listening/history", headers=auth_headers).json()

    assert [item["event_type"] for item in history] == ["save", "skip", "play"]


def test_play_count_increment_does_not_overwrite_a_concurrent_update(test_client, test_user, auth_headers, monkeypatch):
    """The counter is incremented in SQL, so an update made after the song row was read survives."""
    import routers.listening as listening
    from models import Song
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song_id = create_test_song(db, test_user.id, "Racy").id
    db.close()

    original_add = listening.ListeningEvent.__init__

    def concurrent_play(self, *args, **kwargs):
        other = TestSessionLocal()  # another request's play lands between our read and our write
        other.get(Song, song_id).play_count += 1
        other.commit()
        other.close()
        original_add(self, *args, **kwargs)

    monkeypatch.setattr(listening.ListeningEvent, "__init__", concurrent_play)
    body = test_client.post(
        "/api/listening/event", headers=auth_headers, json={"song_id": song_id, "event_type": "play"}
    ).json()

    assert body["play_count"] == 2


def test_listening_history_skips_events_of_deleted_songs(test_client, test_user, auth_headers, test_db):
    """Databases created before foreign keys were enforced can hold events whose song is gone."""
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    kept = create_test_song(db, test_user.id, "Still Here")
    gone = create_test_song(db, test_user.id, "Deleted Later")
    kept_id, gone_id = kept.id, gone.id
    db.close()

    for song_id in (kept_id, gone_id):
        test_client.post(
            "/api/listening/event",
            headers=auth_headers,
            json={"song_id": song_id, "event_type": "play", "duration_listened": 30.0},
        )

    from tests.conftest import engine

    # SQLite ignores the foreign_keys pragma inside a transaction, so use the raw connection.
    raw = engine.raw_connection()
    try:
        raw.commit()
        cursor = raw.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")  # no cascade: leave the event behind
        cursor.execute("DELETE FROM songs WHERE id = ?", (gone_id,))
        raw.commit()
        orphans = cursor.execute("SELECT count(*) FROM listening_events WHERE song_id = ?", (gone_id,)).fetchone()[0]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
    finally:
        raw.close()
    assert orphans == 1

    response = test_client.get("/api/listening/history", headers=auth_headers)
    assert response.status_code == 200
    assert [item["song_id"] for item in response.json()] == [kept_id]


def test_listening_event_nonexistent_song(test_client, test_user, auth_headers):
    response = test_client.post(
        "/api/listening/event",
        headers=auth_headers,
        json={"song_id": 99999, "event_type": "play", "duration_listened": 10.0},
    )
    assert response.status_code == 404


def test_listening_requires_auth(test_client):
    response = test_client.get("/api/listening/history")
    assert response.status_code in (401, 403)


def _add_songs_with_embeddings(user_id, count, play_counts=None):
    import json

    from tests.conftest import TestSessionLocal, create_test_song

    db = TestSessionLocal()
    ids = []
    for i in range(count):
        song = create_test_song(db, user_id, title=f"Taste {i}")
        song.embedding = json.dumps([float(i), 1.0, 0.0])
        song.play_count = (play_counts or [0] * count)[i]
        ids.append(song.id)
    db.commit()
    db.close()
    return ids


def test_taste_profile_starts_empty(test_client, test_user, auth_headers):
    response = test_client.get("/api/listening/taste", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {"has_taste": False, "songs_used": None, "updated_at": None}


def test_recompute_taste_profile_averages_song_embeddings(test_client, test_user, auth_headers):
    import json

    from models import User
    from tests.conftest import TestSessionLocal

    _add_songs_with_embeddings(test_user.id, 3, play_counts=[5, 3, 1])

    response = test_client.post("/api/listening/taste/recompute", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["has_taste"] is True
    assert response.json()["songs_used"] == 3

    db = TestSessionLocal()
    stored = json.loads(db.get(User, test_user.id).taste_vector)
    db.close()
    assert stored == pytest.approx([2**-0.5, 2**-0.5, 0.0])  # mean [1, 1, 0], scaled to unit length

    status = test_client.get("/api/listening/taste", headers=auth_headers).json()
    assert status["has_taste"] is True
    assert status["updated_at"] is not None


def test_taste_recompute_cadence_counts_only_this_users_events(test_client, test_user, auth_headers):
    from models import ListeningEvent, User
    from tests.conftest import TestSessionLocal, create_test_song

    (song_id,) = _add_songs_with_embeddings(test_user.id, 1)

    # Another user's activity pushes the global event id forward.
    db = TestSessionLocal()
    other = User(name="Other", email="other@example.com", password_hash="x")
    db.add(other)
    db.commit()
    other_song = create_test_song(db, other.id, title="Theirs")
    for _ in range(3):
        db.add(ListeningEvent(user_id=other.id, song_id=other_song.id, event_type="play"))
    db.commit()
    db.close()

    messages = []
    for _ in range(10):
        response = test_client.post(
            "/api/listening/event", headers=auth_headers, json={"song_id": song_id, "event_type": "play"}
        )
        messages.append(response.json()["message"])

    assert messages[:9] == [""] * 9
    assert messages[9] == "Taste vector recomputed (after 10 events)"


def test_taste_ignores_never_played_songs(test_client, test_user, auth_headers):
    """One played song among many unplayed ones: the profile is that song, not the library average."""
    import json

    from models import User
    from tests.conftest import TestSessionLocal

    _add_songs_with_embeddings(test_user.id, 8, play_counts=[0, 0, 0, 4, 0, 0, 0, 0])

    body = test_client.post("/api/listening/taste/recompute", headers=auth_headers).json()

    db = TestSessionLocal()
    stored = json.loads(db.get(User, test_user.id).taste_vector)
    db.close()
    assert body["songs_used"] == 1
    assert stored == pytest.approx([3 / 10**0.5, 1 / 10**0.5, 0.0])  # song 3's [3, 1, 0], unit length


def test_taste_falls_back_to_saved_songs(test_client, test_user, auth_headers):
    from models import Song
    from tests.conftest import TestSessionLocal

    ids = _add_songs_with_embeddings(test_user.id, 6)
    db = TestSessionLocal()
    db.get(Song, ids[2]).saved = True
    db.commit()
    db.close()

    body = test_client.post("/api/listening/taste/recompute", headers=auth_headers).json()

    assert body == {"has_taste": True, "songs_used": 1, "updated_at": body["updated_at"]}


def test_taste_endpoints_require_auth(test_client):
    assert test_client.get("/api/listening/taste").status_code in (401, 403)
    assert test_client.post("/api/listening/taste/recompute").status_code in (401, 403)
