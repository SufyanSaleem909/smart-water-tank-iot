import json, os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["MQTT_ENABLED"] = "0"

from fastapi.testclient import TestClient
import main

TOPIC = main.TOPIC_BASE


def msg(d): return json.dumps(d).encode()


def test_flow():
    with TestClient(main.app) as c:
        assert c.get("/api/latest").status_code == 404
        assert main.handle_message(f"{TOPIC}/telemetry",
            msg({"roof": 20, "ground": 70, "pump": True, "status": "OK", "uptime_s": 5}))
        assert main.handle_message(f"{TOPIC}/telemetry",
            msg({"roof": 95, "ground": 60, "pump": False, "status": "OK", "uptime_s": 10}))
        latest = c.get("/api/latest").json()
        assert latest["roof"] == 95 and latest["pump"] is False
        data = c.get("/api/readings?limit=10").json()
        assert [r["roof"] for r in data] == [20, 95]   # oldest first
        s = c.get("/api/stats").json()
        assert s["n"] == 2 and s["pump_on_pct"] == 50.0


def test_alert_and_bad_input():
    with TestClient(main.app) as c:
        assert main.handle_message(f"{TOPIC}/alert",
            msg({"alert": "SOURCE_EMPTY", "roof": 19, "ground": 4}))
        assert c.get("/api/alerts").json()[0]["alert"] == "SOURCE_EMPTY"
        assert not main.handle_message(f"{TOPIC}/telemetry", b"not json")
        assert not main.handle_message(f"{TOPIC}/telemetry", msg({"roof": "x"}))


def test_faults_excluded_from_stats():
    with TestClient(main.app) as c:
        before = c.get("/api/stats").json()["n"]
        main.handle_message(f"{TOPIC}/telemetry",
            msg({"roof": -1, "ground": 50, "pump": False, "status": "SENSOR_FAULT"}))
        assert c.get("/api/stats").json()["n"] == before