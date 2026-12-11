"""Integration tests for authentication, CSRF protection, and timezone utilities."""

from __future__ import annotations

from app.extensions import db
from app.models.user import User
from app.services.timezone_service import get_zoneinfo, is_valid_timezone, local_today
from tests.conftest import extract_csrf_token


def test_timezone_service_validation():
    assert is_valid_timezone("UTC") is True
    assert is_valid_timezone("America/New_York") is True
    assert is_valid_timezone("Asia/Riyadh") is True
    assert is_valid_timezone("Invalid/Zone") is False
    assert str(get_zoneinfo("Invalid/Zone")) == "UTC"
    assert local_today("America/New_York") is not None


def test_register_login_settings_and_logout_flow(client, app):
    # Register
    reg_get = client.get("/register")
    assert reg_get.status_code == 200
    csrf_token = extract_csrf_token(reg_get.get_data(as_text=True))

    reg_post = client.post(
        "/register",
        data={
            "csrf_token": csrf_token,
            "display_name": "Alex Builder",
            "email": "Alex@Example.com",
            "password": "SecurePassword123",
            "confirm_password": "SecurePassword123",
            "timezone": "America/New_York",
        },
        follow_redirects=True,
    )
    assert reg_post.status_code == 200
    assert b"Shape your personal development system" in reg_post.data

    user = db.session.query(User).filter_by(email="alex@example.com").one()
    assert user.timezone == "America/New_York"
    assert user.onboarding_completed is False

    # Update preferences
    settings_get = client.get("/settings")
    assert settings_get.status_code == 200
    csrf_token = extract_csrf_token(settings_get.get_data(as_text=True))

    settings_post = client.post(
        "/settings",
        data={
            "csrf_token": csrf_token,
            "display_name": "Alex B.",
            "timezone": "Europe/London",
            "weekly_review_day": "0",
            "default_focus_minutes": "45",
        },
        follow_redirects=True,
    )
    assert settings_post.status_code == 200
    assert b"Preferences updated." in settings_post.data

    db.session.refresh(user)
    assert user.display_name == "Alex B."
    assert user.timezone == "Europe/London"
    assert user.default_focus_minutes == 45

    # Logout requires CSRF token
    bad_logout = client.post("/logout")
    assert bad_logout.status_code == 400

    csrf_token = extract_csrf_token(client.get("/").get_data(as_text=True))
    good_logout = client.post("/logout", data={"csrf_token": csrf_token}, follow_redirects=True)
    assert good_logout.status_code == 200
    assert b"You have been signed out." in good_logout.data

    # Protected route redirects to login when logged out
    protected = client.get("/settings")
    assert protected.status_code == 302
    assert "/login" in protected.headers["Location"]


def test_login_rejects_invalid_credentials(client, app):
    user = User(email="member@example.com", display_name="Member")
    user.set_password("CorrectPassword123")
    db.session.add(user)
    db.session.commit()

    csrf_token = extract_csrf_token(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={
            "csrf_token": csrf_token,
            "email": "member@example.com",
            "password": "WrongPassword999",
        },
    )
    assert resp.status_code == 401
    assert b"Invalid email or password." in resp.data


def test_login_rejects_unsafe_next_redirect(client, app):
    user = User(email="redirect@example.com", display_name="Redirect Tester")
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    for unsafe_next in ("https://evil.com/steal", "//evil.com/steal", "/\\evil.com"):
        csrf_token = extract_csrf_token(client.get("/login").get_data(as_text=True))
        resp = client.post(
            f"/login?next={unsafe_next}",
            data={
                "csrf_token": csrf_token,
                "email": "redirect@example.com",
                "password": "StrongPassword123!",
            },
            follow_redirects=False,
        )
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/")

        # Log back out for the next iteration
        csrf_logout = extract_csrf_token(client.get("/").get_data(as_text=True))
        client.post("/logout", data={"csrf_token": csrf_logout})


def test_change_password_flow(client, app):
    user = User(email="pwdchange@example.com", display_name="Password Changer")
    user.set_password("InitialPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf_login = extract_csrf_token(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={
            "csrf_token": csrf_login,
            "email": "pwdchange@example.com",
            "password": "InitialPassword123!",
        },
    )

    # Wrong current password is rejected
    csrf_settings = extract_csrf_token(client.get("/settings").get_data(as_text=True))
    bad_resp = client.post(
        "/settings/password",
        data={
            "pwd-csrf_token": csrf_settings,
            "pwd-current_password": "WrongCurrentPassword",
            "pwd-new_password": "NewStrongPassword456!",
            "pwd-confirm_new_password": "NewStrongPassword456!",
        },
    )
    assert bad_resp.status_code == 400
    assert b"Your current password is incorrect." in bad_resp.data

    # Valid password change succeeds
    good_resp = client.post(
        "/settings/password",
        data={
            "pwd-csrf_token": csrf_settings,
            "pwd-current_password": "InitialPassword123!",
            "pwd-new_password": "NewStrongPassword456!",
            "pwd-confirm_new_password": "NewStrongPassword456!",
        },
        follow_redirects=True,
    )
    assert good_resp.status_code == 200
    assert b"Your password has been updated." in good_resp.data

    # Log out and verify old fails while new succeeds
    csrf_out = extract_csrf_token(client.get("/").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": csrf_out})

    csrf_login2 = extract_csrf_token(client.get("/login").get_data(as_text=True))
    old_login = client.post(
        "/login",
        data={
            "csrf_token": csrf_login2,
            "email": "pwdchange@example.com",
            "password": "InitialPassword123!",
        },
    )
    assert old_login.status_code == 401

    csrf_login3 = extract_csrf_token(client.get("/login").get_data(as_text=True))
    new_login = client.post(
        "/login",
        data={
            "csrf_token": csrf_login3,
            "email": "pwdchange@example.com",
            "password": "NewStrongPassword456!",
        },
        follow_redirects=True,
    )
    assert new_login.status_code == 200
    assert b", Password Changer." in new_login.data
