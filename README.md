# Student Management & Academic Record System (Python CLI)

A modular, menu-driven **Student Management & Academic Record System** built using **pure Python 3** and **SQLite (`sqlite3`)** with zero external framework dependencies.

---

## Features

1. **Module 1 — Student Profile Management (`student.py`)**
   - Full CRUD operations: add, view all, view individual profile, search by ID or partial name, update, and delete (with confirmation).
   - Duplicate Student ID and duplicate email detection.
   - Clean plain-text terminal table formatting.

2. **Module 2 — Academic Performance Management (`academics.py`)**
   - Add and update subject-wise marks (`0–100`), preventing duplicate subject records per student.
   - Automatic total, percentage, letter grade (`A+` through `F`), and pass/fail calculation (minimum `40` per subject; failing even one subject marks overall status as `Fail`).
   - Class average, highest-scoring student, lowest-scoring student, and Top 5 performers.

3. **Module 3 — Attendance Management (`attendance.py`)**
   - Record daily `Present` or `Absent` attendance (defaults to today's date via `datetime.date.today()`).
   - Duplicate `(student_id, attendance_date)` prevention.
   - Update records, view individual attendance history, compute attendance percentage, and identify `< 75%` attendance shortages.

4. **Module 4 — Search, Filter & Sorting (`reports.py`)**
   - Search by Student ID or name.
   - Filter students by branch/course or semester.
   - Sort students alphabetically (`A–Z` / `Z–A`) or by academic percentage.
   - Identify attendance shortages (`< 75%`) and top 5 academic performers.

5. **Module 5 — Dashboard & Analytics (`reports.py`)**
   - Total registered students, branch-wise and semester-wise distribution (`GROUP BY`, `COUNT()`).
   - Overall academic average and overall attendance average (`AVG()`).
   - Pass/fail counts, pass percentage, top 5 performers, and attendance shortage table.

6. **Module 6 — System Management (`main.py`)**
   - Administrator login gate (salted SHA-256 verification via `hashlib` and `hmac.compare_digest`).
   - Menu input validation, graceful error handling, file-based activity logging (`system.log`), system/DB status inspection, and safe exit.

---

## Project Structure

```text
python-student-mgmt-system/
├── main.py            # CLI entry point, menus, admin login, and logging setup
├── database.py        # SQLite connection helper, PRAGMA foreign_keys, table DDL
├── validation.py      # Input normalization, validation rules, and CLI prompt loop
├── student.py         # Student class, CRUD queries, and table formatter
├── academics.py       # Marks management, grading, pass/fail, and rankings
├── attendance.py      # Attendance recording, percentage math, and <75% shortage checks
├── reports.py         # Search/filtering/sorting and terminal analytics dashboard
├── test_system.py     # Automated unittest suite (14 tests across 13+ scenarios)
├── students.db        # SQLite database file (created automatically if missing)
└── README.md          # Project documentation
```

---

## Database Schema (`students.db`)

- **`students`**: `student_id` (`TEXT PRIMARY KEY NOT NULL`), `name`, `age` (`CHECK 15–100`), `gender`, `email` (`UNIQUE`), `phone`, `branch`, `semester` (`CHECK 1–10`), `admission_date` (`YYYY-MM-DD`).
- **`academics`**: `record_id` (`PRIMARY KEY AUTOINCREMENT`), `student_id` (`FK -> students.student_id ON DELETE CASCADE`), `subject`, `marks` (`CHECK 0–100`), `maximum_marks` (`DEFAULT 100`), `UNIQUE (student_id, subject)`.
- **`attendance`**: `attendance_id` (`PRIMARY KEY AUTOINCREMENT`), `student_id` (`FK -> students.student_id ON DELETE CASCADE`), `attendance_date` (`YYYY-MM-DD`), `status` (`CHECK IN ('Present', 'Absent')`), `UNIQUE (student_id, attendance_date)`.

Foreign key enforcement is enabled on every connection with `PRAGMA foreign_keys = ON;`.

---

## Academic & Attendance Rules

- **Grading Scale:** `90–100: A+`, `80–89.99: A`, `70–79.99: B`, `60–69.99: C`, `50–59.99: D`, `< 50: F`.
- **Passing Rule:** Minimum `40` marks in every recorded subject; failing any subject results in overall `Fail` and grade `F`.
- **Attendance Shortage:** Students strictly below `75.00%` attendance (`(Present Days / Total Recorded Days) * 100`) are flagged.

---

## How to Run

### Prerequisites
- Python **3.10+** (verified on Python **3.12.10** with SQLite **3.49.1**)
- Standard library only (no `pip install` required)

### Launch the CLI Application
```powershell
python main.py
```

**Local Demonstration Login Credentials:**
- **Username:** `admin`
- **Password:** `admin123`

*(Optional: Override locally via environment variables `SMS_ADMIN_USER` and `SMS_ADMIN_PASSWORD`.)*

---

## Running Automated Tests

Run the built-in `unittest` suite covering all 13 validation scenarios:

```powershell
python -m unittest -v test_system.py
```
