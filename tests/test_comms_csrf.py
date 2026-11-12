"""The communications request form is a plain HTML POST: it must carry its own CSRF token."""
import re


def test_new_request_form_posts_with_a_valid_csrf_token(app, auth_client):
    app.config["FORCE_CSRF"] = True
    try:
        page = auth_client.get("/comms/new")
        assert page.status_code == 200
        html = page.get_data(as_text=True)
        form = html[html.index('id="requestForm"'):]
        match = re.search(r'name="csrf_token"\s+value="([0-9a-f]+)"', form)
        assert match, "form has no hidden csrf_token field"

        # Without the token the server refuses; with it, the request gets past CSRF
        # (and fails on the empty form's own validation, a 400).
        assert auth_client.post("/comms/new", data={}).status_code == 403
        res = auth_client.post("/comms/new", data={"csrf_token": match.group(1)})
        assert res.status_code == 400
    finally:
        app.config["FORCE_CSRF"] = False
