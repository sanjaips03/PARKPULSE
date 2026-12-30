import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta

DB_PATH = os.environ.get("PARKPULSE_DATABASE", os.path.join(os.path.dirname(__file__), "parkpulse.db"))


@contextmanager
def connection():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user'
        );
        CREATE TABLE IF NOT EXISTS parking_locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            address TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS parking_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location_id INTEGER NOT NULL REFERENCES parking_locations(id) ON DELETE CASCADE,
            slot_code TEXT NOT NULL,
            UNIQUE(location_id, slot_code)
        );
        CREATE TABLE IF NOT EXISTS bookings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            slot_id INTEGER NOT NULL REFERENCES parking_slots(id),
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            created_at TEXT NOT NULL
        );
        """)
        # Demo admin: admin@parkpulse.demo / admin123
        from werkzeug.security import generate_password_hash
        admin = db.execute("SELECT id FROM users WHERE email = ?", ("admin@parkpulse.demo",)).fetchone()
        if not admin:
            db.execute(
                "INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                ("PARKPULSE Admin", "admin@parkpulse.demo", generate_password_hash("admin123"), "admin")
            )
        count = db.execute("SELECT COUNT(*) AS n FROM parking_locations").fetchone()["n"]
        if count == 0:
            seeds = [
                ("Central Plaza Parking", "Gandhipuram, Coimbatore", 12),
                ("Tech Park Garage", "Peelamedu, Coimbatore", 10),
                ("Lakeview Parking Hub", "Ukkadam, Coimbatore", 8),
            ]
            for name, address, slots in seeds:
                cur = db.execute("INSERT INTO parking_locations(name,address) VALUES(?,?)", (name, address))
                loc_id = cur.lastrowid
                for i in range(1, slots + 1):
                    db.execute("INSERT INTO parking_slots(location_id,slot_code) VALUES(?,?)", (loc_id, f"A{i:02d}"))


def get_user_by_email(email):
    with connection() as db:
        row = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id):
    with connection() as db:
        row = db.execute("SELECT id,name,email,role FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def create_user(name, email, password_hash):
    with connection() as db:
        db.execute("INSERT INTO users(name,email,password_hash) VALUES(?,?,?)", (name, email, password_hash))


def get_locations():
    with connection() as db:
        rows = db.execute("""
            SELECT l.id,l.name,l.address,COUNT(s.id) AS total_slots,
            SUM(CASE WHEN b.id IS NULL THEN 1 ELSE 0 END) AS available_slots
            FROM parking_locations l
            LEFT JOIN parking_slots s ON s.location_id=l.id
            LEFT JOIN bookings b ON b.slot_id=s.id AND b.status='active' AND b.end_time > ?
            GROUP BY l.id ORDER BY l.id
        """, (datetime.now().isoformat(),)).fetchall()
        return [dict(r) for r in rows]


def get_location(location_id):
    now = datetime.now().isoformat()
    with connection() as db:
        loc = db.execute("SELECT * FROM parking_locations WHERE id=?", (location_id,)).fetchone()
        if not loc:
            return None
        slots = db.execute("""
            SELECT s.id,s.slot_code,
            CASE WHEN EXISTS(
                SELECT 1 FROM bookings b WHERE b.slot_id=s.id AND b.status='active' AND b.end_time > ?
            ) THEN 0 ELSE 1 END AS available
            FROM parking_slots s WHERE s.location_id=? ORDER BY s.slot_code
        """, (now, location_id)).fetchall()
        result = dict(loc)
        result["slots"] = [dict(s) for s in slots]
        return result


def create_booking(user_id, slot_id, hours):
    now = datetime.now()
    end = now + timedelta(hours=hours)
    with connection() as db:
        # Atomic insert guarded by NOT EXISTS to prevent two users taking the same active slot.
        available = db.execute("""
            SELECT s.id FROM parking_slots s
            WHERE s.id=? AND NOT EXISTS (
                SELECT 1 FROM bookings b
                WHERE b.slot_id=s.id AND b.status='active' AND b.end_time > ?
            )
        """, (slot_id, now.isoformat())).fetchone()
        if not available:
            return None
        cur = db.execute("""
            INSERT INTO bookings(user_id,slot_id,start_time,end_time,status,created_at)
            VALUES(?,?,?,?, 'active', ?)
        """, (user_id, slot_id, now.isoformat(), end.isoformat(), now.isoformat()))
        return cur.lastrowid


def get_user_bookings(user_id):
    with connection() as db:
        rows = db.execute("""
            SELECT b.*,s.slot_code,l.name AS location_name,l.address
            FROM bookings b JOIN parking_slots s ON s.id=b.slot_id
            JOIN parking_locations l ON l.id=s.location_id
            WHERE b.user_id=? ORDER BY b.id DESC
        """, (user_id,)).fetchall()
        return [dict(r) for r in rows]


def cancel_booking(booking_id, user_id):
    with connection() as db:
        cur = db.execute(
            "UPDATE bookings SET status='cancelled' WHERE id=? AND user_id=? AND status='active'",
            (booking_id, user_id)
        )
        return cur.rowcount > 0


def get_all_bookings():
    with connection() as db:
        rows = db.execute("""
            SELECT b.*,u.name AS user_name,u.email,s.slot_code,l.name AS location_name
            FROM bookings b JOIN users u ON u.id=b.user_id
            JOIN parking_slots s ON s.id=b.slot_id
            JOIN parking_locations l ON l.id=s.location_id
            ORDER BY b.id DESC LIMIT 100
        """).fetchall()
        return [dict(r) for r in rows]


def get_dashboard_stats():
    with connection() as db:
        users = db.execute("SELECT COUNT(*) AS n FROM users WHERE role='user'").fetchone()["n"]
        locations = db.execute("SELECT COUNT(*) AS n FROM parking_locations").fetchone()["n"]
        active = db.execute("SELECT COUNT(*) AS n FROM bookings WHERE status='active' AND end_time > ?", (datetime.now().isoformat(),)).fetchone()["n"]
        total = db.execute("SELECT COUNT(*) AS n FROM bookings").fetchone()["n"]
        return {"users": users, "locations": locations, "active": active, "total": total}


def create_location(name, address, total_slots):
    with connection() as db:
        cur = db.execute("INSERT INTO parking_locations(name,address) VALUES(?,?)", (name, address))
        location_id = cur.lastrowid
        for i in range(1, total_slots + 1):
            db.execute("INSERT INTO parking_slots(location_id,slot_code) VALUES(?,?)", (location_id, f"B{i:02d}"))
