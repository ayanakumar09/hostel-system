-- queries.sql — business questions answered against hostel_db
-- Run all: psql hostel_db -f queries.sql


-- Q1 & Q8: Free beds and occupancy rate per hostel.
-- The CTE collapses each room to one row BEFORE summing, so capacity
-- is not multiplied by the number of occupants (fan-out).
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
ORDER BY h.name;


-- Q2: Active students with no room allocated.
-- Anti-join: LEFT JOIN keeps unmatched students, IS NULL keeps only those.
SELECT s.name, s.roll_number, s.program
FROM students s
LEFT JOIN allocations a
       ON a.student_id = s.student_id
      AND a.end_date IS NULL
WHERE s.status = 'active'
  AND a.allocation_id IS NULL
ORDER BY s.name;


-- Q3: Tickets still open after more than 30 days, with location.
-- LEFT JOIN on rooms because tickets.room_id is nullable (mess complaints).
SELECT t.ticket_id, t.category, t.description,
       h.name AS hostel, r.room_number,
       (CURRENT_DATE - t.created_at::date) AS days_open
FROM tickets t
LEFT JOIN rooms   r ON r.room_id   = t.room_id
LEFT JOIN hostels h ON h.hostel_id = r.hostel_id
WHERE t.status IN ('open', 'in_progress')
  AND t.created_at < now() - interval '30 days'
ORDER BY t.created_at;


-- Q4: Average time to resolve a ticket, by category.
SELECT category,
       COUNT(*) AS resolved,
       AVG(resolved_at - created_at) AS avg_time
FROM tickets
WHERE resolved_at IS NOT NULL
GROUP BY category
ORDER BY avg_time DESC;


-- Q5: Staff ranked by open tickets assigned to them.
SELECT st.name, st.role, h.name AS hostel, COUNT(*) AS open_tickets
FROM tickets t
JOIN staff   st ON st.staff_id = t.assigned_to
JOIN hostels h  ON h.hostel_id = st.hostel_id
WHERE t.status IN ('open', 'in_progress')
GROUP BY st.staff_id, st.name, st.role, h.name
ORDER BY open_tickets DESC;


-- Q6: Students currently out of the hostel.
SELECT s.name, o.left_at, o.destination
FROM outings o
JOIN students s ON s.student_id = o.student_id
WHERE o.returned_at IS NULL
ORDER BY o.left_at;


-- Q7: Everyone who has ever lived in Kaveri 204.
-- This is the query the allocations table exists for: with room_id on
-- students, past residents would be unrecoverable.
SELECT s.name, a.start_date, a.end_date
FROM allocations a
JOIN students s ON s.student_id = a.student_id
JOIN rooms   r ON r.room_id    = a.room_id
JOIN hostels h ON h.hostel_id  = r.hostel_id
WHERE h.name = 'Kaveri' AND r.room_number = '204'
ORDER BY a.start_date;


-- Q9: Students who have changed rooms at least once.
-- HAVING filters after grouping; WHERE cannot see COUNT(*).
SELECT s.name, s.roll_number, COUNT(*) AS stays
FROM allocations a
JOIN students s ON s.student_id = a.student_id
GROUP BY s.student_id, s.name, s.roll_number
HAVING COUNT(*) > 1
ORDER BY stays DESC, s.name;


-- Q10: Tickets raised per month over the last six months.
-- date_trunc flattens every timestamp in a month to the 1st so they group.
SELECT date_trunc('month', created_at)::date AS month,
       COUNT(*) AS tickets
FROM tickets
WHERE created_at >= now() - interval '6 months'
GROUP BY month
ORDER BY month;