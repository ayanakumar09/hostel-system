"""Reload hostel_db with sample data. Truncates first, so it is safe to re-run.

Requires psycopg2, python-dotenv, and Faker. Reads DATABASE_URL from .env.
The overlap exclusion constraint rejects a past stay that runs into a current
one, and room capacity is enforced here because the database does not.
"""

import os
import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from faker import Faker

SEED = 42
TODAY = date.today()
NOW = datetime.now(timezone.utc)

HOSTELS = (
    ("Alaknanda", True),
    ("Kaveri", False),
    ("Saraswati", False),
)
# 101-115, 201-215, 301-310 is 40 rooms. The spec's "~35" is this floor plan.
ROOM_NUMBERS = (
    [str(n) for n in range(101, 116)]
    + [str(n) for n in range(201, 216)]
    + [str(n) for n in range(301, 311)]
)
# Capacity is the type: single 1, double 2, triple 3, four 4. 16+12+6+6 = 40.
ROOM_TYPES = (
    [("double", 2)] * 16
    + [("triple", 3)] * 12
    + [("single", 1)] * 6
    + [("four", 4)] * 6
)
MAINTENANCE_ROOMS = 5

N_STUDENTS = 250
N_GRADUATED = 15
N_WITHDRAWN = 5
# 85% of the 230 active students. The rest have no allocation.
N_CURRENT = 196
N_WITH_PRIOR_STAY = 30

N_STAFF = 18
STAFF_ROLES = (
    ["warden", "caretaker", "cleaner", "cleaner", "security", "electrician"]
    + ["warden", "caretaker", "cleaner", "security", "electrician", "plumber"]
    + ["warden", "caretaker", "cleaner", "cleaner", "security", "plumber"]
)
SHIFTS = ("morning", "evening", "night")
DASA_COUNTRIES = (
    "Nepal",
    "Sri Lanka",
    "Singapore",
    "United Arab Emirates",
    "Qatar",
    "Bahrain",
    "Kuwait",
    "Malaysia",
)
DEPTS = ("UCS", "UEC", "UME", "UEE", "UCE", "UIT")
PROGRAMS = {
    "UCS": "B.Tech CSE",
    "UEC": "B.Tech ECE",
    "UME": "B.Tech ME",
    "UEE": "B.Tech EE",
    "UCE": "B.Tech CE",
    "UIT": "B.Tech IT",
}

N_TICKETS = 60
N_OLD_OPEN_TICKETS = 10
TICKET_CATEGORIES = ("plumbing", "electrical", "cleaning", "mess", "other")
TICKET_TEXT = {
    "plumbing": (
        "Bathroom tap has been leaking since morning",
        "Floor drain is blocked and water is standing",
        "Flush in the common washroom does not work",
        "No water supply on this floor",
    ),
    "electrical": (
        "Tube light in the room is dead",
        "Switchboard sparks when the fan is turned on",
        "Power socket next to the bed is dead",
        "Ceiling fan does not spin",
    ),
    "cleaning": (
        "Corridor has not been cleaned this week",
        "Washroom needs cleaning",
        "Garbage was not collected yesterday",
        "Common room floor is sticky",
    ),
    "mess": (
        "Dinner was served cold",
        "Mess water dispenser has been empty all day",
        "Utensils at breakfast were not clean",
        "Lunch ran out before the last batch",
    ),
    "other": (
        "Room door lock is jammed",
        "Window pane is cracked",
        "Cupboard hinge has come off",
        "Mattress is torn",
    ),
}

N_VISITORS = 40
N_VISITS = 120
N_OPEN_VISITS = 6
RELATIONSHIPS = ("parent", "sibling", "friend", "relative", "guardian")
VISIT_PURPOSES = (
    "weekend visit",
    "family visit",
    "dropping off luggage",
    "bringing documents",
    "festival",
)

N_OUTINGS = 200
N_OPEN_OUTINGS = 8
DESTINATIONS = (
    "Hauz Khas",
    "Connaught Place",
    "Saket",
    "home",
    "IGI Airport",
    "Nehru Place",
    "Sarojini Nagar",
    "Select Citywalk",
)

COUNT_QUERIES = (
    ("hostels", "SELECT COUNT(*) FROM hostels"),
    ("students", "SELECT COUNT(*) FROM students"),
    ("staff", "SELECT COUNT(*) FROM staff"),
    ("rooms", "SELECT COUNT(*) FROM rooms"),
    ("allocations", "SELECT COUNT(*) FROM allocations"),
    ("tickets", "SELECT COUNT(*) FROM tickets"),
    ("visitors", "SELECT COUNT(*) FROM visitors"),
    ("visits", "SELECT COUNT(*) FROM visits"),
    ("outings", "SELECT COUNT(*) FROM outings"),
)


def truncate(cur):
    cur.execute(
        """
        TRUNCATE TABLE
            visits,
            outings,
            tickets,
            allocations,
            staff,
            rooms,
            visitors,
            students,
            hostels
        RESTART IDENTITY CASCADE
        """
    )


def insert_hostels(cur):
    ids = []
    for name, has_ac in HOSTELS:
        cur.execute(
            """
            INSERT INTO hostels (name, has_ac)
            VALUES (%s, %s)
            RETURNING hostel_id
            """,
            (name, has_ac),
        )
        ids.append(cur.fetchone()[0])
    return ids


def insert_students(cur, rng, fake):
    statuses = (
        ["graduated"] * N_GRADUATED
        + ["withdrawn"] * N_WITHDRAWN
        + ["active"] * (N_STUDENTS - N_GRADUATED - N_WITHDRAWN)
    )
    rng.shuffle(statuses)
    rolls = unique_rolls(rng)
    students = []
    for status, (roll, dept) in zip(statuses, rolls):
        category = rng.choices(
            ("general", "outside_delhi", "dasa", "transfer"),
            weights=(72, 16, 7, 5),
        )[0]
        country = "India"
        if category == "dasa":
            country = rng.choice(DASA_COUNTRIES)
        previous = None
        if category == "transfer" or rng.random() < 0.25:
            previous = fake.city()
        cgpa = round(min(10, max(0, rng.gauss(7.5, 0.8))), 2)
        cur.execute(
            """
            INSERT INTO students (
                name, roll_number, email, program, category, country,
                cgpa, previous_residence, status
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING student_id
            """,
            (
                fake.name(),
                roll,
                fake.unique.email(),
                PROGRAMS[dept],
                category,
                country,
                cgpa,
                previous,
                status,
            ),
        )
        students.append({"id": cur.fetchone()[0], "status": status})
    return students


def unique_rolls(rng):
    used = set()
    rolls = []
    while len(rolls) < N_STUDENTS:
        dept = rng.choice(DEPTS)
        roll = f"{rng.choice((2021, 2022, 2023, 2024))}{dept}{rng.randint(1000, 9999)}"
        if roll in used:
            continue
        used.add(roll)
        rolls.append((roll, dept))
    return rolls


def insert_staff(cur, fake, hostel_ids):
    ids = []
    # Two cleaners are inactive. Everyone else is on shift.
    inactive_at = {3, 9}
    for index, role in enumerate(STAFF_ROLES):
        hostel_id = hostel_ids[index // (N_STAFF // len(hostel_ids))]
        cur.execute(
            """
            INSERT INTO staff (name, hostel_id, role, shift, phone, status)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING staff_id
            """,
            (
                fake.name(),
                hostel_id,
                role,
                SHIFTS[index % len(SHIFTS)],
                fake.phone_number(),
                "inactive" if index in inactive_at else "active",
            ),
        )
        ids.append(cur.fetchone()[0])
    return ids


def insert_rooms(cur, rng, hostel_ids):
    planned = []
    for hostel_id in hostel_ids:
        for number, (room_type, capacity) in zip(ROOM_NUMBERS, ROOM_TYPES):
            planned.append(
                {
                    "hostel_id": hostel_id,
                    "room_number": number,
                    "capacity": capacity,
                    "room_type": room_type,
                    "status": "available",
                }
            )
    for room in rng.sample(planned, MAINTENANCE_ROOMS):
        room["status"] = "maintenance"

    rooms = []
    for room in planned:
        cur.execute(
            """
            INSERT INTO rooms (hostel_id, room_number, capacity, room_type, status)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING room_id
            """,
            (
                room["hostel_id"],
                room["room_number"],
                room["capacity"],
                room["room_type"],
                room["status"],
            ),
        )
        room["id"] = cur.fetchone()[0]
        room["occupants"] = 0
        rooms.append(room)
    return rooms


def insert_allocations(cur, rng, students, rooms):
    available = [room for room in rooms if room["status"] == "available"]
    active = [student["id"] for student in students if student["status"] == "active"]
    rng.shuffle(active)
    current_ids = active[:N_CURRENT]
    history_ids = set(rng.sample(current_ids, N_WITH_PRIOR_STAY))

    for student_id in current_ids:
        room = next(room for room in _shuffled(rng, available) if room["occupants"] < room["capacity"])
        room["occupants"] += 1
        prior_end = None
        if student_id in history_ids:
            prior_start, prior_end = prior_stay(rng)
            prior_room = rng.choice([other for other in available if other["id"] != room["id"]])
            # Closed stay ends before the open one starts, so the ranges do not overlap.
            cur.execute(
                """
                INSERT INTO allocations (student_id, room_id, start_date, end_date)
                VALUES (%s, %s, %s, %s)
                """,
                (student_id, prior_room["id"], prior_start, prior_end),
            )
        start = current_start(rng, prior_end)
        cur.execute(
            """
            INSERT INTO allocations (student_id, room_id, start_date, end_date)
            VALUES (%s, %s, %s, %s)
            """,
            (student_id, room["id"], start, None),
        )


def _shuffled(rng, items):
    copy = list(items)
    rng.shuffle(copy)
    return copy


def prior_stay(rng):
    # Ends yesterday at the latest, so the current stay can still start inside the last year.
    end = TODAY - timedelta(days=rng.randint(20, 420))
    start = end - timedelta(days=rng.randint(60, 200))
    return start, end


def current_start(rng, prior_end):
    earliest = TODAY - timedelta(days=365)
    if prior_end is not None:
        earliest = max(earliest, prior_end + timedelta(days=1))
    span = (TODAY - earliest).days
    if span < 0:
        raise RuntimeError("no date left for the current stay")
    return earliest + timedelta(days=rng.randint(0, span))


def insert_tickets(cur, rng, students, staff_ids, rooms):
    maintenance = [room for room in rooms if room["status"] == "maintenance"]
    student_ids = [student["id"] for student in students]
    made = 0
    # Neglected tickets: still open, reported more than 40 days ago, one per room in maintenance.
    for room in maintenance:
        created = NOW - timedelta(days=rng.randint(41, 90), hours=rng.randint(0, 12))
        insert_ticket(cur, rng, room["id"], rng.choice(student_ids), None, "open", created)
        made += 1
    while made < N_OLD_OPEN_TICKETS:
        created = NOW - timedelta(days=rng.randint(41, 90), hours=rng.randint(0, 12))
        insert_ticket(
            cur, rng, rng.choice(rooms)["id"], rng.choice(student_ids), None, "open", created
        )
        made += 1

    while made < N_TICKETS:
        status = rng.choice(("open", "in_progress", "resolved", "closed"))
        created = NOW - timedelta(days=rng.randint(0, 90), hours=rng.randint(0, 23))
        assignee = rng.choice(staff_ids) if rng.random() < 0.75 else None
        if status in ("resolved", "closed") and created > NOW - timedelta(days=2):
            created = NOW - timedelta(days=rng.randint(2, 60))
        insert_ticket(
            cur, rng, rng.choice(rooms)["id"], rng.choice(student_ids), assignee, status, created
        )
        made += 1


def insert_ticket(cur, rng, room_id, student_id, staff_id, status, created):
    category = rng.choice(TICKET_CATEGORIES)
    resolved = None
    if status in ("resolved", "closed"):
        resolved = created + timedelta(hours=rng.randint(3, 24 * 12))
        if resolved > NOW:
            resolved = NOW - timedelta(minutes=1)
        if resolved <= created:
            resolved = created + timedelta(minutes=30)
    cur.execute(
        """
        INSERT INTO tickets (
            room_id, reported_by, assigned_to, category, status,
            description, resolved_at, created_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            room_id,
            student_id,
            staff_id,
            category,
            status,
            rng.choice(TICKET_TEXT[category]),
            resolved,
            created,
        ),
    )


def insert_visitors(cur, rng, fake):
    ids = []
    for _ in range(N_VISITORS):
        cur.execute(
            """
            INSERT INTO visitors (name, phone, relationship)
            VALUES (%s, %s, %s)
            RETURNING visitor_id
            """,
            (fake.name(), fake.phone_number(), rng.choice(RELATIONSHIPS)),
        )
        ids.append(cur.fetchone()[0])
    return ids


def insert_visits(cur, rng, visitor_ids, student_ids):
    open_visitors = rng.sample(visitor_ids, N_OPEN_VISITS)
    for visitor_id in open_visitors:
        checked_in = NOW - timedelta(hours=rng.randint(1, 8))
        cur.execute(
            """
            INSERT INTO visits (visitor_id, student_id, checked_in_at, checked_out_at, purpose)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (visitor_id, rng.choice(student_ids), checked_in, None, rng.choice(VISIT_PURPOSES)),
        )
    for _ in range(N_VISITS - N_OPEN_VISITS):
        checked_in = NOW - timedelta(days=rng.randint(1, 90), hours=rng.randint(0, 20))
        checked_out = checked_in + timedelta(minutes=rng.randint(20, 240))
        cur.execute(
            """
            INSERT INTO visits (visitor_id, student_id, checked_in_at, checked_out_at, purpose)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                rng.choice(visitor_ids),
                rng.choice(student_ids),
                checked_in,
                checked_out,
                rng.choice(VISIT_PURPOSES),
            ),
        )


def insert_outings(cur, rng, student_ids):
    # Someone who is still out does not also have a trip covering the same hours.
    still_out = rng.sample(student_ids, N_OPEN_OUTINGS)
    home = [student_id for student_id in student_ids if student_id not in set(still_out)]
    for student_id in still_out:
        left = NOW - timedelta(hours=rng.randint(1, 30))
        cur.execute(
            """
            INSERT INTO outings (student_id, left_at, returned_at, destination)
            VALUES (%s, %s, %s, %s)
            """,
            (student_id, left, None, rng.choice(DESTINATIONS)),
        )
    for _ in range(N_OUTINGS - N_OPEN_OUTINGS):
        left = NOW - timedelta(days=rng.randint(1, 90), hours=rng.randint(0, 18))
        returned = left + timedelta(hours=rng.randint(2, 36))
        if returned > NOW:
            returned = NOW - timedelta(minutes=10)
        cur.execute(
            """
            INSERT INTO outings (student_id, left_at, returned_at, destination)
            VALUES (%s, %s, %s, %s)
            """,
            (rng.choice(home), left, returned, rng.choice(DESTINATIONS)),
        )


def assert_seed_holds(cur):
    cur.execute(
        """
        SELECT r.room_number, r.capacity, COUNT(*) AS occupants
        FROM rooms r
        JOIN allocations a ON a.room_id = r.room_id AND a.end_date IS NULL
        GROUP BY r.room_id, r.room_number, r.capacity
        HAVING COUNT(*) > r.capacity
        """
    )
    over = cur.fetchall()
    if over:
        raise RuntimeError(f"rooms over capacity: {over}")

    cur.execute(
        """
        SELECT COUNT(*)
        FROM allocations a
        JOIN rooms r ON r.room_id = a.room_id
        WHERE r.status <> 'available'
        """
    )
    if cur.fetchone()[0] != 0:
        raise RuntimeError("allocation landed on a room that is not available")

    cur.execute(
        """
        SELECT COUNT(*) FROM tickets
        WHERE status = 'open' AND created_at < now() - interval '40 days'
        """
    )
    if cur.fetchone()[0] < 8:
        raise RuntimeError("fewer than 8 open tickets older than 40 days")

    cur.execute(
        """
        SELECT COUNT(*) FROM tickets
        WHERE (status IN ('resolved', 'closed') AND (resolved_at IS NULL OR resolved_at <= created_at))
           OR (status IN ('open', 'in_progress') AND resolved_at IS NOT NULL)
        """
    )
    if cur.fetchone()[0] != 0:
        raise RuntimeError("resolved_at does not match ticket status")


def print_counts(cur):
    for name, sql in COUNT_QUERIES:
        cur.execute(sql)
        print(f"{name}: {cur.fetchone()[0]}")


def main():
    load_dotenv(Path(__file__).resolve().parent / ".env")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise SystemExit("DATABASE_URL is missing from .env")

    rng = random.Random(SEED)
    fake = Faker("en_IN")
    Faker.seed(SEED)
    fake.seed_instance(SEED)

    conn = psycopg2.connect(database_url)
    try:
        with conn.cursor() as cur:
            truncate(cur)
            hostel_ids = insert_hostels(cur)
            students = insert_students(cur, rng, fake)
            staff_ids = insert_staff(cur, fake, hostel_ids)
            rooms = insert_rooms(cur, rng, hostel_ids)
            insert_allocations(cur, rng, students, rooms)
            insert_tickets(cur, rng, students, staff_ids, rooms)
            visitor_ids = insert_visitors(cur, rng, fake)
            active_ids = [student["id"] for student in students if student["status"] == "active"]
            insert_visits(cur, rng, visitor_ids, active_ids)
            insert_outings(cur, rng, active_ids)
            assert_seed_holds(cur)
            print_counts(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
