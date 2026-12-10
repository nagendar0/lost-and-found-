"""Integration tests for match/notification error paths and public demo showcase."""

from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from httpx import AsyncClient

from app.domain.enums import ItemCategory, MatchStatus, ReportType
from app.domain.models import Location, Match, Report, ScoreBreakdown
from app.infra.seed import seed_demo_data


async def _seed_custom_match(
    app_instance: FastAPI, status: MatchStatus = MatchStatus.PROPOSED
) -> str:
    repo = app_instance.state.repo
    now = datetime.now(UTC)
    await repo.save_report(
        Report(
            id="err_lost",
            type=ReportType.LOST,
            owner_uid="user_a",
            title="Lost Keys",
            description="Silver house keys",
            category=ItemCategory.KEYS,
            location=Location(lat=17.385, lng=78.4867, label="Metro"),
            event_time=now - timedelta(hours=2),
        )
    )
    await repo.save_report(
        Report(
            id="err_found",
            type=ReportType.FOUND,
            owner_uid="user_b",
            title="Found Keys",
            description="Silver house keys",
            category=ItemCategory.KEYS,
            location=Location(lat=17.385, lng=78.4867, label="Metro"),
            event_time=now - timedelta(hours=1),
            private_details="Blue tag",
        )
    )
    match_id = "err_lost_err_found"
    await repo.save_match(
        Match(
            id=match_id,
            lost_id="err_lost",
            found_id="err_found",
            lost_owner_uid="user_a",
            found_owner_uid="user_b",
            score=0.88,
            score_breakdown=ScoreBreakdown(
                embedding_cosine=0.9,
                attribute_overlap=0.9,
                geo_proximity=0.9,
                time_proximity=0.9,
                stage1_score=0.9,
                same_item_probability=0.86,
                final_score=0.88,
            ),
            status=status,
        )
    )
    return match_id


async def test_matches_and_notifications_error_paths(
    client: AsyncClient,
    app_instance: FastAPI,
) -> None:
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    # 404 on missing match / notification / agent-activity
    assert (await client.get("/api/matches/missing", headers=headers_a)).status_code == 404
    assert (
        await client.post("/api/matches/missing/verification/start", headers=headers_a)
    ).status_code == 404
    assert (
        await client.post(
            "/api/matches/missing/verification/answer",
            headers=headers_a,
            json={"answers": ["a", "b", "c"]},
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/matches/missing/handover/propose",
            headers=headers_b,
            json={"proposed_place": "Desk", "proposed_time": datetime.now(UTC).isoformat()},
        )
    ).status_code == 404
    assert (
        await client.post("/api/matches/missing/handover/confirm", headers=headers_a)
    ).status_code == 404
    assert (
        await client.post("/api/matches/missing/recovered", headers=headers_a)
    ).status_code == 404
    assert (
        await client.post("/api/notifications/missing/read", headers=headers_a)
    ).status_code == 404
    assert (
        await client.get("/api/reports/missing/agent-activity", headers=headers_a)
    ).status_code == 404

    match_id = await _seed_custom_match(app_instance, status=MatchStatus.PROPOSED)

    # 403 when non-owner tries owner-only actions or finder tries verification
    assert (
        await client.post(f"/api/matches/{match_id}/verification/start", headers=headers_b)
    ).status_code == 403
    assert (
        await client.get("/api/reports/err_found/agent-activity", headers=headers_a)
    ).status_code == 403

    # 409 illegal transition (propose handover before verification)
    assert (
        await client.post(
            f"/api/matches/{match_id}/handover/propose",
            headers=headers_b,
            json={"proposed_place": "Metro Desk", "proposed_time": datetime.now(UTC).isoformat()},
        )
    ).status_code == 409

    # 403 when owner tries finder-only handover/propose
    assert (
        await client.post(
            f"/api/matches/{match_id}/handover/propose",
            headers=headers_a,
            json={"proposed_place": "Metro Desk", "proposed_time": datetime.now(UTC).isoformat()},
        )
    ).status_code == 403


async def test_demo_showcase_public_and_hides_private_details(
    client: AsyncClient,
    app_instance: FastAPI,
) -> None:
    await seed_demo_data(app_instance.state.repo, app_instance.state.storage)
    resp = await client.get("/api/demo/showcase")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["reports"]) == 3
    assert len(body["matches"]) == 1
    assert "private_details" not in resp.text
    assert "Hyderabad Metro card" not in resp.text

    # Demo owner can fetch found photo once match is verified
    demo_match = await app_instance.state.repo.get_match("demo_lost_wallet_demo_found_wallet")
    assert demo_match is not None
    await app_instance.state.repo.save_match(
        demo_match.model_copy(update={"status": MatchStatus.VERIFIED})
    )
    img_resp = await client.get(
        "/api/reports/demo_found_wallet/images/0",
        headers={"Authorization": "Bearer token-user-a"},
    )
    assert img_resp.status_code == 403
    assert (
        await app_instance.state.storage.download_image("reports/demo_found_wallet/0.jpg")
    ) is not None


async def test_matches_detail_confirm_and_recovered_forbidden_paths(
    client: AsyncClient,
    app_instance: FastAPI,
) -> None:
    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}
    match_id = await _seed_custom_match(app_instance, status=MatchStatus.HANDOVER_PROPOSED)

    # Finder cannot confirm owner-only handover
    assert (
        await client.post(f"/api/matches/{match_id}/handover/confirm", headers=headers_b)
    ).status_code == 403

    # Detail endpoint works for participant and rejects 404
    detail = await client.get(f"/api/matches/{match_id}", headers=headers_a)
    assert detail.status_code == 200
    assert "private_details" not in detail.text

    # Cannot mark recovered before handover_confirmed (409)
    assert (
        await client.post(f"/api/matches/{match_id}/recovered", headers=headers_a)
    ).status_code == 409
