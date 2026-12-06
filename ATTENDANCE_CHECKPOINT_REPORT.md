# Attendance Checkpoint & BLE Proximity Report (`ATTENDANCE_CHECKPOINT_REPORT.md`)

## 1. Implementation Summary
- **Random QR Checkpoints (`backend/app/api/v1/qr_sessions.py`):** HOD/Faculty can switch the QR projector modal to **Random Checkpoint** (`checkpoint_type: "checkpoint"`) during an active session. Students scan the new QR with a fresh GPS reading; `qr_checkpoint_records` stores each checkpoint linked to `session_id`, `student_id`, `challenge_id`, and server timestamp, incrementing `checkpoint_count` on `attendance_records` without forcing repeated camera checks by default.
- **Seminar Hall BLE Beacon Registry (`GET/POST /api/v1/geofences/ble-beacons`):** Supports registering `beacon_id`, `building_id`, `seminar_hall_id`, `enabled`, and `hardware_metadata`. Beacons remain disabled (`enabled: false`) until physical hardware is installed and calibrated.

## 2. Tests Executed
- `test_qr_gps_checkpoints_and_ble_workflow`: **PASSED** — verified initial scan (`checkpoint_count == 1`), random checkpoint scan (`checkpoint_count == 2`), BLE beacon registration, and HOD dashboard summary (`successful_checkpoints >= 2`, `failed_gps_checks >= 1`).

