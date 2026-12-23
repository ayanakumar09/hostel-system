DROP TABLE IF EXISTS visits, outings, tickets, allocations, staff, rooms, visitors, students, hostels CASCADE;

-- Integer equality inside a GiST exclusion constraint needs btree_gist.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Buildings. Each hostel is one row; rooms and staff point at it.
-- Room count is SELECT COUNT(*) FROM rooms, not a column that can drift.
CREATE TABLE hostels (
    hostel_id  SERIAL PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    has_ac     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Residents and former residents. Category and status are constrained enumerations.
CREATE TABLE students (
    student_id         SERIAL PRIMARY KEY,
    name               TEXT NOT NULL,
    roll_number        TEXT NOT NULL UNIQUE,
    email              TEXT UNIQUE,
    program            TEXT,
    category           TEXT CHECK (category IN ('general', 'dasa', 'outside_delhi', 'transfer')),
    country            TEXT DEFAULT 'India',
    cgpa               NUMERIC(4,2) CHECK (cgpa >= 0 AND cgpa <= 10),
    previous_residence TEXT,
    status             TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'graduated', 'withdrawn')),
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Hostel employees. Assigned to one hostel; no pay is stored.
CREATE TABLE staff (
    staff_id   SERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    hostel_id  INTEGER NOT NULL REFERENCES hostels (hostel_id),
    role       TEXT NOT NULL CHECK (role IN ('warden', 'caretaker', 'cleaner', 'electrician', 'plumber', 'security')),
    shift      TEXT CHECK (shift IN ('morning', 'evening', 'night')),
    phone      TEXT,
    status     TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'inactive')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Rooms inside a hostel. Occupancy is derived from allocations, not stored.
CREATE TABLE rooms (
    room_id     SERIAL PRIMARY KEY,
    hostel_id   INTEGER NOT NULL REFERENCES hostels (hostel_id),
    room_number TEXT NOT NULL,
    capacity    INTEGER NOT NULL CHECK (capacity > 0),
    room_type   TEXT NOT NULL CHECK (room_type IN ('single', 'double', 'triple', 'four')),
    status      TEXT NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'maintenance', 'decommissioned')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (hostel_id, room_number)
);

-- A student's stay in a room. end_date NULL means they still live there.
-- No two stays for the same student may overlap. Room capacity is not enforced here.
CREATE TABLE allocations (
    allocation_id SERIAL PRIMARY KEY,
    student_id    INTEGER NOT NULL REFERENCES students (student_id),
    room_id       INTEGER NOT NULL REFERENCES rooms (room_id),
    start_date    DATE NOT NULL,
    end_date      DATE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (end_date IS NULL OR end_date > start_date),
    CONSTRAINT no_overlapping_stays EXCLUDE USING gist (
        student_id WITH =,
        daterange(start_date, COALESCE(end_date, 'infinity'::date), '[)') WITH &&
    )
);

-- Maintenance and mess complaints. Room, reporter, and assignee may be unset.
CREATE TABLE tickets (
    ticket_id    SERIAL PRIMARY KEY,
    room_id      INTEGER REFERENCES rooms (room_id),
    reported_by  INTEGER REFERENCES students (student_id),
    assigned_to  INTEGER REFERENCES staff (staff_id),
    category     TEXT NOT NULL CHECK (category IN ('plumbing', 'electrical', 'cleaning', 'mess', 'other')),
    status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'in_progress', 'resolved', 'closed')),
    description  TEXT NOT NULL,
    resolved_at  TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- People who visit students. A person is stored once; each visit is a separate row.
CREATE TABLE visitors (
    visitor_id   SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    phone        TEXT,
    relationship TEXT,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One check-in of a visitor to see a student. checked_out_at NULL means still on site.
CREATE TABLE visits (
    visit_id       SERIAL PRIMARY KEY,
    visitor_id     INTEGER NOT NULL REFERENCES visitors (visitor_id),
    student_id     INTEGER NOT NULL REFERENCES students (student_id),
    checked_in_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    checked_out_at TIMESTAMPTZ,
    purpose        TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (checked_out_at IS NULL OR checked_out_at > checked_in_at)
);

-- A student leaving the hostel. returned_at NULL means they are still out.
CREATE TABLE outings (
    outing_id   SERIAL PRIMARY KEY,
    student_id  INTEGER NOT NULL REFERENCES students (student_id),
    left_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    returned_at TIMESTAMPTZ,
    destination TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (returned_at IS NULL OR returned_at > left_at)
);

-- Foreign keys are not indexed automatically. These cover the joins and "open tickets".
CREATE INDEX ON rooms (hostel_id);
CREATE INDEX ON staff (hostel_id);
CREATE INDEX ON allocations (student_id);
CREATE INDEX ON allocations (room_id);
CREATE INDEX ON tickets (room_id);
CREATE INDEX ON tickets (assigned_to);
CREATE INDEX ON tickets (status);
CREATE INDEX ON visits (student_id);
CREATE INDEX ON outings (student_id);
