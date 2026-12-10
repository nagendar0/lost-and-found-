"""Unit tests for Firebase auth, Google OIDC, GCS storage, and Cloud Tasks queue."""

from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from app.infra.cloud_tasks_queue import CloudTasksQueue
from app.infra.storage import GCSImageStorage
from app.security.auth import (
    AuthenticatedUser,
    DemoAwareTokenVerifier,
    FakeTokenVerifier,
    FirebaseTokenVerifier,
)
from app.security.oidc import GoogleOIDCVerifier


async def test_firebase_token_verifier_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    import firebase_admin
    from firebase_admin import auth as fb_auth

    monkeypatch.setattr(firebase_admin, "_apps", [MagicMock()])
    mock_verify = MagicMock(return_value={"uid": "u_123", "email": "u@example.com"})
    monkeypatch.setattr(fb_auth, "verify_id_token", mock_verify)

    verifier = FirebaseTokenVerifier(project_id="demo-proj", check_revoked=False)
    user = await verifier.verify_id_token("valid.jwt")
    assert user.uid == "u_123"
    assert user.email == "u@example.com"

    with pytest.raises(HTTPException) as missing:
        await verifier.verify_id_token("")
    assert missing.value.status_code == 401

    monkeypatch.setattr(fb_auth, "verify_id_token", MagicMock(return_value={"uid": ""}))
    with pytest.raises(HTTPException) as no_uid:
        await verifier.verify_id_token("bad.jwt")
    assert no_uid.value.status_code == 401

    monkeypatch.setattr(fb_auth, "verify_id_token", MagicMock(side_effect=ValueError("revoked")))
    with pytest.raises(HTTPException) as invalid:
        await verifier.verify_id_token("expired.jwt")
    assert invalid.value.status_code == 401

    demo_aware = DemoAwareTokenVerifier(
        verifier,
        FakeTokenVerifier({"demo-owner-token": AuthenticatedUser(uid="demo-owner")}),
    )
    assert (await demo_aware.verify_id_token("demo-owner-token")).uid == "demo-owner"


async def test_google_oidc_verifier_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    from google.oauth2 import id_token

    verifier = GoogleOIDCVerifier(
        audience="https://svc.run.app/",
        expected_email="invoker@proj.iam.gserviceaccount.com",
    )

    with pytest.raises(HTTPException) as missing:
        await verifier.verify_oidc_token("")
    assert missing.value.status_code == 401

    monkeypatch.setattr(
        id_token,
        "verify_oauth2_token",
        MagicMock(
            return_value={
                "email": "invoker@proj.iam.gserviceaccount.com",
                "email_verified": True,
            }
        ),
    )
    await verifier.verify_oidc_token("good-oidc")

    monkeypatch.setattr(
        id_token,
        "verify_oauth2_token",
        MagicMock(
            return_value={"email": "wrong@proj.iam.gserviceaccount.com", "email_verified": True}
        ),
    )
    with pytest.raises(HTTPException) as wrong_sa:
        await verifier.verify_oidc_token("wrong-sa-oidc")
    assert wrong_sa.value.status_code == 403

    monkeypatch.setattr(id_token, "verify_oauth2_token", MagicMock(side_effect=ValueError("bad")))
    with pytest.raises(HTTPException) as bad_tok:
        await verifier.verify_oidc_token("bad-oidc")
    assert bad_tok.value.status_code == 401


async def test_gcs_image_storage_and_cloud_tasks_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    from google.cloud import storage, tasks_v2

    mock_blob = MagicMock()
    mock_blob.exists.return_value = True
    mock_blob.download_as_bytes.return_value = b"jpeg-bytes"
    mock_bucket = MagicMock()
    mock_bucket.blob.return_value = mock_blob
    mock_storage_client = MagicMock()
    mock_storage_client.bucket.return_value = mock_bucket
    monkeypatch.setattr(storage, "Client", MagicMock(return_value=mock_storage_client))

    gcs = GCSImageStorage("my-private-bucket")
    await gcs.upload_image("reports/r1/0.jpg", b"jpeg-bytes")
    mock_blob.upload_from_string.assert_called_once()
    assert await gcs.download_image("reports/r1/0.jpg") == b"jpeg-bytes"

    mock_blob.exists.return_value = False
    assert await gcs.download_image("reports/r1/missing.jpg") is None

    mock_tasks_client = MagicMock()
    mock_tasks_client.queue_path.return_value = "projects/p/locations/r/queues/q"
    monkeypatch.setattr(tasks_v2, "CloudTasksClient", MagicMock(return_value=mock_tasks_client))

    queue = CloudTasksQueue(
        project_id="p",
        location="r",
        queue_name="q",
        service_url="https://svc.run.app/",
        invoker_sa_email="inv@p.iam.gserviceaccount.com",
    )
    await queue.enqueue_process_report("rep_42")
    mock_tasks_client.create_task.assert_called_once()
