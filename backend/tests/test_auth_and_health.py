from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.db.dependencies import get_db
from app.main import app
from app.models.user import User


def test_root_and_health(client: TestClient) -> None:
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["status"] == "running"

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json() == {"status": "healthy"}


def test_health_returns_503_when_db_fails(client: TestClient) -> None:
    class BrokenDB:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("DB down")

    def broken_db():
        yield BrokenDB()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = broken_db
    try:
        res = client.get("/health")
        assert res.status_code == 503
        assert res.json() == {"status": "unhealthy"}
    finally:
        if previous is not None:
            app.dependency_overrides[get_db] = previous


def test_cors_allows_frontend_origin(client: TestClient) -> None:
    res = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_register_returns_token_and_user_profile(client: TestClient) -> None:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "name": "  Ada Lovelace  ",
            "email": "ADA@Example.com",
            "password": "ValidPassword123",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and data["access_token"]
    assert isinstance(data["user"]["id"], str)
    assert data["user"]["name"] == "Ada Lovelace"
    assert data["user"]["email"] == "ada@example.com"

    dup = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Ada Two",
            "email": "ada@example.com",
            "password": "ValidPassword123",
        },
    )
    assert dup.status_code == 409


def test_login_json_and_oauth_form(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Grace Hopper",
            "email": "grace@example.com",
            "password": "ValidPassword123",
        },
    )
    assert reg.status_code == 201

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "GRACE@example.com", "password": "ValidPassword123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    assert login_res.json()["user"]["email"] == "grace@example.com"

    token_res = client.post(
        "/api/v1/auth/token",
        data={"username": "grace@example.com", "password": "ValidPassword123"},
    )
    assert token_res.status_code == 200
    assert token_res.json()["access_token"]

    profile_res = client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile_res.status_code == 200
    assert profile_res.json()["name"] == "Grace Hopper"


def test_inactive_user_cannot_login_or_access_profile(
    client: TestClient,
    db_session_factory: sessionmaker,
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Inactive User",
            "email": "inactive@example.com",
            "password": "ValidPassword123",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "inactive@example.com"))
        assert user is not None
        user.is_active = False
        db.commit()

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": "ValidPassword123"},
    )
    assert login_res.status_code == 403

    profile_res = client.get(
        "/api/v1/auth/profile",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert profile_res.status_code == 401


def test_auth_rate_limiter_blocks_excess_requests(client: TestClient) -> None:
    app.state.auth_rate_limit_requests = 2
    app.state.auth_rate_limit_window_seconds = 60

    for _ in range(2):
        res = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword123"},
        )
        assert res.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123"},
    )
    assert blocked.status_code == 429
    assert "Too many requests" in blocked.json()["detail"]


def test_refresh_rotation_logout_and_session_isolation(
    client: TestClient,
    second_user_headers: dict[str, str],
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Session Owner",
            "email": "sessions@example.com",
            "password": "ValidPassword123",
        },
        headers={"User-Agent": "TestBrowser/1.0"},
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    token1 = reg_data["access_token"]
    refresh1 = reg_data["refresh_token"]
    session1_id = reg_data["session_id"]
    assert refresh1
    assert session1_id

    # Second login creates a second active session.
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "sessions@example.com", "password": "ValidPassword123"},
        headers={"User-Agent": "MobileApp/2.0"},
    )
    assert login2.status_code == 200
    token2 = login2.json()["access_token"]
    refresh2 = login2.json()["refresh_token"]

    sessions_res = client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert sessions_res.status_code == 200
    sessions = sessions_res.json()
    assert len(sessions) == 2
    assert any(s["isCurrent"] and s["userAgent"] == "MobileApp/2.0" for s in sessions)

    # User 2 cannot revoke User 1's session.
    cross_revoke = client.delete(
        f"/api/v1/auth/sessions/{session1_id}",
        headers=second_user_headers,
    )
    assert cross_revoke.status_code == 404

    # Refresh token rotates and invalidates the previous refresh token.
    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh1},
    )
    assert refreshed.status_code == 200
    rotated_access = refreshed.json()["access_token"]
    rotated_refresh = refreshed.json()["refresh_token"]
    assert rotated_refresh != refresh1

    reused_old = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh1},
    )
    assert reused_old.status_code == 401

    # Previous access token for session 1 is immediately invalid after rotation,
    # while rotated access token works.
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {token1}"},
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {rotated_access}"},
        ).status_code
        == 200
    )

    # Logout revokes session 1 access and refresh tokens immediately.
    logout_res = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {rotated_access}"},
        json={"refresh_token": rotated_refresh},
    )
    assert logout_res.status_code == 200
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {rotated_access}"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": rotated_refresh},
        ).status_code
        == 401
    )

    # Session 2 stays valid until logout-all.
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {token2}"},
        ).status_code
        == 200
    )
    logout_all = client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {token2}"},
        json={"keepCurrent": False},
    )
    assert logout_all.status_code == 200
    assert (
        client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh2},
        ).status_code
        == 401
    )


def test_profile_update_change_password_and_reset_flow(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
) -> None:
    # Profile update persists fields and rejects duplicate email.
    patch_res = client.patch(
        "/api/v1/auth/profile",
        headers=auth_headers,
        json={
            "name": "Sarnava Updated",
            "fieldOfStudy": "Machine Learning",
            "bio": "Preparing for finals",
            "dailyCardsGoal": 35,
            "dailyStudyMinutesGoal": 60,
            "preferredQuizDifficulty": "Hard",
            "preferredExplanationLevel": "University Exam",
        },
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["name"] == "Sarnava Updated"
    assert updated["fieldOfStudy"] == "Machine Learning"
    assert updated["dailyCardsGoal"] == 35
    assert updated["preferredQuizDifficulty"] == "Hard"
    assert updated["preferredExplanationLevel"] == "University Exam"

    conflict = client.patch(
        "/api/v1/auth/profile",
        headers=auth_headers,
        json={"email": "member2@example.com"},
    )
    assert conflict.status_code == 409

    # Change password validates current password and updates hash.
    bad_pw = client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers,
        json={
            "currentPassword": "WrongCurrentPassword",
            "newPassword": "BrandNewPassword123",
        },
    )
    assert bad_pw.status_code == 400

    good_pw = client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers,
        json={
            "currentPassword": "StrongPassword123",
            "newPassword": "BrandNewPassword123",
        },
    )
    assert good_pw.status_code == 200

    relogin = client.post(
        "/api/v1/auth/login",
        json={"email": "member1@example.com", "password": "BrandNewPassword123"},
    )
    assert relogin.status_code == 200
    active_token = relogin.json()["access_token"]

    # Forgot password captures token via notifier hook without leaking unknown emails.
    captured_resets: list[tuple[str, str]] = []
    app.state.password_reset_notifier = lambda email, raw_token, _url: captured_resets.append(
        (email, raw_token)
    )

    unknown_res = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "missing@example.com"},
    )
    assert unknown_res.status_code == 200
    assert captured_resets == []

    forgot_res = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "member1@example.com"},
    )
    assert forgot_res.status_code == 200
    assert len(captured_resets) == 1
    reset_token = captured_resets[0][1]

    reset_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "newPassword": "FinalResetPassword123"},
    )
    assert reset_res.status_code == 200

    # Active sessions are invalidated and token cannot be reused.
    assert (
        client.get(
            "/api/v1/auth/profile",
            headers={"Authorization": f"Bearer {active_token}"},
        ).status_code
        == 401
    )
    reuse_res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "newPassword": "AnotherPassword123"},
    )
    assert reuse_res.status_code == 400

    final_login = client.post(
        "/api/v1/auth/login",
        json={"email": "member1@example.com", "password": "FinalResetPassword123"},
    )
    assert final_login.status_code == 200
    assert second_user_headers["Authorization"].startswith("Bearer ")
