"""Helpers that make TestClient behave like the LinkUp browser frontend (cookie session + CSRF)."""
from app import security


ORIGIN = "http://testserver"


def browser_like(test_client):
    """Make the TestClient behave like the LinkUp frontend: same Origin plus the double-submit header.

    Tests that need a hostile request pass their own Origin / X-CSRF-Token headers explicitly.
    """
    def add_csrf(request):
        if request.method in security.UNSAFE_METHODS:
            request.headers.setdefault("Origin", ORIGIN)
            token = test_client.cookies.get(security.CSRF_COOKIE)
            if token and "x-csrf-token" not in request.headers:
                request.headers["X-CSRF-Token"] = token
    test_client.event_hooks = {"request": [add_csrf], "response": []}
    assert test_client.get("/api/auth/session").status_code == 200  # seeds the CSRF cookie


def session_token(client, response):
    """Take the opaque session token from Set-Cookie and drop it from the jar.

    Tests then act as several users through explicit Bearer headers; anonymous requests stay anonymous.
    """
    token = response.cookies.get(security.SESSION_COOKIE)
    assert token, "auth response must set the session cookie"
    client.cookies.delete(security.SESSION_COOKIE)
    client.get("/api/auth/session")  # back to an anonymous CSRF token
    return token
