def test_stats_empty(test_client, test_user, auth_headers):
    response = test_client.get("/api/analytics/stats", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_songs"] == 0


def test_mood_distribution_empty(test_client, test_user, auth_headers):
    response = test_client.get("/api/analytics/mood-distribution", headers=auth_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), dict)


def test_analytics_requires_auth(test_client):
    response = test_client.get("/api/analytics/stats")
    assert response.status_code in (401, 403)


def test_mood_map_returns_analysed_songs_only(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal, create_test_song

    db = TestSessionLocal()
    measured = create_test_song(db, test_user.id, "Measured")
    measured.valence, measured.energy, measured.mood = 0.8, 0.9, "euphoric"
    unanalysed = create_test_song(db, test_user.id, "Never Analysed")
    unanalysed.valence, unanalysed.energy, unanalysed.mood = 0.5, 0.5, "chill"
    db.commit()
    measured_id = measured.id
    db.close()

    response = test_client.get("/api/analytics/mood-map", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == [{"id": measured_id, "valence": 0.8, "energy": 0.9, "mood": "euphoric"}]


def test_mood_map_limits_each_mood(test_client, test_user, auth_headers, test_db):
    from tests.conftest import TestSessionLocal, create_test_song

    db = TestSessionLocal()
    for i in range(5):
        song = create_test_song(db, test_user.id, f"Sad {i}")
        song.valence, song.energy, song.mood = 0.2, 0.3, "sad"
    for i in range(2):
        song = create_test_song(db, test_user.id, f"Happy {i}")
        song.valence, song.energy, song.mood = 0.9, 0.8, "euphoric"
    db.commit()
    db.close()

    response = test_client.get("/api/analytics/mood-map?per_mood=3", headers=auth_headers)
    moods = [point["mood"] for point in response.json()]
    assert moods.count("sad") == 3
    assert moods.count("euphoric") == 2


def test_mood_map_requires_auth(test_client):
    response = test_client.get("/api/analytics/mood-map")
    assert response.status_code in (401, 403)


def _songs_with_counts(user_id, rows):
    from tests.conftest import TestSessionLocal, create_test_song

    db = TestSessionLocal()
    ids = {}
    for title, plays, skips, listen in rows:
        song = create_test_song(db, user_id, title=title)
        song.play_count, song.skip_count, song.total_listen_sec = plays, skips, listen
        ids[title] = song.id
    db.commit()
    db.close()
    return ids


def test_top_songs_ranks_by_the_chosen_signal(test_client, test_user, auth_headers):
    _songs_with_counts(
        test_user.id,
        [("Often", 9, 0, 100.0), ("Skipped", 1, 7, 5.0), ("Long", 2, 0, 900.0), ("Never", 0, 0, 0.0)],
    )

    def titles(by):
        response = test_client.get("/api/analytics/top-songs", headers=auth_headers, params={"by": by})
        assert response.status_code == 200
        return [s["title"] for s in response.json()]

    assert titles("plays") == ["Often", "Long", "Skipped"]
    assert titles("skips") == ["Skipped"]
    assert titles("listen_time") == ["Long", "Often", "Skipped"]

    limited = test_client.get("/api/analytics/top-songs", headers=auth_headers, params={"limit": 1}).json()
    assert [s["title"] for s in limited] == ["Often"]


def test_top_songs_rejects_unknown_signal(test_client, test_user, auth_headers):
    response = test_client.get("/api/analytics/top-songs", headers=auth_headers, params={"by": "likes"})
    assert response.status_code == 422


def test_top_songs_requires_auth(test_client):
    assert test_client.get("/api/analytics/top-songs").status_code in (401, 403)
