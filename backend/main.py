"""Smart Water Tank backend: MQTT subscriber + SQLite storage + REST API."""
import json
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ValidationError

TOPIC_BASE = os.getenv("TOPIC_BASE", "sufyan-tank-8431")
MQTT_HOST = os.getenv("MQTT_HOST", "broker.hivemq.com")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))


class Telemetry(BaseModel):
    roof: int
    ground: int
    pump: bool
    status: str
    uptime_s: int = 0


class Alert(BaseModel):
    alert: str
    roof: int
    ground: int


# ---------- database ----------
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(os.getenv("DB_PATH", "tank.db"))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with db() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS readings(
              id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
              roof INTEGER, ground INTEGER, pump INTEGER, status TEXT, uptime_s INTEGER);
            CREATE TABLE IF NOT EXISTS alerts(
              id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
              alert TEXT, roof INTEGER, ground INTEGER);
            """
        )


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- MQTT ----------
def handle_message(topic: str, payload: bytes) -> bool:
    """Parse and store one MQTT message. Returns True if stored."""
    try:
        data = json.loads(payload)
        if topic.endswith("/telemetry"):
            t = Telemetry(**data)
            with db() as c:
                c.execute(
                    "INSERT INTO readings(ts,roof,ground,pump,status,uptime_s) VALUES(?,?,?,?,?,?)",
                    (now(), t.roof, t.ground, int(t.pump), t.status, t.uptime_s),
                )
            return True
        if topic.endswith("/alert"):
            a = Alert(**data)
            with db() as c:
                c.execute(
                    "INSERT INTO alerts(ts,alert,roof,ground) VALUES(?,?,?,?)",
                    (now(), a.alert, a.roof, a.ground),
                )
            return True
    except (json.JSONDecodeError, ValidationError, TypeError) as e:
        print(f"Ignored bad message on {topic}: {e}")
    return False


def start_mqtt() -> mqtt.Client:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_connect(c, userdata, flags, reason_code, properties):
        print("MQTT connected:", reason_code)
        c.subscribe(f"{TOPIC_BASE}/#")  # re-subscribes after every reconnect

    client.on_connect = on_connect
    client.on_message = lambda c, u, m: handle_message(m.topic, m.payload)
    client.connect_async(MQTT_HOST, MQTT_PORT)
    client.loop_start()
    return client


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    client = start_mqtt() if os.getenv("MQTT_ENABLED", "1") == "1" else None
    yield
    if client:
        client.loop_stop()
        client.disconnect()


app = FastAPI(title="Smart Water Tank API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------- REST API ----------
def rows(sql: str, args=()) -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


@app.get("/health")
def health():
    return {"ok": True, "topic": TOPIC_BASE}


@app.get("/api/latest")
def latest():
    r = rows("SELECT * FROM readings ORDER BY id DESC LIMIT 1")
    if not r:
        raise HTTPException(404, "No readings yet")
    r[0]["pump"] = bool(r[0]["pump"])
    return r[0]


@app.get("/api/readings")
def readings(limit: int = Query(100, ge=1, le=1000)):
    """Last N readings, oldest first (ready for charting)."""
    r = rows("SELECT * FROM readings ORDER BY id DESC LIMIT ?", (limit,))
    for x in r:
        x["pump"] = bool(x["pump"])
    return r[::-1]


@app.get("/api/alerts")
def alerts(limit: int = Query(20, ge=1, le=200)):
    return rows("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,))


@app.get("/api/stats")
def stats():
    r = rows(
        """SELECT COUNT(*) AS n, ROUND(AVG(roof),1) AS avg_roof, ROUND(AVG(ground),1) AS avg_ground,
                  MIN(roof) AS min_roof, MIN(ground) AS min_ground,
                  ROUND(100.0*SUM(pump)/COUNT(*),1) AS pump_on_pct
           FROM readings WHERE roof >= 0 AND ground >= 0"""
    )[0]
    r["alerts"] = rows("SELECT COUNT(*) AS n FROM alerts")[0]["n"]
    return r


# ---------- dashboard (served at /) ----------
from pathlib import Path
from fastapi.staticfiles import StaticFiles

_STATIC = Path(__file__).parent / "static"
if _STATIC.exists():
    app.mount("/", StaticFiles(directory=_STATIC, html=True), name="ui")