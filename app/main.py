from fastapi import FastAPI

app = FastAPI(title="Hostel System")


@app.get("/ping")
def ping():
    return {"status": "ok"}

from .db import get_conn

@app.get("/hostels")
def list_hostels():
    sql = """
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
    """
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()