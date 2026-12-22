def test_register(test_client):
    response = test_client.post(
        "/api/auth/register", json={"name": "New User", "email": "new@example.com", "password": "password123"}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "New User"
    assert data["email"] == "new@example.com"
    assert "id" in data


def test_register_duplicate_email(test_client, test_user):
    response = test_client.post(
        "/api/auth/register", json={"name": "Another User", "email": "test@example.com", "password": "password123"}
    )
    assert response.status_code == 400


def test_login_success(test_client, test_user):
    response = test_client.post("/api/auth/login", json={"email": "test@example.com", "password": "testpass123"})
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["user_name"] == "Test User"


def test_login_wrong_password(test_client, test_user):
    response = test_client.post("/api/auth/login", json={"email": "test@example.com", "password": "wrongpassword"})
    assert response.status_code == 401


def test_login_nonexistent_user(test_client):
    response = test_client.post("/api/auth/login", json={"email": "nonexistent@example.com", "password": "password"})
    assert response.status_code == 401


def test_get_me(test_client, test_user, auth_headers):
    response = test_client.get("/api/auth/me", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "test@example.com"
    assert data["name"] == "Test User"


def test_get_me_no_token(test_client):
    response = test_client.get("/api/auth/me")
    assert response.status_code in (401, 403)


def test_login_is_rate_limited_per_client(test_client, test_user):
    from config import settings

    bad = {"email": "test@example.com", "password": "wrongpassword"}
    for _ in range(settings.AUTH_RATE_LIMIT):
        assert test_client.post("/api/auth/login", json=bad).status_code == 401

    blocked = test_client.post("/api/auth/login", json=bad)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) >= 1

    # Other routes are unaffected by the login budget.
    ok = test_client.post(
        "/api/auth/register", json={"name": "Other", "email": "other@example.com", "password": "password123"}
    )
    assert ok.status_code == 201


def test_sliding_window_limiter_frees_slots_after_the_window():
    from utils.rate_limit import SlidingWindowLimiter

    limiter = SlidingWindowLimiter(max_requests=2, window_seconds=0.05)
    assert limiter.hit("ip") is None
    assert limiter.hit("ip") is None
    assert limiter.hit("ip") is not None
    assert limiter.hit("other-ip") is None

    import time

    time.sleep(0.06)
    assert limiter.hit("ip") is None


def test_email_is_case_insensitive_for_register_and_login(test_client):
    created = test_client.post(
        "/api/auth/register", json={"name": "Ana", "email": "Ana.Lee@Example.com", "password": "secret123"}
    )
    assert created.status_code == 201
    assert created.json()["email"] == "ana.lee@example.com"

    duplicate = test_client.post(
        "/api/auth/register", json={"name": "Ana 2", "email": "ana.lee@example.com", "password": "secret123"}
    )
    assert duplicate.status_code == 400

    login = test_client.post("/api/auth/login", json={"email": "ANA.LEE@example.com", "password": "secret123"})
    assert login.status_code == 200


def test_login_finds_accounts_stored_with_mixed_case(test_client):
    from models import User
    from tests.conftest import TestSessionLocal
    from utils.auth import hash_password

    db = TestSessionLocal()
    db.add(User(name="Old", email="Old.User@example.com", password_hash=hash_password("secret123")))
    db.commit()
    db.close()

    login = test_client.post("/api/auth/login", json={"email": "old.user@example.com", "password": "secret123"})
    assert login.status_code == 200
