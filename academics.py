"""Module 2: Academic Performance Management (marks, grades, pass/fail, rankings)."""

import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional, Sequence, Union

from database import DEFAULT_DB_PATH, db_connection
from student import format_table, get_student_by_id, student_exists
from validation import (
    ValidationError,
    prompt_valid_input,
    validate_marks,
    validate_student_id,
    validate_subject,
)

logger = logging.getLogger(__name__)

# Configurable academic policy constants.
MAX_SUBJECT_MARKS = 100.0
PASS_MARK_PER_SUBJECT = 40.0

# Ordered from highest minimum percentage to lowest.
GRADE_THRESHOLDS = (
    (90.0, "A+"),
    (80.0, "A"),
    (70.0, "B"),
    (60.0, "C"),
    (50.0, "D"),
)


def calculate_grade(percentage: float, passed: bool = True) -> str:
    """Assign a letter grade from percentage; failing any subject results in grade 'F'."""
    if not passed:
        return "F"
    for min_pct, grade in GRADE_THRESHOLDS:
        if percentage >= min_pct:
            return grade
    return "F"


def summarize_student_academics(
    student_info: dict[str, Any],
    subject_records: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Compute total marks, percentage, grade, and pass/fail status for one student."""
    marks_list = [float(record["marks"]) for record in subject_records]
    max_list = [float(record["maximum_marks"]) for record in subject_records]

    total_marks = round(sum(marks_list), 2)
    total_maximum = round(sum(max_list), 2)
    percentage = round((total_marks / total_maximum) * 100.0, 2) if total_maximum > 0 else 0.0

    # A student must score at least PASS_MARK_PER_SUBJECT in every recorded subject.
    passed = bool(marks_list) and all(mark >= PASS_MARK_PER_SUBJECT for mark in marks_list)
    status = "Pass" if passed else "Fail"
    grade = calculate_grade(percentage, passed=passed)

    return {
        "student_id": student_info["student_id"],
        "name": student_info["name"],
        "branch": student_info["branch"],
        "semester": student_info["semester"],
        "subject_count": len(subject_records),
        "total_marks": total_marks,
        "total_maximum": total_maximum,
        "percentage": percentage,
        "grade": grade,
        "status": status,
        "subjects": list(subject_records),
    }


def add_marks(
    student_id: str,
    subject: str,
    marks: Union[str, int, float],
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Add subject-wise marks for an existing student, preventing duplicate subjects."""
    normalized_id = validate_student_id(student_id)
    if not student_exists(normalized_id, db_path=db_path):
        raise ValidationError(f"Student '{normalized_id}' does not exist.")

    normalized_subject = validate_subject(subject)
    valid_marks = validate_marks(marks, max_marks=MAX_SUBJECT_MARKS)

    try:
        with db_connection(db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO academics (student_id, subject, marks, maximum_marks)
                VALUES (?, ?, ?, ?);
                """,
                (normalized_id, normalized_subject, valid_marks, MAX_SUBJECT_MARKS),
            )
            record_id = cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValidationError(
            f"Marks for '{normalized_subject}' already exist for '{normalized_id}'. "
            "Use Update Marks to modify the score."
        ) from exc

    logger.info(
        "Added marks for %s: %s = %.2f/%.0f",
        normalized_id,
        normalized_subject,
        valid_marks,
        MAX_SUBJECT_MARKS,
    )
    return {
        "record_id": record_id,
        "student_id": normalized_id,
        "subject": normalized_subject,
        "marks": valid_marks,
        "maximum_marks": MAX_SUBJECT_MARKS,
    }


def update_marks(
    student_id: str,
    subject: str,
    new_marks: Union[str, int, float],
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Update existing marks for a student's subject."""
    normalized_id = validate_student_id(student_id)
    if not student_exists(normalized_id, db_path=db_path):
        raise ValidationError(f"Student '{normalized_id}' does not exist.")

    normalized_subject = validate_subject(subject)
    valid_marks = validate_marks(new_marks, max_marks=MAX_SUBJECT_MARKS)

    with db_connection(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE academics
            SET marks = ?
            WHERE student_id = ? AND subject = ?;
            """,
            (valid_marks, normalized_id, normalized_subject),
        )
        if cursor.rowcount == 0:
            raise ValidationError(
                f"No existing record for '{normalized_id}' in subject '{normalized_subject}'."
            )
        row = conn.execute(
            """
            SELECT record_id, student_id, subject, marks, maximum_marks
            FROM academics
            WHERE student_id = ? AND subject = ?;
            """,
            (normalized_id, normalized_subject),
        ).fetchone()

    logger.info(
        "Updated marks for %s: %s = %.2f/%.0f",
        normalized_id,
        normalized_subject,
        valid_marks,
        MAX_SUBJECT_MARKS,
    )
    return dict(row)


def get_student_marks(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Fetch all subject mark records for a student sorted alphabetically by subject."""
    normalized_id = validate_student_id(student_id)
    with db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT record_id, student_id, subject, marks, maximum_marks
            FROM academics
            WHERE student_id = ?
            ORDER BY subject ASC;
            """,
            (normalized_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_student_academic_summary(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    """Return calculated academic summary for one student, or None if no marks exist."""
    student = get_student_by_id(student_id, db_path=db_path)
    if student is None:
        return None
    records = get_student_marks(student["student_id"], db_path=db_path)
    if not records:
        return None
    return summarize_student_academics(student, records)


def get_all_academic_summaries(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Compute academic summaries for every student who has at least one subject mark."""
    with db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT s.student_id, s.name, s.branch, s.semester,
                   a.record_id, a.subject, a.marks, a.maximum_marks
            FROM students s
            INNER JOIN academics a ON s.student_id = a.student_id
            ORDER BY s.student_id ASC, a.subject ASC;
            """
        ).fetchall()

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        sid = row["student_id"]
        if sid not in grouped:
            grouped[sid] = {
                "student": {
                    "student_id": sid,
                    "name": row["name"],
                    "branch": row["branch"],
                    "semester": row["semester"],
                },
                "records": [],
            }
        grouped[sid]["records"].append(
            {
                "record_id": row["record_id"],
                "student_id": sid,
                "subject": row["subject"],
                "marks": row["marks"],
                "maximum_marks": row["maximum_marks"],
            }
        )

    return [
        summarize_student_academics(entry["student"], entry["records"])
        for entry in grouped.values()
    ]


def get_highest_scoring_student(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    """Return the academic summary of the highest-scoring student, or None if empty."""
    summaries = get_all_academic_summaries(db_path=db_path)
    if not summaries:
        return None
    return max(summaries, key=lambda item: (item["percentage"], item["total_marks"]))


def get_lowest_scoring_student(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    """Return the academic summary of the lowest-scoring student, or None if empty."""
    summaries = get_all_academic_summaries(db_path=db_path)
    if not summaries:
        return None
    return min(summaries, key=lambda item: (item["percentage"], item["total_marks"]))


def get_class_average(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[float]:
    """Calculate the average percentage across all graded students, or None if empty."""
    summaries = get_all_academic_summaries(db_path=db_path)
    if not summaries:
        return None
    percentages = [item["percentage"] for item in summaries]
    return round(sum(percentages) / len(percentages), 2)


def get_top_students(
    limit: int = 5,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return the top N students sorted by descending percentage and total marks."""
    summaries = get_all_academic_summaries(db_path=db_path)
    ranked = sorted(
        summaries,
        key=lambda item: (-item["percentage"], -item["total_marks"], item["name"]),
    )
    return ranked[:limit]


def display_student_academics(summary: dict[str, Any]) -> None:
    """Display subject-wise marks and overall summary for one student."""
    print(f"\n--- Academic Transcript: {summary['student_id']} - {summary['name']} ---")
    print(f"Branch: {summary['branch']} | Semester: {summary['semester']}")

    headers = ["Subject", "Marks", "Max Marks", "Result"]
    rows = [
        [
            rec["subject"],
            f"{rec['marks']:.2f}",
            f"{rec['maximum_marks']:.0f}",
            "Pass" if rec["marks"] >= PASS_MARK_PER_SUBJECT else "Fail",
        ]
        for rec in summary["subjects"]
    ]
    print(format_table(headers, rows))
    print(
        f"Total: {summary['total_marks']:.2f} / {summary['total_maximum']:.0f} | "
        f"Percentage: {summary['percentage']:.2f}% | "
        f"Grade: {summary['grade']} | Status: {summary['status']}"
    )


def display_academic_summaries_table(summaries: Sequence[dict[str, Any]]) -> None:
    """Display an overall summary table for multiple students."""
    if not summaries:
        print("\nNo academic records found.")
        return

    headers = [
        "Student ID",
        "Name",
        "Branch",
        "Subjects",
        "Total",
        "Percentage",
        "Grade",
        "Status",
    ]
    rows = [
        [
            item["student_id"],
            item["name"],
            item["branch"],
            item["subject_count"],
            f"{item['total_marks']:.2f}/{item['total_maximum']:.0f}",
            f"{item['percentage']:.2f}%",
            item["grade"],
            item["status"],
        ]
        for item in summaries
    ]
    print()
    print(format_table(headers, rows))


def handle_add_marks(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to add marks for a student's subject."""
    print("\n--- Add Subject Marks ---")
    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    if not student_exists(student_id, db_path=db_path):
        print(f"No student found with ID '{student_id}'. Register the student first.")
        return

    subject = prompt_valid_input("Enter Subject Name: ", validate_subject)
    marks = prompt_valid_input(
        f"Enter Marks (0-{MAX_SUBJECT_MARKS:g}): ",
        lambda val: validate_marks(val, max_marks=MAX_SUBJECT_MARKS),
    )

    try:
        record = add_marks(student_id, subject, marks, db_path=db_path)
        print(
            f"Saved marks for {record['student_id']} | "
            f"{record['subject']}: {record['marks']:.2f}/{record['maximum_marks']:.0f}"
        )
    except (ValidationError, sqlite3.Error) as exc:
        print(f"[Error] {exc}")


def handle_update_marks(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to update an existing subject mark."""
    print("\n--- Update Subject Marks ---")
    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    if not student_exists(student_id, db_path=db_path):
        print(f"No student found with ID '{student_id}'.")
        return

    existing_records = get_student_marks(student_id, db_path=db_path)
    if not existing_records:
        print(f"No subject marks found for '{student_id}'. Add marks first.")
        return

    print("Recorded subjects:", ", ".join(rec["subject"] for rec in existing_records))
    subject = prompt_valid_input("Enter Subject Name to update: ", validate_subject)
    marks = prompt_valid_input(
        f"Enter New Marks (0-{MAX_SUBJECT_MARKS:g}): ",
        lambda val: validate_marks(val, max_marks=MAX_SUBJECT_MARKS),
    )

    try:
        updated = update_marks(student_id, subject, marks, db_path=db_path)
        print(
            f"Updated {updated['student_id']} | "
            f"{updated['subject']}: {updated['marks']:.2f}/{updated['maximum_marks']:.0f}"
        )
    except (ValidationError, sqlite3.Error) as exc:
        print(f"[Error] {exc}")


def handle_view_student_academics(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display an individual student's academic transcript."""
    print("\n--- View Student Academic Record ---")
    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    if not student_exists(student_id, db_path=db_path):
        print(f"No student found with ID '{student_id}'.")
        return

    summary = get_student_academic_summary(student_id, db_path=db_path)
    if summary is None:
        print(f"No marks have been recorded yet for '{student_id}'.")
        return
    display_student_academics(summary)


def handle_view_all_academics(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to view all academic summaries plus class statistics."""
    print("\n--- All Academic Performance Records ---")
    summaries = get_all_academic_summaries(db_path=db_path)
    display_academic_summaries_table(summaries)
    if not summaries:
        return

    class_avg = get_class_average(db_path=db_path)
    highest = get_highest_scoring_student(db_path=db_path)
    lowest = get_lowest_scoring_student(db_path=db_path)

    print(f"\nClass Average   : {class_avg:.2f}%")
    if highest is not None:
        print(
            f"Highest Scorer  : {highest['student_id']} - {highest['name']} "
            f"({highest['percentage']:.2f}%, Grade {highest['grade']})"
        )
    if lowest is not None:
        print(
            f"Lowest Scorer   : {lowest['student_id']} - {lowest['name']} "
            f"({lowest['percentage']:.2f}%, Grade {lowest['grade']})"
        )


def handle_view_top_students(
    limit: int = 5,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> None:
    """CLI handler to display the top performing students."""
    print(f"\n--- Top {limit} Academic Performers ---")
    top_list = get_top_students(limit=limit, db_path=db_path)
    display_academic_summaries_table(top_list)
