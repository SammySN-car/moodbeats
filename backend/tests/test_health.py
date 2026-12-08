def test_root_endpoint(test_client):
    response = test_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"


def test_ensure_indexes_adds_indexes_missing_from_an_existing_database():
    from sqlalchemy import create_engine, inspect, text

    from database import Base
    from models import ensure_indexes

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:  # an older database: table present, new index absent
        connection.execute(text("DROP INDEX ix_songs_user_created"))
    assert "ix_songs_user_created" not in {ix["name"] for ix in inspect(engine).get_indexes("songs")}

    ensure_indexes(engine)
    ensure_indexes(engine)  # a second run is a no-op

    names = {ix["name"] for ix in inspect(engine).get_indexes("songs")}
    assert {"ix_songs_user_created", "ix_songs_user_mood_created"} <= names
