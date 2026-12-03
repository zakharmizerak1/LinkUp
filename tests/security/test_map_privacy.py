"""FR-029 і радіусний пошук у межах ADR-008: стороннім — лише центр району, учасникам — точна точка."""
import pytest

from app import main
from app.models import districts

from .conftest import auth, create_activity, register

EXACT = (49.8500, 24.0100)          # приватна точка зустрічі
CENTER = (49.865, 24.020)           # публічний центр району


@pytest.fixture
def district_id(client):
    with client.session_factory() as db:
        new_id = db.execute(districts.insert().values(name="Шевченківський", center_lat=CENTER[0], center_lon=CENTER[1])).inserted_primary_key[0]
        db.commit()
    return new_id


def nearby(client, token, lat, lon, radius):
    params = {"sort": "distance", "lat": lat, "lon": lon, "radius_km": radius, "limit": 20}
    return client.get("/api/activities", headers=auth(token), params=params)


def test_strangers_find_public_plans_only_by_district_centre(client, district_id):
    host = register(client, "host@example.com", "Організатор")
    stranger = register(client, "stranger@example.com", "Сторонній")
    plan = create_activity(client, host, district_id=district_id, latitude=EXACT[0], longitude=EXACT[1])

    own = nearby(client, host, *EXACT, 1).json()["items"]
    assert own[0]["id"] == plan["id"] and own[0]["distance_km"] == 0 and own[0]["distance_approximate"] is False
    assert own[0]["latitude"] == EXACT[0]

    # From the exact meeting point, a stranger sees the plan only through the district centre (~1.9 km away).
    assert nearby(client, stranger, *EXACT, 1).json()["items"] == []
    found = nearby(client, stranger, *CENTER, 1).json()["items"]
    assert [item["id"] for item in found] == [plan["id"]]
    assert found[0]["distance_approximate"] is True and found[0]["latitude"] is None and found[0]["location"] is None
    assert found[0]["distance_km"] == 0


def test_distances_shown_to_strangers_never_depend_on_the_exact_point(client, district_id):
    host = register(client, "host@example.com", "Організатор")
    stranger = register(client, "stranger@example.com", "Сторонній")
    create_activity(client, host, district_id=district_id, latitude=EXACT[0], longitude=EXACT[1])
    first = nearby(client, stranger, 49.84, 24.03, 10).json()["items"][0]["distance_km"]
    plan_id = create_activity(client, host, district_id=district_id, latitude=49.87, longitude=24.05, title="Інша точка")["id"]
    second = next(i for i in nearby(client, stranger, 49.84, 24.03, 10).json()["items"] if i["id"] == plan_id)
    assert second["distance_km"] == first, "moving the private point changes nothing a stranger can measure"


def test_plans_without_district_or_point_stay_off_the_map(client):
    host = register(client, "host@example.com", "Організатор")
    stranger = register(client, "stranger@example.com", "Сторонній")
    create_activity(client, host, latitude=EXACT[0], longitude=EXACT[1])
    assert nearby(client, stranger, *EXACT, 50).json()["items"] == []
    assert len(nearby(client, host, *EXACT, 1).json()["items"]) == 1


def test_district_lookup_publishes_centres_and_map_config_is_safe(client, district_id):
    item = next(d for d in client.get("/api/districts").json() if d["id"] == district_id)
    assert (item["center_lat"], item["center_lon"]) == CENTER
    config = client.get("/api/map/config").json()
    assert config["tiles"] is None or config["tiles"]["url"].startswith("https://")
    if config["tiles"]:
        assert "OpenStreetMap" in config["tiles"]["attribution"]


def test_tile_origin_is_allowed_by_csp_only_when_tiles_are_enabled(client):
    csp = client.get("/").headers["content-security-policy"]
    tiles = client.get("/api/map/config").json()["tiles"]
    if tiles:
        assert main.MAP_TILE_ORIGIN in csp
    assert "script-src 'self'" in csp and "unsafe-eval" not in csp


def test_text_search_matches_public_place_but_never_the_private_address(client, district_id):
    """FR-019 у межах ADR-008: місто й район шукаються, приватна `location` — ні."""
    host = register(client, "host@example.com", "Організатор")
    stranger = register(client, "stranger@example.com", "Сторонній")
    plan = create_activity(client, host, district_id=district_id, location="вул. Таємна, 7", city="Винники")

    def ids(**params):
        return [i["id"] for i in client.get("/api/activities", headers=auth(stranger), params={**params, "limit": 20}).json()["items"]]

    assert ids(q="шевченків") == [plan["id"]], "district name, case-insensitive"
    assert ids(q="винники") == [plan["id"]], "public city"
    assert ids(q="Таємна") == [], "the private address is never searchable"
    assert ids(district_id=district_id) == [plan["id"]]
    assert ids(district_id=district_id, max_budget=0) == []
