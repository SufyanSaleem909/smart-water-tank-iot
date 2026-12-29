# Smart Water Tank Monitoring (IoT)

An ESP32-based system that monitors a roof tank and an underground tank, controls the pump automatically, raises alerts, and shows everything on a live web dashboard. Built for an Internet of Things course and simulated in [Wokwi](https://wokwi.com).

**Simulation:** [Wokwi project]https://wokwi.com/projects/483395886164583425

![Dashboard](docs/screenshots/dashboard.png)

## The problem

In many homes, water is stored in an underground tank and pumped to a roof tank by hand. If the pump is not switched off in time the tank overflows, and if it keeps running when the source is empty the motor can be damaged. Nobody can see the water levels without checking the tanks.

## Features

- Measures both tank levels with two ultrasonic sensors (HC-SR04)
- Starts the pump when the roof tank is below 30% and stops it at 90%
- **Hysteresis:** between the thresholds the pump keeps its previous state, so it does not flicker
- **Dry-run protection:** the pump stops when the underground tank is at 10% or below and restarts only above 20%
- **Sensor-fault handling:** invalid readings stop the pump and raise an alert
- Buzzer and LCD on the device, MQTT alerts sent only when the status changes
- Pump control runs on the ESP32, so it stays safe even if Wi-Fi or the backend is down
- FastAPI backend stores readings and alerts in SQLite
- Live dashboard with tank levels, pump status, history chart, alert log and a device online/offline indicator
- Automated backend tests with pytest

## Architecture

```
HC-SR04 x2 --> ESP32 --(Wi-Fi, MQTT)--> MQTT broker --> FastAPI + SQLite --> Web dashboard
                 |
                 +--> Relay (pump), buzzer, LCD
```

**MQTT topics** (replace `<TOPIC_BASE>` with your own unique name):

| Topic | When | Example payload |
|---|---|---|
| `<TOPIC_BASE>/telemetry` | every 5 s, and when the pump changes state | `{"roof":20,"ground":70,"pump":true,"status":"OK","uptime_s":42}` |
| `<TOPIC_BASE>/alert` | when the status changes | `{"alert":"SOURCE_EMPTY","roof":19,"ground":4}` |

## Tech stack

ESP32, Arduino C++, Wokwi, MQTT (HiveMQ public broker), Python, FastAPI, SQLite, paho-mqtt, pytest, HTML/CSS/JavaScript.

## Run it

### 1. Device (simulation)

1. Create an ESP32 project at [wokwi.com](https://wokwi.com).
2. Copy `sketch.ino`, `diagram.json` and `libraries.txt` into it.
3. Change `TOPIC_BASE` in `sketch.ino` to something unique (the broker is public).
4. Press play.

### 2. Backend and dashboard

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
export TOPIC_BASE=your-unique-topic   # Windows (cmd): set TOPIC_BASE=your-unique-topic
uvicorn main:app --reload
```

Open <http://localhost:8000> for the dashboard and <http://localhost:8000/docs> for the API.

### 3. Tests

```bash
cd backend
python -m pytest -q
```

## API

| Endpoint | Returns |
|---|---|
| `GET /api/latest` | most recent reading |
| `GET /api/readings?limit=N` | last N readings, oldest first |
| `GET /api/alerts?limit=N` | recent alerts |
| `GET /api/stats` | averages, minimums, pump-on percentage, alert count |

## Test cases

| Roof sensor | Underground sensor | Expected |
|---|---|---|
| 80 cm (20%) | 30 cm (70%) | Pump ON |
| 40 cm (60%), after the pump is on | 30 cm | Pump stays ON |
| 5 cm (95%) | 30 cm | Pump OFF |
| 80 cm | 95 cm (5%) | Pump OFF, buzzer, SOURCE_EMPTY alert |
| 80 cm | 400 cm (out of range) | Pump OFF, buzzer, SENSOR_FAULT alert |

## Limitations and future work

- This is a simulation. On real hardware the HC-SR04 echo pin needs a voltage divider (5 V output, 3.3 V ESP32 input), and waterproof sensors would be needed.
- The public MQTT broker has no security. A real deployment needs a private broker with TLS and authentication.
- Possible next steps: phone notifications, time-until-empty estimates, leak detection, a manual pump override, several tanks, and cloud deployment.