"""Flask views for InfernoGuard monitoring and administration."""
import hmac
import math
import os
import re
import secrets
import threading
import time
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, abort, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

WIB = timezone(timedelta(hours=7))
HEARTBEAT_SECONDS = 8
PAGE_SIZE = 15
IMAGE_PATH = re.compile(r"/static/captures/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png)")
FIELDS = "id, tanggal, waktu, gambar_path, besaran_api"
ADMINS_TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS admins ("
    "id INT NOT NULL AUTO_INCREMENT, "
    "username VARCHAR(128) NOT NULL, "
    "password_hash VARCHAR(255) NOT NULL, "
    "created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP, "
    "PRIMARY KEY (id), "
    "UNIQUE KEY uq_admins_username (username)"
    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
)


def load_session_key(app):
    env_key = os.environ.get("INFERNOGUARD_SESSION_KEY", "").strip()
    if len(env_key) >= 32:
        return env_key
    key_path = os.path.join(app.root_path, ".session_key")
    try:
        if os.path.isfile(key_path):
            with open(key_path, encoding="utf-8") as handle:
                saved = handle.read().strip()
            if len(saved) >= 32:
                return saved
        generated = secrets.token_hex(32)
        with open(key_path, "w", encoding="utf-8") as handle:
            handle.write(generated)
        return generated
    except OSError:
        app.logger.warning("Could not persist .session_key; using ephemeral key.")
        return secrets.token_hex(32)


def history_row(row):
    path = row["gambar_path"] or ""
    return {
        **row,
        "besaran_api": float(row["besaran_api"]),
        "gambar_path": path if IMAGE_PATH.fullmatch(path) else "",
    }


def history_filters(query, start, end):
    query = query.strip()
    if len(query) > 32:
        raise ValueError("Pencarian maksimal 32 karakter.")
    for day in (start, end):
        if day and (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not date.fromisoformat(day)):
            raise ValueError("Tanggal tidak valid.")
    if start and end and start > end:
        raise ValueError("Tanggal awal harus sebelum atau sama dengan tanggal akhir.")
    conditions, params = [], []
    if query:
        conditions.append("(LOCATE(%s, CAST(id AS CHAR)) > 0 OR LOCATE(%s, tanggal) > 0 OR LOCATE(%s, waktu) > 0)")
        params.extend([query] * 3)
    if start:
        conditions.append("tanggal >= %s")
        params.append(start)
    if end:
        conditions.append("tanggal <= %s")
        params.append(end)
    return (" WHERE " + " AND ".join(conditions) if conditions else ""), params


def validate_record(data):
    try:
        day, clock = data["tanggal"], data["waktu"]
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError
        if not isinstance(clock, str) or not re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?", clock):
            raise ValueError
        date.fromisoformat(day)
        clock = datetime.strptime(clock, "%H:%M" if len(clock) == 5 else "%H:%M:%S")
        size = float(data["besaran_api"])
        if isinstance(data["besaran_api"], bool) or not math.isfinite(size) or not 0 <= size <= 100:
            raise ValueError
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Isi tanggal, waktu, dan luas deteksi antara 0 dan 100%.") from exc
    return day, clock.strftime("%H:%M:%S"), size


class DashboardService:
    def __init__(self, app, *, get_db, state, state_lock, mqtt_connected, probe_camera):
        self.app = app
        self.get_db = get_db
        self.state = state
        self.state_lock = state_lock
        self.mqtt_connected = mqtt_connected
        self.probe_camera = probe_camera
        self.lock = threading.Lock()
        self.last_report = None
        self.camera_checked_at = None
        self.camera_available = None

    def note_telemetry(self):
        with self.lock:
            self.last_report = time.monotonic()

    def main_device(self):
        with self.lock:
            age = None if self.last_report is None else time.monotonic() - self.last_report
        if not self.mqtt_connected():
            return {"state": "unknown", "detail": "Menunggu koneksi MQTT untuk mengecek telemetri."}
        if age is None:
            return {"state": "unknown", "detail": "Belum ada pesan dari ESP32 utama."}
        if age > HEARTBEAT_SECONDS:
            return {"state": "offline", "detail": "Telemetri terakhir diterima lebih dari 8 detik lalu."}
        return {"state": "online", "detail": "Pesan sensor diterima dalam 8 detik terakhir."}

    def live(self):
        device = self.main_device()
        with self.state_lock:
            snapshot = {key: self.state.get(key) for key in (
                "flame_detected", "alert_level", "last_flame_update", "status", "latest_image",
                "latest_capture_time", "latest_result", "latest_fire_pct",
            )}
        if device["state"] != "online":
            snapshot.update(flame_detected=None, alert_level="BELUM DIKETAHUI")
        return {**snapshot, "device": device}

    def rows(self, limit, offset=0, *, filters=("", "", "")):
        clause, params = history_filters(*filters)
        with closing(self.get_db()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                f"SELECT {FIELDS} FROM fire_history{clause} ORDER BY tanggal DESC, waktu DESC, id DESC "
                "LIMIT %s OFFSET %s", (*params, limit, offset),
            )
            return [history_row(row) for row in cursor.fetchall()]

    def metrics(self, days):
        today = datetime.now(WIB).date()
        start = today - timedelta(days=days - 1)
        with closing(self.get_db()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                "SELECT tanggal, COUNT(*) AS total, AVG(besaran_api) AS rata FROM fire_history "
                "WHERE tanggal BETWEEN %s AND %s GROUP BY tanggal",
                (start.isoformat(), today.isoformat()),
            )
            by_day = {row["tanggal"]: row for row in cursor.fetchall()}
        points = []
        for step in range(days):
            day = (start + timedelta(days=step)).isoformat()
            row = by_day.get(day)
            points.append({
                "date": day,
                "count": int(row["total"]) if row else 0,
                "average": round(float(row["rata"]), 2) if row else None,
            })
        return {"points": points, "total": sum(point["count"] for point in points)}

    def devices(self):
        with self.lock:
            if self.camera_checked_at is None or time.monotonic() - self.camera_checked_at >= 20:
                self.camera_checked_at = time.monotonic()
                threading.Thread(target=self.check_camera, daemon=True).start()
            camera_available = self.camera_available
        try:
            with closing(self.get_db()) as conn, closing(conn.cursor()) as cursor:
                cursor.execute("SELECT id FROM fire_history LIMIT 1")
                cursor.fetchall()
            database = {"state": "online", "detail": "Tabel fire_history dapat dibaca."}
        except Exception:
            self.app.logger.warning("Could not read fire_history", exc_info=True)
            database = {"state": "offline", "detail": "Tabel fire_history tidak dapat dibaca."}
        return {
            "ESP32 utama": self.main_device(),
            "ESP32-CAM": {
                "state": "unknown" if camera_available is None else "online" if camera_available else "offline",
                "detail": {
                    None: "Menunggu pemeriksaan tangkapan pertama.",
                    True: "Endpoint kamera mengembalikan gambar JPEG.",
                    False: "Gambar JPEG tidak dapat diambil dari alamat kamera.",
                }[camera_available],
            },
            "Broker MQTT": {
                "state": "online" if self.mqtt_connected() else "offline",
                "detail": "Koneksi MQTT dari server Python.",
            },
            "MySQL": database,
        }

    def check_camera(self):
        try:
            available = bool(self.probe_camera())
        except Exception:
            available = False
        with self.lock:
            self.camera_available = available

    def write(self, method, values=None, record_id=None):
        with closing(self.get_db()) as conn, closing(conn.cursor()) as cursor:
            if method == "POST":
                day, clock, size = values
                cursor.execute(
                    "INSERT INTO fire_history (tanggal, waktu, gambar_path, besaran_api) "
                    "VALUES (%s, %s, %s, %s)", (day, clock, "", size),
                )
                record_id = cursor.lastrowid
            else:
                cursor.execute("DELETE FROM fire_history WHERE id = %s", (record_id,))
                if cursor.rowcount == 0:
                    return None
            conn.commit()
            return record_id

    def admin_store_status(self):
        try:
            with closing(self.get_db()) as conn, closing(conn.cursor()) as cursor:
                cursor.execute(ADMINS_TABLE_SQL)
                conn.commit()
                cursor.execute("SELECT id FROM admins LIMIT 1")
                return "ready" if cursor.fetchone() is not None else "empty"
        except Exception:
            self.app.logger.warning("Could not check admins table", exc_info=True)
            return "db_error"

    def authenticate_admin(self, username, password):
        username = username.strip()
        if not username or len(username) > 128 or len(password) > 512:
            return None
        with closing(self.get_db()) as conn, closing(conn.cursor(dictionary=True)) as cursor:
            cursor.execute(
                "SELECT id, username, password_hash FROM admins WHERE username = %s LIMIT 1",
                (username,),
            )
            row = cursor.fetchone()
        if row is None or not check_password_hash(row["password_hash"], password):
            return None
        return {"id": row["id"], "username": row["username"]}

    def admin_exists(self, admin_id, username):
        if not isinstance(admin_id, int) or not isinstance(username, str) or not username:
            return False
        with closing(self.get_db()) as conn, closing(conn.cursor()) as cursor:
            cursor.execute(
                "SELECT id FROM admins WHERE id = %s AND username = %s LIMIT 1",
                (admin_id, username),
            )
            return cursor.fetchone() is not None


def register_dashboards(app, **dependencies):
    service = DashboardService(app, **dependencies)
    ui = Blueprint("robot_dashboard", __name__)
    app.secret_key = load_session_key(app)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("INFERNOGUARD_SECURE_COOKIE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )

    def current_admin_valid():
        admin_id = session.get("robot_admin_id")
        admin_user = session.get("robot_admin")
        if not admin_id or not admin_user:
            return False
        return service.admin_exists(admin_id, admin_user)

    def admin_only(handler):
        @wraps(handler)
        def guarded(*args, **kwargs):
            try:
                valid = current_admin_valid()
            except Exception as exc:
                if request.path.startswith("/api/"):
                    return unavailable(exc)
                return redirect(url_for(".login"))
            if not valid:
                session.pop("robot_admin_id", None)
                session.pop("robot_admin", None)
                if request.path.startswith("/api/"):
                    return jsonify(error="Silakan masuk kembali sebagai admin."), 401
                return redirect(url_for(".login"))
            return handler(*args, **kwargs)
        return guarded

    def csrf_token():
        if "robot_csrf" not in session:
            session["robot_csrf"] = secrets.token_urlsafe(32)
        return session["robot_csrf"]

    def valid_csrf(supplied):
        expected = session.get("robot_csrf")
        return bool(expected and supplied and hmac.compare_digest(expected, supplied))

    def unavailable(exc):
        app.logger.warning("Dashboard database request failed", exc_info=exc)
        return jsonify(error="MySQL atau tabel riwayat belum bisa diakses."), 503

    @ui.after_request
    def no_cache(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    @ui.get("/api/monitor/status")
    def status():
        return jsonify(service.live())

    @ui.get("/api/monitor/history")
    def public_history():
        try:
            return jsonify(records=service.rows(10))
        except Exception as exc:
            return unavailable(exc)

    @ui.route("/admin/login", methods=["GET", "POST"])
    def login():
        store_status = service.admin_store_status()
        if store_status != "ready":
            config_message = (
                "Database MySQL belum terhubung. Pastikan layanan MySQL di Laragon sudah dijalankan."
                if store_status == "db_error"
                else "Belum ada akun admin di tabel admins (MySQL). Jalankan manage_admin.py untuk membuat akun admin."
            )
            return render_template("dashboard_login.html", configured=False, config_message=config_message), 503
        try:
            if current_admin_valid():
                return redirect(url_for(".admin"))
        except Exception:
            pass
        error = None
        status_code = 200
        if request.method == "POST":
            if not valid_csrf(request.form.get("csrf_token")):
                error = "Form masuk kedaluwarsa. Coba lagi."
                status_code = 401
            else:
                supplied_user = request.form.get("username", "")
                supplied_password = request.form.get("password", "")
                try:
                    admin_row = service.authenticate_admin(supplied_user, supplied_password)
                except Exception:
                    app.logger.warning("Admin login database query failed", exc_info=True)
                    error = "Database MySQL tidak dapat diakses saat memeriksa akun admin."
                    status_code = 503
                else:
                    if admin_row is not None:
                        session.clear()
                        session.permanent = True
                        session["robot_admin_id"] = admin_row["id"]
                        session["robot_admin"] = admin_row["username"]
                        return redirect(url_for(".admin"))
                    error = "Nama pengguna atau kata sandi salah."
                    status_code = 401
        return render_template("dashboard_login.html", csrf=csrf_token(), error=error, configured=True), status_code

    @ui.get("/admin")
    def admin():
        try:
            if not current_admin_valid():
                return redirect(url_for(".login"))
        except Exception:
            return redirect(url_for(".login"))
        return render_template("dashboard_admin.html", csrf=csrf_token(), today=datetime.now(WIB).date().isoformat())

    @ui.post("/admin/logout")
    @admin_only
    def logout():
        if not valid_csrf(request.form.get("csrf_token")):
            abort(403)
        session.clear()
        return redirect(url_for("index"))

    @ui.get("/api/admin/devices")
    @admin_only
    def devices():
        return jsonify(devices=service.devices())

    @ui.get("/api/admin/metrics")
    @admin_only
    def metrics():
        days = request.args.get("days", 7, type=int)
        if days not in (7, 14, 30):
            return jsonify(error="Pilih periode 7, 14, atau 30 hari."), 400
        try:
            return jsonify(service.metrics(days))
        except Exception as exc:
            return unavailable(exc)

    @ui.get("/api/admin/history")
    @admin_only
    def history():
        page = request.args.get("page", 1, type=int)
        if not 1 <= page <= 1000000:
            return jsonify(error="Nomor halaman tidak valid."), 400
        try:
            filters = tuple(request.args.get(key, default="") for key in ("q", "from", "to"))
            records = service.rows(PAGE_SIZE + 1, (page - 1) * PAGE_SIZE, filters=filters)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except Exception as exc:
            return unavailable(exc)
        return jsonify(records=records[:PAGE_SIZE], has_more=len(records) > PAGE_SIZE, page=page)

    @ui.post("/api/admin/history")
    @ui.delete("/api/admin/history/<int:record_id>")
    @admin_only
    def manage_history(record_id=None):
        if not valid_csrf(request.headers.get("X-CSRF-Token")):
            return jsonify(error="Sesi form kedaluwarsa. Muat ulang halaman."), 403
        values = None
        if request.method != "DELETE":
            data = request.get_json(silent=True)
            if not isinstance(data, dict):
                return jsonify(error="Data riwayat tidak valid."), 400
            try:
                values = validate_record(data)
            except ValueError as exc:
                return jsonify(error=str(exc)), 400
        try:
            updated_id = service.write(request.method, values, record_id)
        except Exception as exc:
            return unavailable(exc)
        if updated_id is None:
            return jsonify(error="Data riwayat tidak ditemukan."), 404
        return jsonify(id=updated_id), 201 if request.method == "POST" else 200

    app.register_blueprint(ui)
    return service


def attach_to_robot_app(robot_app, *, use_monitor_index=True):
    """Hubungkan Dashboard Monitoring & Admin ke app.py tanpa mengubah app.py."""
    import requests as http_requests

    def probe_camera():
        with http_requests.get(robot_app.ESP_CAM_URL, timeout=(2, 3), stream=True) as response:
            return (
                response.status_code == 200
                and response.headers.get("Content-Type", "").split(";")[0].lower() == "image/jpeg"
                and response.raw.read(2) == bytes((255, 216))
            )

    service = register_dashboards(
        robot_app.app,
        get_db=robot_app.get_db_connection,
        state=robot_app.system_state,
        state_lock=robot_app.state_lock,
        mqtt_connected=lambda: robot_app.mqtt_connected,
        probe_camera=probe_camera,
    )

    orig_on_message = robot_app.on_message

    def tracked_on_message(client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8", errors="ignore").strip()
            if (
                (msg.topic == robot_app.MQTT_TOPIC_FLAME and payload.lower() in ("0", "1", "true", "false", "on", "off"))
                or (msg.topic == robot_app.MQTT_TOPIC_STATUS and payload.upper() in ("AMAN", "BAHAYA"))
            ) and not msg.retain:
                service.note_telemetry()
        except Exception:
            pass
        return orig_on_message(client, userdata, msg)

    robot_app.on_message = tracked_on_message

    if use_monitor_index:
        orig_index = robot_app.app.view_functions.get("index")
        if orig_index is not None and "classic_dashboard" not in robot_app.app.view_functions:
            robot_app.app.add_url_rule("/classic", endpoint="classic_dashboard", view_func=orig_index)
        robot_app.app.view_functions["index"] = lambda: render_template("dashboard_monitor.html")

    return service


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    import app as robot_app

    attach_to_robot_app(robot_app)
    threading.Thread(target=robot_app.start_mqtt_thread, daemon=True).start()
    threading.Thread(target=robot_app.status_10s_logger, daemon=True).start()
    host = os.environ.get("INFERNOGUARD_HOST", "0.0.0.0")
    port = int(os.environ.get("INFERNOGUARD_PORT", "8000"))
    robot_app.app.run(host=host, port=port, debug=False, use_reloader=False)

