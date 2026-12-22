def test_list_playlists_empty(test_client, test_user, auth_headers):
    response = test_client.get("/api/playlists", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == []


def test_list_playlists_requires_auth(test_client):
    response = test_client.get("/api/playlists")
    assert response.status_code in (401, 403)


def _make_playlist(client, headers, song_ids, name="Mix"):
    response = client.post("/api/playlists", headers=headers, json={"name": name, "song_ids": song_ids})
    assert response.status_code == 201
    return response.json()


def _song_ids(playlist):
    return [item["song"]["id"] for item in playlist["items"]]


def _songs(user_id, *titles):
    from tests.conftest import TestSessionLocal, create_test_song

    db = TestSessionLocal()
    ids = [create_test_song(db, user_id, title=t).id for t in titles]
    db.close()
    return ids


def test_list_playlists_paginates_and_filters_by_kind(test_client, test_user, auth_headers):
    from models import Playlist
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    for i in range(3):
        db.add(Playlist(user_id=test_user.id, name=f"manual {i}", is_auto=False))
    db.add(Playlist(user_id=test_user.id, name="ai", is_auto=True))
    db.commit()
    db.close()

    first = test_client.get("/api/playlists", headers=auth_headers, params={"limit": 2}).json()
    rest = test_client.get("/api/playlists", headers=auth_headers, params={"limit": 2, "offset": 2}).json()
    assert len(first) == 2 and len(rest) == 2
    assert {p["id"] for p in first}.isdisjoint({p["id"] for p in rest})

    auto = test_client.get("/api/playlists", headers=auth_headers, params={"is_auto": "true"}).json()
    assert [p["name"] for p in auto] == ["ai"]

    assert test_client.get("/api/playlists", headers=auth_headers, params={"limit": 0}).status_code == 422


def test_rename_playlist_keeps_unspecified_fields(test_client, test_user, auth_headers):
    playlist = _make_playlist(test_client, auth_headers, [])
    response = test_client.patch(
        f"/api/playlists/{playlist['id']}", headers=auth_headers, json={"description": "late night"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Mix"
    assert response.json()["description"] == "late night"

    renamed = test_client.patch(f"/api/playlists/{playlist['id']}", headers=auth_headers, json={"name": "Night"})
    assert renamed.json()["name"] == "Night"
    assert renamed.json()["description"] == "late night"

    empty = test_client.patch(f"/api/playlists/{playlist['id']}", headers=auth_headers, json={"name": ""})
    assert empty.status_code == 422


def test_add_songs_appends_and_skips_duplicates(test_client, test_user, auth_headers):
    a, b, c = _songs(test_user.id, "A", "B", "C")
    playlist = _make_playlist(test_client, auth_headers, [a])

    response = test_client.post(
        f"/api/playlists/{playlist['id']}/songs", headers=auth_headers, json={"song_ids": [b, a, c, b]}
    )
    assert response.status_code == 200
    assert _song_ids(response.json()) == [a, b, c]
    assert [item["position"] for item in response.json()["items"]] == [1, 2, 3]


def test_add_songs_rejects_songs_of_other_users(test_client, test_user, auth_headers):
    from models import User
    from tests.conftest import TestSessionLocal

    db = TestSessionLocal()
    other = User(name="Other", email="other@example.com", password_hash="x")
    db.add(other)
    db.commit()
    other_id = other.id
    db.close()
    (foreign,) = _songs(other_id, "Theirs")
    playlist = _make_playlist(test_client, auth_headers, [])

    response = test_client.post(
        f"/api/playlists/{playlist['id']}/songs", headers=auth_headers, json={"song_ids": [foreign]}
    )
    assert response.status_code == 400


def test_remove_song_closes_the_position_gap(test_client, test_user, auth_headers):
    a, b, c = _songs(test_user.id, "A", "B", "C")
    playlist = _make_playlist(test_client, auth_headers, [a, b, c])

    response = test_client.delete(f"/api/playlists/{playlist['id']}/songs/{b}", headers=auth_headers)
    assert response.status_code == 200
    assert _song_ids(response.json()) == [a, c]
    assert [item["position"] for item in response.json()["items"]] == [1, 2]

    # The song itself stays in the library.
    assert test_client.get(f"/api/songs/{b}", headers=auth_headers).status_code == 200
    missing = test_client.delete(f"/api/playlists/{playlist['id']}/songs/{b}", headers=auth_headers)
    assert missing.status_code == 404


def test_reorder_playlist(test_client, test_user, auth_headers):
    a, b, c = _songs(test_user.id, "A", "B", "C")
    playlist = _make_playlist(test_client, auth_headers, [a, b, c])

    response = test_client.put(
        f"/api/playlists/{playlist['id']}/order", headers=auth_headers, json={"song_ids": [c, a, b]}
    )
    assert response.status_code == 200
    assert _song_ids(response.json()) == [c, a, b]

    fetched = test_client.get(f"/api/playlists/{playlist['id']}", headers=auth_headers).json()
    assert _song_ids(fetched) == [c, a, b]

    partial = test_client.put(f"/api/playlists/{playlist['id']}/order", headers=auth_headers, json={"song_ids": [a, b]})
    assert partial.status_code == 400
    repeated = test_client.put(
        f"/api/playlists/{playlist['id']}/order", headers=auth_headers, json={"song_ids": [a, a, b, c]}
    )
    assert repeated.status_code == 400


def test_playlist_edits_are_scoped_to_the_owner(test_client, test_user, auth_headers):
    playlist = _make_playlist(test_client, auth_headers, [])
    from models import User
    from tests.conftest import TestSessionLocal
    from utils.auth import create_access_token

    db = TestSessionLocal()
    other = User(name="Other", email="other@example.com", password_hash="x")
    db.add(other)
    db.commit()
    other_headers = {"Authorization": f"Bearer {create_access_token(other.id)}"}
    db.close()

    response = test_client.patch(f"/api/playlists/{playlist['id']}", headers=other_headers, json={"name": "mine"})
    assert response.status_code == 404


def test_list_playlists_query_count_does_not_grow_with_tracks(test_client, test_user, auth_headers):
    from sqlalchemy import event

    from tests.conftest import engine

    def count_queries():
        statements = []

        def record(conn, cursor, statement, *args):
            statements.append(statement)

        event.listen(engine, "before_cursor_execute", record)
        try:
            response = test_client.get("/api/playlists", headers=auth_headers)
        finally:
            event.remove(engine, "before_cursor_execute", record)
        assert response.status_code == 200
        return len(statements), response.json()

    ids = _songs(test_user.id, "One", "Two", "Three")
    _make_playlist(test_client, auth_headers, ids[:1], name="small")
    small_count, _ = count_queries()

    for i in range(4):
        _make_playlist(test_client, auth_headers, ids, name=f"big {i}")
    big_count, playlists = count_queries()

    assert len(playlists) == 5
    assert big_count == small_count  # one query for playlists, one for items, one for songs
