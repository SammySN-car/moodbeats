from tests.conftest import create_test_song


def test_list_songs_empty(test_client, test_user, auth_headers):
    response = test_client.get("/api/songs", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


def test_list_songs_with_data(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    create_test_song(db, test_user.id, "Song One", "Artist A")
    create_test_song(db, test_user.id, "Song Two", "Artist B")
    db.close()

    response = test_client.get("/api/songs", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2


def test_list_songs_with_mood_filter(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    create_test_song(db, test_user.id, "Chill Song", "Artist A")
    s2 = create_test_song(db, test_user.id, "Energetic Song", "Artist B")
    s2.mood = "energetic"
    db.commit()
    db.close()

    response = test_client.get("/api/songs?mood=chill", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["title"] == "Chill Song"


def test_get_song_count(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    create_test_song(db, test_user.id, "Song 1")
    create_test_song(db, test_user.id, "Song 2")
    db.close()

    response = test_client.get("/api/songs/count", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_get_single_song(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "My Song")
    song_id = song.id
    db.close()

    response = test_client.get(f"/api/songs/{song_id}", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["title"] == "My Song"


def test_get_nonexistent_song(test_client, test_user, auth_headers):
    response = test_client.get("/api/songs/99999", headers=auth_headers)
    assert response.status_code == 404


def test_delete_song(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    song = create_test_song(db, test_user.id, "Delete Me")
    song_id = song.id
    db.close()

    response = test_client.delete(f"/api/songs/{song_id}", headers=auth_headers)
    assert response.status_code == 204

    response = test_client.get(f"/api/songs/{song_id}", headers=auth_headers)
    assert response.status_code == 404


def test_songs_requires_auth(test_client):
    response = test_client.get("/api/songs")
    assert response.status_code in (401, 403)


def test_songs_pagination(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    for i in range(25):
        create_test_song(db, test_user.id, f"Song {i}")
    db.close()

    response = test_client.get("/api/songs?offset=0&limit=10", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) == 10

    response = test_client.get("/api/songs?offset=20&limit=10", headers=auth_headers)
    assert response.status_code == 200
    assert len(response.json()) == 5


def test_library_search_matches_title_or_artist_and_count_agrees(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal, create_test_song

    db = TestSessionLocal()
    create_test_song(db, test_user.id, "Midnight Drive", "Neon Coast")
    create_test_song(db, test_user.id, "Morning Light", "Slow Rivers")
    create_test_song(db, test_user.id, "Afternoon", "Midnight Choir")
    db.close()

    response = test_client.get("/api/songs?q=midnight", headers=auth_headers)
    assert response.status_code == 200
    assert sorted(song["title"] for song in response.json()) == ["Afternoon", "Midnight Drive"]

    count = test_client.get("/api/songs/count?q=midnight", headers=auth_headers).json()["count"]
    assert count == 2
    assert test_client.get("/api/songs/count", headers=auth_headers).json()["count"] == 3


def test_list_songs_sort_options(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    for title, artist, energy, plays in [("b", "Zed", 0.2, 5), ("a", "Amy", 0.9, 1), ("c", "Max", 0.5, 9)]:
        song = create_test_song(db, test_user.id, title=title, artist=artist)
        song.energy, song.play_count = energy, plays
    db.commit()
    db.close()

    def titles(sort):
        response = test_client.get("/api/songs", headers=auth_headers, params={"sort": sort})
        assert response.status_code == 200
        return [s["title"] for s in response.json()]

    assert titles("newest") == ["c", "a", "b"]
    assert titles("oldest") == ["b", "a", "c"]
    assert titles("title") == ["a", "b", "c"]
    assert titles("artist") == ["a", "c", "b"]
    assert titles("most_played") == ["c", "b", "a"]
    assert titles("energy") == ["a", "c", "b"]
    assert test_client.get("/api/songs", headers=auth_headers, params={"sort": "random"}).status_code == 422


def test_list_and_count_songs_filter_by_saved(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    kept = create_test_song(db, test_user.id, title="Kept")
    create_test_song(db, test_user.id, title="Other")
    kept.saved = True
    db.commit()
    db.close()

    saved = test_client.get("/api/songs", headers=auth_headers, params={"saved": "true"}).json()
    assert [s["title"] for s in saved] == ["Kept"]
    count = test_client.get("/api/songs/count", headers=auth_headers, params={"saved": "false"}).json()
    assert count == {"count": 1}


def test_library_search_treats_like_wildcards_literally(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    for title in ("100% Pure", "My_Song", "Mysong", "Plain"):
        create_test_song(db, test_user.id, title=title)
    db.close()

    def titles(q):
        response = test_client.get("/api/songs", headers=auth_headers, params={"q": q})
        return sorted(song["title"] for song in response.json())

    assert titles("%") == ["100% Pure"]
    assert titles("y_s") == ["My_Song"]
    assert test_client.get("/api/songs/count", headers=auth_headers, params={"q": "%"}).json() == {"count": 1}
