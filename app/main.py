from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import get_conn

app = FastAPI(title="Hostel System")

STATIC_DIR = Path(__file__).resolve().parent / "static"


def query(sql, params=None):
    """Run a SELECT and return the rows as a list of dicts."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


@app.get("/ping")
def ping():
    return {"status": "ok"}


@app.get("/api/hostels")
def list_hostels():
    return query("""
        WITH room_occupancy AS (
            SELECT r.room_id, r.hostel_id, r.capacity,
                   COUNT(a.allocation_id) AS occupants
            FROM rooms r
            LEFT JOIN allocations a
                   ON a.room_id = r.room_id
                  AND a.end_date IS NULL
            WHERE r.status = 'available'
            GROUP BY r.room_id, r.hostel_id, r.capacity
        )
        SELECT h.name AS hostel,
               SUM(ro.capacity)                AS total_beds,
               SUM(ro.occupants)               AS occupied,
               SUM(ro.capacity - ro.occupants) AS free_beds,
               ROUND(100.0 * SUM(ro.occupants) / SUM(ro.capacity), 1) AS occupancy_pct
        FROM room_occupancy ro
        JOIN hostels h ON h.hostel_id = ro.hostel_id
        GROUP BY h.hostel_id, h.name
        ORDER BY h.name
    """)


@app.get("/api/tickets/overdue")
def overdue_tickets(days: int = 30):
    return query("""
        SELECT t.ticket_id, t.category, t.description, t.status,
               h.name AS hostel, r.room_number,
               (CURRENT_DATE - t.created_at::date) AS days_open
        FROM tickets t
        LEFT JOIN rooms   r ON r.room_id   = t.room_id
        LEFT JOIN hostels h ON h.hostel_id = r.hostel_id
        WHERE t.status IN ('open', 'in_progress')
          AND t.created_at < now() - (%s || ' days')::interval
        ORDER BY t.created_at
    """, (days,))


@app.get("/api/outings/current")
def current_outings():
    return query("""
        SELECT s.name, s.roll_number, o.left_at, o.destination
        FROM outings o
        JOIN students s ON s.student_id = o.student_id
        WHERE o.returned_at IS NULL
        ORDER BY o.left_at
    """)


@app.get("/api/students/unallocated")
def unallocated_students():
    return query("""
        SELECT s.name, s.roll_number, s.program
        FROM students s
        LEFT JOIN allocations a
               ON a.student_id = s.student_id
              AND a.end_date IS NULL
        WHERE s.status = 'active'
          AND a.allocation_id IS NULL
        ORDER BY s.name
    """)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def home():
    return FileResponse(STATIC_DIR / "index.html")