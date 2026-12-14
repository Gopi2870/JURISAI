"""Tests for PR #21: modular frontend CSS, JS, and Jinja template serving."""


def test_modular_frontend_assets_served(client):
    home = client.get("/")
    assert home.status_code == 200
    assert b"/static/css/app.css" in home.data
    assert b"/static/js/api.js" in home.data
    assert b"/static/js/ui.js" in home.data

    css = client.get("/static/css/app.css")
    assert css.status_code == 200
    assert b"--accent" in css.data

    api_js = client.get("/static/js/api.js")
    assert api_js.status_code == 200
    assert b"async function apiFetch" in api_js.data

    ui_js = client.get("/static/js/ui.js")
    assert ui_js.status_code == 200
    assert b"function showToast" in ui_js.data
