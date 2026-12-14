"""Tests for PR #68: UserPreference model, migration, and /api/auth/preferences API."""


def test_user_preferences_get_and_patch(client, auth_headers):
    r1 = client.get("/api/auth/preferences", headers=auth_headers)
    assert r1.status_code == 200
    prefs = r1.get_json()["preferences"]
    assert prefs["preferred_language"] == "English"
    assert prefs["email_notifications"] is True
    assert prefs["digest_frequency"] == "immediate"

    # Invalid language rejected
    bad_lang = client.patch(
        "/api/auth/preferences",
        headers=auth_headers,
        json={"preferred_language": "Esperanto"},
    )
    assert bad_lang.status_code == 400
    assert bad_lang.get_json()["code"] == "INVALID_LANGUAGE"

    # Invalid boolean rejected
    bad_bool = client.patch(
        "/api/auth/preferences",
        headers=auth_headers,
        json={"deadline_reminders": "yes"},
    )
    assert bad_bool.status_code == 400
    assert bad_bool.get_json()["code"] == "INVALID_BOOLEAN"

    # Valid update persists
    upd = client.patch(
        "/api/auth/preferences",
        headers=auth_headers,
        json={
            "preferred_language": "hindi",
            "default_country": "India",
            "default_state": "Maharashtra",
            "email_notifications": False,
            "digest_frequency": "weekly",
        },
    )
    assert upd.status_code == 200
    saved = upd.get_json()["preferences"]
    assert saved["preferred_language"] == "Hindi"
    assert saved["default_country"] == "India"
    assert saved["email_notifications"] is False
    assert saved["digest_frequency"] == "weekly"
