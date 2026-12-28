"""CareConnect prototype API backed by SQLite.
Made by Hansitha.
Run with: python server.py
Demo login: staff / care123 (change with CARECONNECT_USERNAME and
CARECONNECT_PASSWORD before exposing the app beyond localhost).
"""

import hmac
import json
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("CARECONNECT_DATABASE", ROOT / "careconnect.sqlite3"))
USERNAME = os.environ.get("CARECONNECT_USERNAME", "staff")
PASSWORD = os.environ.get("CARECONNECT_PASSWORD", "care123")
SESSIONS = {}
MAX_BODY = 64 * 1024


def connect():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                age INTEGER NOT NULL CHECK (age BETWEEN 0 AND 120),
                gender TEXT NOT NULL,
                blood TEXT NOT NULL DEFAULT '',
                department TEXT NOT NULL,
                contact TEXT NOT NULL,
                emergency TEXT NOT NULL DEFAULT '',
                history TEXT NOT NULL DEFAULT '',
                diagnosis TEXT NOT NULL DEFAULT '',
                treatment TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                doctor TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Scheduled'
                    CHECK (status IN ('Scheduled','Completed','Cancelled','Rescheduled'))
            );
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                amount REAL NOT NULL CHECK (amount > 0),
                date TEXT NOT NULL,
                method TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
                    CHECK (status IN ('Paid','Pending','Partial')),
                notes TEXT NOT NULL DEFAULT ''
            );
            """
        )


def as_dict(row):
    return dict(row) if row is not None else None


def validate_date(value):
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("Enter a valid date in YYYY-MM-DD format.")
    if parsed.isoformat() != value:
        raise ValueError("Enter a valid date in YYYY-MM-DD format.")
    return value


def validate_record(kind, data, db, record_id=None):
    if not isinstance(data, dict):
        raise ValueError("A JSON object is required.")
    if kind == "patients":
        name = str(data.get("name", "")).strip()
        department = str(data.get("department", "")).strip()
        contact = str(data.get("contact", "")).strip()
        if not name or len(name) > 120:
            raise ValueError("Patient name is required and must be 120 characters or fewer.")
        if not department or len(department) > 100:
            raise ValueError("Department is required and must be 100 characters or fewer.")
        emergency = str(data.get("emergency", "")).strip()
        phone_pattern = r"[+()\-\s\d]{7,20}"
        if not re.fullmatch(phone_pattern, contact) or sum(c.isdigit() for c in contact) < 7:
            raise ValueError("Enter a valid contact number (at least 7 digits).")
        if emergency and (
            not re.fullmatch(phone_pattern, emergency)
            or sum(c.isdigit() for c in emergency) < 7
        ):
            raise ValueError("Enter a valid emergency contact number (at least 7 digits).")
        raw_age = data.get("age")
        try:
            age = int(raw_age)
        except (TypeError, ValueError):
            raise ValueError("Enter a valid age from 0 to 120.")
        if isinstance(raw_age, bool) or (isinstance(raw_age, float) and not raw_age.is_integer()):
            raise ValueError("Enter a valid age from 0 to 120.")
        if not 0 <= age <= 120:
            raise ValueError("Enter a valid age from 0 to 120.")
        gender = str(data.get("gender", ""))
        if gender not in ("Male", "Female", "Other"):
            raise ValueError("Select a valid gender.")
        return {
            "name": name, "age": age, "gender": gender,
            "blood": str(data.get("blood", ""))[:10],
            "department": department, "contact": contact,
            "emergency": emergency[:40],
            "history": str(data.get("history", "")).strip()[:2000],
            "diagnosis": str(data.get("diagnosis", "")).strip()[:2000],
            "treatment": str(data.get("treatment", "")).strip()[:2000],
        }

    try:
        patient_id = int(data.get("patient_id"))
    except (TypeError, ValueError):
        raise ValueError("Select a valid patient.")
    if not db.execute("SELECT 1 FROM patients WHERE id = ?", (patient_id,)).fetchone():
        raise ValueError("Selected patient was not found.")

    if kind == "appointments":
        doctor = str(data.get("doctor", "")).strip()
        appointment_date = validate_date(data.get("date"))
        try:
            appointment_time = time.fromisoformat(data.get("time", ""))
        except (TypeError, ValueError):
            raise ValueError("Enter a valid appointment time.")
        if appointment_time.strftime("%H:%M") != data.get("time"):
            raise ValueError("Enter a valid appointment time.")
        status = str(data.get("status", "Scheduled"))
        if status not in ("Scheduled", "Completed", "Cancelled", "Rescheduled"):
            raise ValueError("Select a valid appointment status.")
        if not doctor or len(doctor) > 120:
            raise ValueError("Doctor name is required and must be 120 characters or fewer.")
        return {
            "patient_id": patient_id, "doctor": doctor, "date": appointment_date,
            "time": data["time"], "reason": str(data.get("reason", "")).strip()[:2000],
            "status": status,
        }

    try:
        amount = float(data.get("amount"))
    except (TypeError, ValueError):
        raise ValueError("Enter a valid payment amount.")
    if not 0 < amount < 1_000_000_000:
        raise ValueError("Payment amount must be greater than zero.")
    status = str(data.get("status", "Pending"))
    if status not in ("Paid", "Pending", "Partial"):
        raise ValueError("Select a valid payment status.")
    method = str(data.get("method", ""))
    if method not in ("Cash", "UPI", "Card", "Bank Transfer"):
        raise ValueError("Select a valid payment method.")
    return {
        "patient_id": patient_id, "amount": amount,
        "date": validate_date(data.get("date")), "method": method,
        "status": status, "notes": str(data.get("notes", "")).strip()[:2000],
    }


class CareConnectHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_static_file(self, filename, content_type, cache_control="no-cache"):
        content = (ROOT / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers()
        self.wfile.write(content)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("Invalid request size.")
        if length <= 0 or length > MAX_BODY:
            raise ValueError("Request body must be between 1 byte and 64 KB.")
        try:
            return json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("Request body must contain valid JSON.")

    def authenticated(self):
        token = self.headers.get("Authorization", "")
        if not token.startswith("Bearer "):
            return False
        expiry = SESSIONS.get(token[7:])
        if expiry is None:
            return False
        if expiry < datetime.utcnow():
            del SESSIONS[token[7:]]
            return False
        return True

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            self.send_static_file("index.html", "text/html; charset=utf-8")
            return
        if path == "/index.html":
            self.send_response(302)
            self.send_header("Location", "/dashboard")
            self.end_headers()
            return
        static_files = {
            "/dashboard": ("index.html", "text/html; charset=utf-8"),
            "/home.html": ("home.html", "text/html; charset=utf-8"),
            "/home.css": ("home.css", "text/css; charset=utf-8"),
            "/home.js": ("home.js", "text/javascript; charset=utf-8"),
            "/careconnect_lobby.webp": ("careconnect_lobby.webp", "image/webp"),
            "/medical_team.webp": ("medical_team.webp", "image/webp"),
            "/cardiology_care.webp": ("cardiology_care.webp", "image/webp"),
            "/doctor_consult.webp": ("doctor_consult.webp", "image/webp"),
            "/neurology_imaging.webp": ("neurology_imaging.webp", "image/webp"),
            "/patient_records.webp": ("patient_records.webp", "image/webp"),
            "/payment_management.webp": ("payment_management.webp", "image/webp"),
            "/appointment_management.webp": ("appointment_management.webp", "image/webp"),
            "/emergency_care.webp": ("emergency_care.webp", "image/webp"),
            "/orthopedics_care.webp": ("orthopedics_care.webp", "image/webp"),
            "/pediatrics_care.webp": ("pediatrics_care.webp", "image/webp"),
            "/sdes_logo.png": ("sdes_logo.png", "image/png"),
        }
        if path in static_files:
            filename, content_type = static_files[path]
            cache_control = "public, max-age=86400" if path == "/sdes_logo.png" else "no-cache"
            self.send_static_file(filename, content_type, cache_control)
            return
        if not path.startswith("/api/"):
            self.send_json(404, {"error": "Not found."})
            return
        if not self.authenticated():
            self.send_json(401, {"error": "Please sign in again."})
            return
        parts = path.strip("/").split("/")
        if len(parts) != 2 or parts[1] not in ("patients", "appointments", "payments"):
            self.send_json(404, {"error": "Not found."})
            return
        kind = parts[1]
        with connect() as db:
            if kind == "patients":
                rows = db.execute("SELECT * FROM patients ORDER BY id DESC").fetchall()
            elif kind == "appointments":
                rows = db.execute(
                    """SELECT a.*, p.name AS patient_name, p.department
                       FROM appointments a JOIN patients p ON p.id=a.patient_id
                       ORDER BY a.date DESC, a.time DESC"""
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT x.*, p.name AS patient_name
                       FROM payments x JOIN patients p ON p.id=x.patient_id
                       ORDER BY x.date DESC, x.id DESC"""
                ).fetchall()
        self.send_json(200, [as_dict(row) for row in rows])

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/login":
            try:
                data = self.read_json()
            except ValueError as exc:
                self.send_json(400, {"error": str(exc)})
                return
            user = str(data.get("username", "")) if isinstance(data, dict) else ""
            password = str(data.get("password", "")) if isinstance(data, dict) else ""
            if not (hmac.compare_digest(user, USERNAME) and hmac.compare_digest(password, PASSWORD)):
                self.send_json(401, {"error": "Incorrect username or password."})
                return
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = datetime.utcnow() + timedelta(hours=8)
            self.send_json(200, {"token": token})
            return
        if not self.authenticated():
            self.send_json(401, {"error": "Please sign in again."})
            return
        parts = path.strip("/").split("/")
        if len(parts) != 2 or parts[0] != "api" or parts[1] not in ("patients", "appointments", "payments"):
            self.send_json(404, {"error": "Not found."})
            return
        self.write_record(parts[1])

    def do_PUT(self):
        if not self.authenticated():
            self.send_json(401, {"error": "Please sign in again."})
            return
        parts = urlparse(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[0] != "api" or parts[1] not in ("patients", "appointments", "payments"):
            self.send_json(404, {"error": "Not found."})
            return
        try:
            record_id = int(parts[2])
            if record_id <= 0:
                raise ValueError
        except ValueError:
            self.send_json(400, {"error": "Invalid record ID."})
            return
        self.write_record(parts[1], record_id)

    def write_record(self, kind, record_id=None):
        try:
            data = self.read_json()
            with connect() as db:
                fields = validate_record(kind, data, db, record_id)
                columns = list(fields)
                values = [fields[column] for column in columns]
                created = record_id is None
                if record_id is None:
                    query = "INSERT INTO %s (%s) VALUES (%s)" % (
                        kind, ",".join(columns), ",".join("?" for _ in columns)
                    )
                    cursor = db.execute(query, values)
                    record_id = cursor.lastrowid
                else:
                    query = "UPDATE %s SET %s WHERE id = ?" % (
                        kind, ",".join("%s = ?" % column for column in columns)
                    )
                    cursor = db.execute(query, values + [record_id])
                    if cursor.rowcount == 0:
                        self.send_json(404, {"error": "Record not found."})
                        return
            self.send_json(201 if created else 200, {"id": record_id})
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except sqlite3.IntegrityError as exc:
            self.send_json(400, {"error": "The record could not be saved: %s" % exc})
        except sqlite3.Error:
            self.send_json(500, {"error": "The database could not save this record."})

    def do_DELETE(self):
        if not self.authenticated():
            self.send_json(401, {"error": "Please sign in again."})
            return
        parts = urlparse(self.path).path.strip("/").split("/")
        if len(parts) != 3 or parts[0] != "api" or parts[1] not in ("patients", "appointments", "payments"):
            self.send_json(404, {"error": "Not found."})
            return
        try:
            record_id = int(parts[2])
            if record_id <= 0:
                raise ValueError
            with connect() as db:
                cursor = db.execute("DELETE FROM %s WHERE id = ?" % parts[1], (record_id,))
                if cursor.rowcount == 0:
                    self.send_json(404, {"error": "Record not found."})
                    return
            self.send_json(200, {"deleted": True})
        except ValueError:
            self.send_json(400, {"error": "Invalid record ID."})
        except sqlite3.Error:
            self.send_json(500, {"error": "The database could not delete this record."})

    def do_OPTIONS(self):
        self.send_json(405, {"error": "Method not allowed."})


if __name__ == "__main__":
    initialize_database()
    server = ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", "8000"))), CareConnectHandler)
    print("CareConnect prototype running at http://127.0.0.1:%s" % server.server_port)
    print("Credentials use CARECONNECT_USERNAME and CARECONNECT_PASSWORD (defaults: staff / care123).")
    server.serve_forever()
