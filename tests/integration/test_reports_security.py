"""Security, IDOR, validation, and privacy tests for the reports pipeline."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

from fastapi import FastAPI
from httpx import AsyncClient
from PIL import Image

from app.domain.enums import MatchStatus
from app.domain.models import Match, ScoreBreakdown


def _png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(10, 80, 160))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _valid_form_data(
    *,
    report_type: str = "found",
    event_time: datetime | None = None,
    lat: float = 17.385,
    lng: float = 78.4867,
    private_details: str | None = "SECRET_WALLPAPER_42",
) -> dict[str, str]:
    ts = (event_time or datetime.now(UTC) - timedelta(hours=1)).isoformat()
    data = {
        "type": report_type,
        "title": "Black Leather Wallet",
        "description": "Found near metro gate 2 ticket counter",
        "category": "wallet",
        "lat": str(lat),
        "lng": str(lng),
        "label": "Ameerpet Metro",
        "event_time": ts,
    }
    if private_details is not None:
        data["private_details"] = private_details
    return data


async def test_unauthenticated_and_invalid_token_rejected(client: AsyncClient) -> None:
    assert (await client.get("/api/reports/mine")).status_code == 401
    assert (
        await client.get(
            "/api/reports/mine",
            headers={"Authorization": "Bearer wrong-token"},
        )
    ).status_code == 401


async def test_create_report_privacy_leak_and_idor_image_access(
    client: AsyncClient,
    app_instance: FastAPI,
) -> None:
    resp = await client.post(
        "/api/reports",
        headers={"Authorization": "Bearer token-user-a"},
        data=_valid_form_data(),
        files=[("images", ("wallet.png", _png_bytes(), "image/png"))],
    )
    assert resp.status_code == 202
    report_id = resp.json()["id"]

    # Owner sees private_details and image
    owner_view = await client.get(
        f"/api/reports/{report_id}",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert owner_view.status_code == 200
    assert owner_view.json()["private_details"] == "SECRET_WALLPAPER_42"

    owner_img = await client.get(
        f"/api/reports/{report_id}/images/0",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert owner_img.status_code == 200
    assert owner_img.headers["content-type"] == "image/jpeg"

    # Other user (IDOR check) never sees private_details or image before verification
    other_view = await client.get(
        f"/api/reports/{report_id}",
        headers={"Authorization": "Bearer token-user-b"},
    )
    assert other_view.status_code == 200
    assert "SECRET_WALLPAPER_42" not in other_view.text
    assert "private_details" not in other_view.json()

    other_img_locked = await client.get(
        f"/api/reports/{report_id}/images/0",
        headers={"Authorization": "Bearer token-user-b"},
    )
    assert other_img_locked.status_code == 403

    # Once a match for user_b reaches VERIFIED, image access unlocks
    verified_match = Match(
        id=f"lost_b_{report_id}",
        lost_id="lost_b",
        found_id=report_id,
        lost_owner_uid="user_b",
        found_owner_uid="user_a",
        score=0.9,
        score_breakdown=ScoreBreakdown(
            embedding_cosine=0.9,
            attribute_overlap=0.9,
            geo_proximity=0.9,
            time_proximity=0.9,
            stage1_score=0.9,
            same_item_probability=0.9,
            final_score=0.9,
        ),
        status=MatchStatus.VERIFIED,
    )
    await app_instance.state.repo.save_match(verified_match)

    other_img_unlocked = await client.get(
        f"/api/reports/{report_id}/images/0",
        headers={"Authorization": "Bearer token-user-b"},
    )
    assert other_img_unlocked.status_code == 200


async def test_validation_rejects_future_time_bad_coords_and_too_many_images(
    client: AsyncClient,
) -> None:
    headers = {"Authorization": "Bearer token-user-a"}

    future_resp = await client.post(
        "/api/reports",
        headers=headers,
        data=_valid_form_data(event_time=datetime.now(UTC) + timedelta(hours=2)),
    )
    assert future_resp.status_code == 422

    bad_coord_resp = await client.post(
        "/api/reports",
        headers=headers,
        data=_valid_form_data(lat=95.0),
    )
    assert bad_coord_resp.status_code == 422

    too_many_files = [("images", (f"p{i}.png", _png_bytes(), "image/png")) for i in range(4)]
    too_many_resp = await client.post(
        "/api/reports",
        headers=headers,
        data=_valid_form_data(),
        files=too_many_files,
    )
    assert too_many_resp.status_code == 400


async def test_rate_limit_enforced_per_user(client: AsyncClient) -> None:
    headers = {"Authorization": "Bearer token-user-a"}
    for _ in range(10):
        resp = await client.post("/api/reports", headers=headers, data=_valid_form_data())
        assert resp.status_code == 202

    blocked = await client.post("/api/reports", headers=headers, data=_valid_form_data())
    assert blocked.status_code == 429
