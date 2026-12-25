"""Tests for DELETE /api/ml/runs/{run_id} and feature_engineering re-exports."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import MLModelRun


def _upload_regression_csv(client: TestClient, headers: dict, filename: str = "reg_delete_test.csv") -> str:
    rows = ["x1,x2,y"]
    for i in range(1, 31):
        rows.append(f"{i},{i * 2},{i * 3 + 5}")
    csv_bytes = "\n".join(rows).encode("utf-8")
    resp = client.post(
        "/api/datasets/upload",
        headers=headers,
        files={"file": (filename, csv_bytes, "text/csv")},
    )
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


def test_delete_ml_run_ownership_and_artifact_cleanup(client: TestClient, user_a: dict, user_b: dict):
    ds_id = _upload_regression_csv(client, user_a["headers"])

    train_resp = client.post(
        f"/api/ml/{ds_id}/train",
        headers=user_a["headers"],
        json={
            "task_type": "regression",
            "target_column": "y",
            "feature_columns": ["x1", "x2"],
            "test_size": 0.2,
            "random_state": 42,
        },
    )
    assert train_resp.status_code == 200, train_resp.text
    run_id = train_resp.json()["id"]

    # Confirm run appears in GET /api/ml/{ds_id}/runs
    runs_resp = client.get(f"/api/ml/{ds_id}/runs", headers=user_a["headers"])
    assert runs_resp.status_code == 200, runs_resp.text
    assert any(r["id"] == run_id for r in runs_resp.json())

    # Confirm .joblib artifact exists on disk
    db = SessionLocal()
    try:
        db_run = db.query(MLModelRun).filter(MLModelRun.id == run_id).first()
        assert db_run is not None
        assert db_run.model_path is not None
        artifact_path = Path(db_run.model_path)
        assert artifact_path.exists()
    finally:
        db.close()

    # User B cannot delete User A's run (404) and run + artifact still exist
    unauth_del = client.delete(f"/api/ml/runs/{run_id}", headers=user_b["headers"])
    assert unauth_del.status_code == 404, unauth_del.text
    assert artifact_path.exists()

    # User A deletes the run
    del_resp = client.delete(f"/api/ml/runs/{run_id}", headers=user_a["headers"])
    assert del_resp.status_code == 200, del_resp.text
    assert del_resp.json() == {"deleted": True, "id": run_id}

    # Confirm DB row removed and .joblib removed
    db = SessionLocal()
    try:
        assert db.query(MLModelRun).filter(MLModelRun.id == run_id).first() is None
    finally:
        db.close()
    assert not artifact_path.exists()

    # Confirm run no longer in listing
    runs_after = client.get(f"/api/ml/{ds_id}/runs", headers=user_a["headers"])
    assert runs_after.status_code == 200, runs_after.text
    assert all(r["id"] != run_id for r in runs_after.json())


def test_delete_nonexistent_ml_run_returns_404(client: TestClient, user_a: dict):
    resp = client.delete("/api/ml/runs/nonexistent-run-id-0000", headers=user_a["headers"])
    assert resp.status_code == 404, resp.text
