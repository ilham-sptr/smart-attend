"""Manual Phase 2 integration check using the real local webcam.

Runs the FastAPI backend in a child process, starts a real monitoring session,
connects to /ws/monitoring, waits for periodic SQLite snapshots, stops the
session, and prints a JSON evidence summary. It never stores frames or video.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import websockets

VISION_ROOT = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def parse_source(raw: str) -> int | str:
    return int(raw) if raw.lstrip("-").isdigit() else raw


async def collect_ws(ws_url: str, duration: float) -> list[dict]:
    events: list[dict] = []
    deadline = time.monotonic() + duration
    async with websockets.connect(ws_url, open_timeout=10) as websocket:
        while time.monotonic() < deadline:
            remaining = max(0.0, deadline - time.monotonic())
            if remaining == 0.0:
                break
            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
            except (asyncio.TimeoutError, TimeoutError):
                break
            events.append(json.loads(raw))
            if len(events) >= 200:
                break
    return events


def wait_for_health(client: httpx.Client, timeout: float = 30.0) -> dict:
    deadline = time.monotonic() + timeout
    last_error = "no response"
    while time.monotonic() < deadline:
        try:
            response = client.get("/api/health", timeout=2.0)
            if response.status_code == 200:
                return response.json()
            last_error = f"HTTP {response.status_code}: {response.text}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.25)
    raise RuntimeError(f"Backend did not become healthy: {last_error}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="0", help="Webcam index or video path")
    parser.add_argument("--duration", type=float, default=11.0)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--db", default=None, help="SQLite path (default: temp)")
    parser.add_argument("--output", default=None, help="Write JSON evidence to this file")
    args = parser.parse_args()

    port = args.port or free_port()
    base_url = f"http://127.0.0.1:{port}"
    ws_url = f"ws://127.0.0.1:{port}/ws/monitoring"
    source = parse_source(args.source)
    started_wall = datetime.now(timezone.utc).isoformat()

    with tempfile.TemporaryDirectory(prefix="smart-attend-webcam-") as temp_dir_name:
        temp_dir = Path(temp_dir_name)
        db_path = Path(args.db).resolve() if args.db else temp_dir / "webcam-evidence.db"
        env = os.environ.copy()
        env["SMART_ATTEND_DATABASE_PATH"] = str(db_path)
        env["SMART_ATTEND_SNAPSHOT_INTERVAL_SECONDS"] = "5"
        env["PYTHONUNBUFFERED"] = "1"
        log_path = temp_dir / "uvicorn.log"
        log_file = log_path.open("w", encoding="utf-8")
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "app.api.app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "info",
        ]
        process = subprocess.Popen(
            command,
            cwd=VISION_ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )
        client = httpx.Client(base_url=base_url, timeout=15.0)
        result: dict = {"started_wall_utc": started_wall, "source": source}
        session_id = None
        try:
            result["health_before"] = wait_for_health(client)
            started = client.post("/api/sessions/start", json={"camera_source": source})
            result["start_status_code"] = started.status_code
            if started.status_code != 201:
                result["start_response"] = started.text
                raise RuntimeError(f"Could not start session: {started.status_code} {started.text}")
            session = started.json()
            session_id = session["id"]
            result["started_session"] = session

            events = asyncio.run(collect_ws(ws_url, args.duration))
            if not events:
                raise RuntimeError("No WebSocket detection_update received within duration")
            result["ws_event_count"] = len(events)
            result["ws_first_payload"] = events[0]
            result["ws_last_payload"] = events[-1]
            result["ws_payload_types"] = sorted({event.get("type") for event in events})
            result["ws_people_count_range"] = [
                min(event.get("people_count", 0) for event in events),
                max(event.get("people_count", 0) for event in events),
            ]
            result["ws_observed_activities"] = sorted(
                {
                    detection["activity"]
                    for event in events
                    for detection in event.get("detections", [])
                }
            )

            stopped = client.post("/api/sessions/stop")
            result["stop_status_code"] = stopped.status_code
            result["stop_body"] = stopped.json() if stopped.headers.get("content-type", "").startswith("application/json") else stopped.text
            result["current_after_stop"] = client.get("/api/sessions/current").json()
            history = client.get("/api/sessions").json()
            result["session_history_count"] = len(history.get("sessions", []))
            analytics = client.get(f"/api/sessions/{session_id}/analytics")
            result["analytics_status_code"] = analytics.status_code
            if analytics.status_code == 200:
                analytics_body = analytics.json()
                result["analytics_summary"] = analytics_body["summary"]
                result["analytics_series_point_count"] = len(analytics_body["time_series"])
                result["analytics_first_point"] = (
                    analytics_body["time_series"][0] if analytics_body["time_series"] else None
                )
                result["analytics_last_point"] = (
                    analytics_body["time_series"][-1] if analytics_body["time_series"] else None
                )
            else:
                result["analytics_body"] = analytics.text
        finally:
            if session_id is not None:
                try:
                    active = client.get("/api/sessions/current").json().get("active")
                    if active:
                        client.post("/api/sessions/stop")
                except Exception:
                    pass
            client.close()
            if process.poll() is None:
                try:
                    if os.name == "nt":
                        process.send_signal(signal.CTRL_BREAK_EVENT)
                    else:
                        process.terminate()
                    process.wait(timeout=15)
                except (subprocess.TimeoutExpired, OSError):
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
            log_file.close()
            result["uvicorn_returncode"] = process.returncode
            log_text = log_path.read_text(encoding="utf-8", errors="replace")
            result["uvicorn_log_tail"] = log_text[-1000:]
            result["server_shutdown_graceful"] = "Application shutdown complete" in log_text
            result["database_path_temp"] = args.db is None
            result["raw_frames_stored"] = False
        print(json.dumps(result, indent=2, ensure_ascii=False))
        if args.output:
            output_path = Path(args.output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(
                json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
