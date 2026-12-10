"""End-to-end integration tests for the agentic workflow, idempotency, OIDC, and retries."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

from fastapi import FastAPI
from httpx import AsyncClient
from PIL import Image


def _png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(15, 20, 25))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def test_e2e_lost_to_recovered_and_idempotency(
    client: AsyncClient,
    app_instance: FastAPI,
) -> None:
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}
    now = datetime.now(UTC)

    # 1. Owner (user_a) reports a lost Black Fossil Wallet
    lost_resp = await client.post(
        "/api/reports",
        headers=headers_a,
        data={
            "type": "lost",
            "title": "Black Fossil Wallet",
            "description": "Black leather Fossil wallet with scratch near Ameerpet",
            "category": "wallet",
            "lat": "17.385",
            "lng": "78.4867",
            "label": "Ameerpet Metro",
            "event_time": (now - timedelta(hours=3)).isoformat(),
        },
        files=[("images", ("lost.png", _png_bytes(), "image/png"))],
    )
    assert lost_resp.status_code == 202
    lost_id = lost_resp.json()["id"]

    # 2. Finder (user_b) reports a found Black Fossil Wallet with private_details
    found_resp = await client.post(
        "/api/reports",
        headers=headers_b,
        data={
            "type": "found",
            "title": "Black Fossil Wallet",
            "description": "Found black leather Fossil wallet with scratch",
            "category": "wallet",
            "lat": "17.386",
            "lng": "78.4870",
            "label": "Ameerpet Metro Gate 2",
            "event_time": (now - timedelta(hours=1)).isoformat(),
            "private_details": "BLUE_METRO_CARD_77",
        },
        files=[("images", ("found.png", _png_bytes(), "image/png"))],
    )
    assert found_resp.status_code == 202
    found_id = found_resp.json()["id"]

    # 3. Verify match proposed, notifications created, and agent activity logged
    matches_a = (await client.get("/api/matches/mine", headers=headers_a)).json()
    assert len(matches_a) == 1
    match_id = matches_a[0]["id"]
    assert matches_a[0]["status"] == "proposed"

    notifs_a = (await client.get("/api/notifications", headers=headers_a)).json()
    assert len(notifs_a) == 1
    assert notifs_a[0]["type"] == "match_proposed"

    activity_b = (
        await client.get(f"/api/reports/{found_id}/agent-activity", headers=headers_b)
    ).json()
    assert len(activity_b) == 1
    assert [s["agent"] for s in activity_b[0]["steps"]] == [
        "IntakeAgent",
        "MatcherAgent",
        "NotifierAgent",
    ]

    # 4. Idempotency: running internal task twice creates NO duplicate matches or notifications
    for _ in range(2):
        task_resp = await client.post(
            "/internal/tasks/process-report",
            headers={"Authorization": "Bearer valid-oidc-token"},
            json={"report_id": found_id},
        )
        assert task_resp.status_code == 200

    assert len((await client.get("/api/matches/mine", headers=headers_a)).json()) == 1
    assert len((await client.get("/api/notifications", headers=headers_a)).json()) == 1

    # 5. Owner starts verification and answers correctly
    start_resp = await client.post(
        f"/api/matches/{match_id}/verification/start",
        headers=headers_a,
    )
    assert start_resp.status_code == 200
    assert len(start_resp.json()["questions"]) == 3
    assert "BLUE_METRO_CARD_77" not in start_resp.text

    ans_resp = await client.post(
        f"/api/matches/{match_id}/verification/answer",
        headers=headers_a,
        json={"answers": ["BLUE_METRO_CARD_77", "black", "scratch"]},
    )
    assert ans_resp.status_code == 200
    assert ans_resp.json()["passed"] is True
    assert ans_resp.json()["status"] == "verified"

    # Found item image is now unlocked for owner
    img_resp = await client.get(f"/api/reports/{found_id}/images/0", headers=headers_a)
    assert img_resp.status_code == 200

    # 6. Finder proposes handover -> Owner confirms -> Owner marks recovered -> both closed
    propose_resp = await client.post(
        f"/api/matches/{match_id}/handover/propose",
        headers=headers_b,
        json={
            "proposed_place": "Ameerpet Metro Security Desk",
            "proposed_time": (now + timedelta(hours=5)).isoformat(),
        },
    )
    assert propose_resp.status_code == 200

    confirm_resp = await client.post(
        f"/api/matches/{match_id}/handover/confirm",
        headers=headers_a,
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["confirmed"] is True

    rec_resp = await client.post(
        f"/api/matches/{match_id}/recovered",
        headers=headers_a,
    )
    assert rec_resp.status_code == 200
    assert rec_resp.json()["status"] == "recovered"

    lost_after = (await client.get(f"/api/reports/{lost_id}", headers=headers_a)).json()
    found_after = (await client.get(f"/api/reports/{found_id}", headers=headers_b)).json()
    assert lost_after["status"] == "closed"
    assert found_after["status"] == "closed"

    # Mark notification read
    notif_id = notifs_a[0]["id"]
    read_resp = await client.post(f"/api/notifications/{notif_id}/read", headers=headers_a)
    assert read_resp.status_code == 200
    assert read_resp.json()["read"] is True


async def test_internal_task_oidc_security_and_5xx_retry(
    client: AsyncClient,
    app_instance: FastAPI,
) -> None:
    missing = await client.post("/internal/tasks/process-report", json={"report_id": "x"})
    assert missing.status_code == 401

    wrong = await client.post(
        "/internal/tasks/process-report",
        headers={"Authorization": "Bearer wrong-oidc"},
        json={"report_id": "x"},
    )
    assert wrong.status_code == 403

    # Failing step must return 500 so Cloud Tasks retries
    failing = await client.post(
        "/internal/tasks/process-report",
        headers={"Authorization": "Bearer valid-oidc-token"},
        json={"report_id": "nonexistent-report"},
    )
    assert failing.status_code == 500
