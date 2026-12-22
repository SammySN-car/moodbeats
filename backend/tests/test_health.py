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


def test_health_reports_database_and_search_assets(test_client):
    response = test_client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] is True
    assert isinstance(data["faiss_index_loaded"], bool)
    assert isinstance(data["knowledge_base_loaded"], bool)


def test_health_returns_503_when_database_fails(test_client):
    from database import get_db
    from main import app

    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise RuntimeError("database is down")

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    response = test_client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
    assert response.json()["database"] is False


def test_cors_origins_are_read_from_a_comma_separated_setting():
    from config import Settings

    configured = Settings(CORS_ORIGINS=" https://a.example , https://b.example,,")
    assert configured.cors_origins == ["https://a.example", "https://b.example"]
