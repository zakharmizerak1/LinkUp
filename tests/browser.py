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


def mail_token(email, kind="verify"):
    """Token from the newest mail of this kind to this address (memory mail backend)."""
    from app import mailer
    for mail in reversed(mailer.OUTBOX):
        if mail.to == email and mail.kind == kind:
            return mail.text.split("#token=", 1)[1].split()[0]
    raise AssertionError(f"no {kind} mail for {email}")


def register_verified(client, payload):
    """Registration as the browser does it: neutral 202, confirm the emailed link, then log in."""
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 202, response.text
    assert "user" not in response.json() and security.SESSION_COOKIE not in response.cookies
    confirmed = client.post("/api/auth/verify-email", json={"token": mail_token(payload["email"].strip().lower())})
    assert confirmed.status_code == 200, confirmed.text
    login = client.post("/api/auth/login", json={"email": payload["email"], "password": payload["password"]})
    assert login.status_code == 200, login.text
    return login
