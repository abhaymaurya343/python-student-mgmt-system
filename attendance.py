"""Module 3: Attendance Management (daily records, history, percentage, and <75% shortages)."""

from datetime import date
import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional, Sequence, Union

from database import DEFAULT_DB_PATH, db_connection
from student import format_table, get_student_by_id, student_exists
from validation import (
    VALID_ATTENDANCE_STATUSES,
    ValidationError,
    prompt_valid_input,
    validate_attendance_status,
    validate_date,
    validate_student_id,
)

logger = logging.getLogger(__name__)

# Students strictly below this attendance percentage are flagged with a shortage.
ATTENDANCE_SHORTAGE_THRESHOLD = 75.0


def calculate_attendance_percentage(present_days: int, total_days: int) -> float:
    """Calculate attendance percentage = (Present Days / Total Recorded Days) * 100."""
    if total_days <= 0:
        return 0.0
    return round((present_days / total_days) * 100.0, 2)


def mark_attendance(
    student_id: str,
    attendance_date: Optional[str] = None,
    status: str = "Present",
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Record daily attendance ('Present' or 'Absent') for an existing student."""
    normalized_id = validate_student_id(student_id)
    if not student_exists(normalized_id, db_path=db_path):
        raise ValidationError(f"Student '{normalized_id}' does not exist.")

    target_date = (
        date.today().isoformat()
        if attendance_date is None or not str(attendance_date).strip()
        else validate_date(attendance_date, field_name="Attendance date")
    )
    normalized_status = validate_attendance_status(status)
    if normalized_status not in VALID_ATTENDANCE_STATUSES:
        raise ValidationError("Attendance status must be 'Present' or 'Absent'.")

    try:
        with db_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO attendance (student_id, attendance_date, status)
                VALUES (?, ?, ?);
                """,
                (normalized_id, target_date, normalized_status),
            )
            attendance_id = cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValidationError(
            f"Attendance for '{normalized_id}' on {target_date} is already recorded. "
            "Use Update Attendance to change it."
        ) from exc

    logger.info(
        "Marked %s as %s on %s",
        normalized_id,
        normalized_status,
        target_date,
    )
    return {
        "attendance_id": attendance_id,
        "student_id": normalized_id,
        "attendance_date": target_date,
        "status": normalized_status,
    }


def mark_present(
    student_id: str,
    attendance_date: Optional[str] = None,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Convenience wrapper to mark a student Present for a date (defaults to today)."""
    return mark_attendance(
        student_id=student_id,
        attendance_date=attendance_date,
        status="Present",
        db_path=db_path,
    )


def mark_absent(
    student_id: str,
    attendance_date: Optional[str] = None,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Convenience wrapper to mark a student Absent for a date (defaults to today)."""
    return mark_attendance(
        student_id=student_id,
        attendance_date=attendance_date,
        status="Absent",
        db_path=db_path,
    )


def update_attendance(
    student_id: str,
    attendance_date: str,
    new_status: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Update an existing attendance record for a student on a specific date."""
    normalized_id = validate_student_id(student_id)
    if not student_exists(normalized_id, db_path=db_path):
        raise ValidationError(f"Student '{normalized_id}' does not exist.")

    valid_date = validate_date(attendance_date, field_name="Attendance date")
    valid_status = validate_attendance_status(new_status)

    with db_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE attendance
            SET status = ?
            WHERE student_id = ? AND attendance_date = ?;
            """,
            (valid_status, normalized_id, valid_date),
        )
        if cursor.rowcount == 0:
            raise ValidationError(
                f"No attendance record found for '{normalized_id}' on {valid_date}."
            )
        row = conn.execute(
            """
            SELECT attendance_id, student_id, attendance_date, status
            FROM attendance
            WHERE student_id = ? AND attendance_date = ?;
            """,
            (normalized_id, valid_date),
        ).fetchone()

    logger.info("Updated attendance for %s on %s to %s", normalized_id, valid_date, valid_status)
    return dict(row)


def get_student_attendance_history(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Fetch all attendance records for a student ordered by date descending."""
    normalized_id = validate_student_id(student_id)
    with db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT attendance_id, student_id, attendance_date, status
            FROM attendance
            WHERE student_id = ?
            ORDER BY attendance_date DESC;
            """,
            (normalized_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_student_attendance_summary(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    """Return attendance stats for one student, or None if missing or no records exist."""
    student = get_student_by_id(student_id, db_path=db_path)
    if student is None:
        return None

    history = get_student_attendance_history(student["student_id"], db_path=db_path)
    if not history:
        return None

    total_days = len(history)
    present_days = sum(1 for rec in history if rec["status"] == "Present")
    absent_days = total_days - present_days
    percentage = calculate_attendance_percentage(present_days, total_days)

    return {
        "student_id": student["student_id"],
        "name": student["name"],
        "branch": student["branch"],
        "semester": student["semester"],
        "total_days": total_days,
        "present_days": present_days,
        "absent_days": absent_days,
        "percentage": percentage,
        "is_shortage": percentage < ATTENDANCE_SHORTAGE_THRESHOLD,
        "history": history,
    }


def get_all_attendance_summaries(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return attendance summaries for all students with at least one recorded day."""
    with db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT s.student_id,
                   s.name,
                   s.branch,
                   s.semester,
                   COUNT(a.attendance_id) AS total_days,
                   SUM(CASE WHEN a.status = 'Present' THEN 1 ELSE 0 END) AS present_days,
                   SUM(CASE WHEN a.status = 'Absent' THEN 1 ELSE 0 END) AS absent_days
            FROM students s
            INNER JOIN attendance a ON s.student_id = a.student_id
            GROUP BY s.student_id, s.name, s.branch, s.semester
            ORDER BY s.student_id ASC;
            """
        ).fetchall()

    summaries: list[dict[str, Any]] = []
    for row in rows:
        total_days = int(row["total_days"])
        present_days = int(row["present_days"])
        absent_days = int(row["absent_days"])
        percentage = calculate_attendance_percentage(present_days, total_days)
        summaries.append(
            {
                "student_id": row["student_id"],
                "name": row["name"],
                "branch": row["branch"],
                "semester": row["semester"],
                "total_days": total_days,
                "present_days": present_days,
                "absent_days": absent_days,
                "percentage": percentage,
                "is_shortage": percentage < ATTENDANCE_SHORTAGE_THRESHOLD,
            }
        )
    return summaries


def get_attendance_shortages(
    threshold: float = ATTENDANCE_SHORTAGE_THRESHOLD,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return students whose attendance percentage is strictly below the threshold."""
    summaries = get_all_attendance_summaries(db_path=db_path)
    shortages = [item for item in summaries if item["percentage"] < threshold]
    return sorted(shortages, key=lambda item: (item["percentage"], item["student_id"]))


def get_attendance_shortage_ids(
    threshold: float = ATTENDANCE_SHORTAGE_THRESHOLD,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> set[str]:
    """Return a set of student IDs currently below the attendance threshold."""
    return {
        item["student_id"]
        for item in get_attendance_shortages(threshold=threshold, db_path=db_path)
    }


def get_overall_attendance_average(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[float]:
    """Return average attendance percentage across students with attendance records."""
    summaries = get_all_attendance_summaries(db_path=db_path)
    if not summaries:
        return None
    percentages = [item["percentage"] for item in summaries]
    return round(sum(percentages) / len(percentages), 2)


def display_student_attendance_history(summary: dict[str, Any]) -> None:
    """Print an individual student's attendance history and percentage summary."""
    print(f"\n--- Attendance History: {summary['student_id']} - {summary['name']} ---")
    print(f"Branch: {summary['branch']} | Semester: {summary['semester']}")

    headers = ["Date", "Status"]
    rows = [[rec["attendance_date"], rec["status"]] for rec in summary["history"]]
    print(format_table(headers, rows))

    shortage_note = " [SHORTAGE < 75%]" if summary["is_shortage"] else " [OK]"
    print(
        f"Present: {summary['present_days']} | Absent: {summary['absent_days']} | "
        f"Total Days: {summary['total_days']} | "
        f"Attendance: {summary['percentage']:.2f}%{shortage_note}"
    )


def display_attendance_summaries_table(
    summaries: Sequence[dict[str, Any]],
    empty_message: str = "No attendance records found.",
) -> None:
    """Print an attendance summary table across students."""
    if not summaries:
        print(f"\n{empty_message}")
        return

    shortage_ids = {item["student_id"] for item in summaries if item["is_shortage"]}
    headers = [
        "Student ID",
        "Name",
        "Branch",
        "Present",
        "Absent",
        "Total Days",
        "Attendance %",
        "Alert",
    ]
    rows = [
        [
            item["student_id"],
            item["name"],
            item["branch"],
            item["present_days"],
            item["absent_days"],
            item["total_days"],
            f"{item['percentage']:.2f}%",
            "SHORTAGE" if item["student_id"] in shortage_ids else "OK",
        ]
        for item in summaries
    ]
    print()
    print(format_table(headers, rows))


def handle_mark_attendance(
    fixed_status: Optional[str] = None,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> None:
    """CLI handler to mark a student Present or Absent on a date (defaults to today)."""
    title = f"Mark Student {fixed_status}" if fixed_status else "Mark Student Attendance"
    print(f"\n--- {title} ---")

    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    if not student_exists(student_id, db_path=db_path):
        print(f"No student found with ID '{student_id}'. Register the student first.")
        return

    today_str = date.today().isoformat()
    attendance_date = prompt_valid_input(
        f"Attendance Date YYYY-MM-DD [{today_str}]: ",
        lambda val: validate_date(val, field_name="Attendance date"),
        allow_blank=True,
        default=today_str,
    )

    status = (
        fixed_status
        if fixed_status is not None
        else prompt_valid_input("Status (Present/P or Absent/A): ", validate_attendance_status)
    )

    try:
        record = mark_attendance(
            student_id=student_id,
            attendance_date=attendance_date,
            status=status,
            db_path=db_path,
        )
        print(
            f"Recorded {record['status']} for {record['student_id']} "
            f"on {record['attendance_date']}."
        )
    except (ValidationError, sqlite3.Error) as exc:
        print(f"[Error] {exc}")


def handle_update_attendance(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to update an existing attendance record."""
    print("\n--- Update Attendance Record ---")
    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    if not student_exists(student_id, db_path=db_path):
        print(f"No student found with ID '{student_id}'.")
        return

    history = get_student_attendance_history(student_id, db_path=db_path)
    if not history:
        print(f"No attendance records found for '{student_id}'.")
        return

    recent_dates = ", ".join(rec["attendance_date"] for rec in history[:5])
    print(f"Recent recorded dates: {recent_dates}")
    attendance_date = prompt_valid_input(
        "Enter Attendance Date to update (YYYY-MM-DD): ",
        lambda val: validate_date(val, field_name="Attendance date"),
    )
    new_status = prompt_valid_input(
        "Enter New Status (Present/P or Absent/A): ",
        validate_attendance_status,
    )

    try:
        updated = update_attendance(student_id, attendance_date, new_status, db_path=db_path)
        print(
            f"Updated {updated['student_id']} on {updated['attendance_date']} "
            f"to {updated['status']}."
        )
    except (ValidationError, sqlite3.Error) as exc:
        print(f"[Error] {exc}")


def handle_view_student_attendance(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to view an individual student's attendance history and percentage."""
    print("\n--- View Student Attendance History ---")
    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    if not student_exists(student_id, db_path=db_path):
        print(f"No student found with ID '{student_id}'.")
        return

    summary = get_student_attendance_summary(student_id, db_path=db_path)
    if summary is None:
        print(f"No attendance records found yet for '{student_id}'.")
        return
    display_student_attendance_history(summary)


def handle_view_attendance_summary(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display attendance summary for all students."""
    print("\n--- Overall Attendance Summary ---")
    summaries = get_all_attendance_summaries(db_path=db_path)
    display_attendance_summaries_table(summaries)
    overall_avg = get_overall_attendance_average(db_path=db_path)
    if overall_avg is not None:
        print(f"Overall Attendance Average: {overall_avg:.2f}%")


def handle_view_attendance_shortages(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display students strictly below 75% attendance."""
    print(f"\n--- Attendance Shortages (Below {ATTENDANCE_SHORTAGE_THRESHOLD:g}%) ---")
    shortages = get_attendance_shortages(db_path=db_path)
    display_attendance_summaries_table(
        shortages,
        empty_message="Great news! No students are below 75% attendance.",
    )
