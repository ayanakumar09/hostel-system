# Hostel Management System

Room allocation and maintenance tracking for three university hostels —

PostgreSQL schema, FastAPI backend, and a dashboard for wardens.

**Live:** [https://your-app.up.railway.app](https://your-app.up.railway.app)

![Dashboard](docs/images/Screenshot%202026-12-23%20at%209.41.07PM.png)

<details>

<summary>More views</summary>

![Maintenance backlog](docs/images/Screenshot%202026-12-23%20at%209.41.16PM.png)

![Signed out](docs/images/Screenshot%202026-12-23%20at%209.41.25PM.png)

![Awaiting a room](docs/images/Screenshot%202026-12-23%20at%209.41.35PM.png)

</details>

## What it does

- Live occupancy across three hostels, down to individual beds

- Room allocation with full history of who lived where and when

- Maintenance tickets, surfacing the ones left unattended

- Visitor check-ins and student outings, with open ones flagged

- Students still waiting for a room

## Design decisions

**Occupancy is never stored.** No `current_occupants` on `rooms`, no

`total_rooms` on `hostels`. Both are computed from open allocations at query

time, so they cannot drift out of step with reality.

**Allocations are intervals, not pointers.** A student is linked to a room by a

row with `start_date` and a nullable `end_date`, rather than a `room_id` column

on `students`. The history survives, so "who lived in Kaveri 204 last year" is

answerable.

**Double booking is prevented by the database.** A GiST exclusion constraint

rejects any second stay overlapping an existing one for the same student:

    CONSTRAINT no_overlapping_stays EXCLUDE USING gist (

        student_id WITH =,

        daterange(start_date, COALESCE(end_date, 'infinity'::date), '[)') WITH &&

    )

The half-open range means moving out on the 1st and into another room on the

1st is allowed; two concurrent stays are not.

**Room capacity is enforced in application code,** not the schema — counting

occupants against capacity cannot be expressed declaratively. The allocation

path takes a row lock on the room before checking.

**Occupancy totals avoid join fan-out.** Summing `capacity` across a join to

allocations multiplies it by the occupant count. The occupancy query collapses

each room to one row in a CTE before aggregating.

**Hostels are rows, not tables.** Adding a fourth hostel is an INSERT, not a

schema migration.

## Schema

Nine tables: `hostels`, `students`, `staff`, `rooms`, `allocations`, `tickets`,

`visitors`, `visits`, `outings`.

All timestamps are `TIMESTAMPTZ`. Enumerated values are `CHECK` constraints.

Room numbers are unique per hostel, not globally. Foreign keys are indexed

explicitly, since PostgreSQL does not index them automatically.

## Running it locally

Requires PostgreSQL 16 and Python 3.12.

    createdb hostel_db

    psql hostel_db -f schema.sql

    echo "DATABASE_URL=postgresql://localhost:5432/hostel_db" > .env

    pip install -r requirements.txt

    python [seed.py](http://seed.py)

    uvicorn app.main:app --reload

Dashboard at [http://localhost:8000](http://localhost:8000), API docs at [http://localhost:8000/docs](http://localhost:8000/docs).

`schema.sql` drops and recreates everything and `seed.py` truncates first, so

both are safe to re-run. The seeder checks its own output and fails loudly if

any room ends up over capacity, if an allocation lands on a room under

maintenance, or if `resolved_at` disagrees with a ticket's status.

## Files

    schema.sql     Tables, constraints, indexes

    [seed.py](http://seed.py)        Deterministic sample data with self-checks

    queries.sql    Ten business questions as tested SQL

    app/[main.py](http://main.py)    FastAPI routes

    app/[db.py](http://db.py)      Connection handling

    app/static/    Dashboard

## Author

Ayana Kumar — [B.Tech](http://B.Tech) CSE (AI), Netaji Subhas University of Technology
