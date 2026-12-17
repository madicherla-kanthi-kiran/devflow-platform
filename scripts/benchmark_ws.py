"""Benchmark DevFlow REST + WebSocket fan-out latency using isolated SQLite test DB."""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db
from app.main import create_app


def main() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "bench_devflow.db"
        engine = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL;")
            cur.close()

        Base.metadata.create_all(bind=engine)
        TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        app = create_app()

        def _override_db():
            db = TestingSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_db

        latencies: list[float] = []
        with TestClient(app) as client:
            reg = client.post(
                "/api/auth/register",
                json={"email": "bench@devflow.io", "full_name": "Bench User", "password": "StrongPass!2026"},
            ).json()
            headers = {"Authorization": f"Bearer {reg['access_token']}"}
            org_id = client.get("/api/orgs", headers=headers).json()[0]["id"]

            with client.websocket_connect(f"/ws/orgs/{org_id}?token={reg['access_token']}") as ws:
                _ = ws.receive_json()  # presence
                for i in range(10):
                    t0 = time.perf_counter()
                    r = client.post(
                        f"/api/orgs/{org_id}/tasks",
                        headers=headers,
                        json={"title": f"Benchmark Task #{i}", "status": "todo", "priority": "high"},
                    )
                    assert r.status_code == 201
                    ev = ws.receive_json()
                    assert ev["type"] == "task_created"
                    latencies.append((time.perf_counter() - t0) * 1000.0)

        engine.dispose()
        print(
            json.dumps(
                {
                    "broadcast_iterations": len(latencies),
                    "avg_rest_plus_ws_ms": round(sum(latencies) / len(latencies), 2),
                    "p95_ms": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 2),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
