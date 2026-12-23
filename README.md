# hostel-system

PostgreSQL 16 schema for a hostel: buildings, rooms, students, staff, room allocations, maintenance tickets, visitors, and outings.

A student cannot hold two overlapping stays. `allocations` rejects the second booking with an exclusion constraint. How many people are in a room is computed from open allocations, not stored on the room or the hostel.
