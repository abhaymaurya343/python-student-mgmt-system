"""Modules 4 & 5: Search, Filtering, Sorting, and Dashboard & Analytics."""

from pathlib import Path
from typing import Any, Optional, Union

from academics import (
    display_academic_summaries_table,
    get_all_academic_summaries,
    get_top_students,
)
from attendance import (
    display_attendance_summaries_table,
    get_attendance_shortages,
)
from database import DEFAULT_DB_PATH, db_connection
from student import (
    display_students_table,
    format_table,
    get_all_students,
)
from validation import (
    prompt_valid_input,
    validate_branch,
    validate_confirmation,
    validate_semester,
)


def filter_students_by_branch(
    branch: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Filter registered students matching the given branch/course (case-insensitive)."""
    target_branch = validate_branch(branch)
    students = get_all_students(db_path=db_path)
    return [student for student in students if student["branch"].upper() == target_branch]


def filter_students_by_semester(
    semester: Union[int, str],
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Filter registered students enrolled in the given semester."""
    target_semester = validate_semester(semester)
    students = get_all_students(db_path=db_path)
    return [student for student in students if student["semester"] == target_semester]


def sort_students_alphabetically(
    reverse: bool = False,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return all students sorted alphabetically by full name (then student ID)."""
    students = get_all_students(db_path=db_path)
    return sorted(
        students,
        key=lambda student: (student["name"].lower(), student["student_id"]),
        reverse=reverse,
    )


def sort_students_by_academic_percentage(
    descending: bool = True,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return all students sorted by academic percentage; ungraded students appear last."""
    students = get_all_students(db_path=db_path)
    summary_by_id = {
        item["student_id"]: item
        for item in get_all_academic_summaries(db_path=db_path)
    }

    combined: list[dict[str, Any]] = []
    for student in students:
        summary = summary_by_id.get(student["student_id"])
        combined.append(
            {
                "student_id": student["student_id"],
                "name": student["name"],
                "branch": student["branch"],
                "semester": student["semester"],
                "percentage": summary["percentage"] if summary is not None else None,
                "grade": summary["grade"] if summary is not None else "N/A",
                "status": summary["status"] if summary is not None else "No Marks",
            }
        )

    return sorted(
        combined,
        key=lambda item: (
            item["percentage"] is None,
            -(item["percentage"] or 0.0) if descending else (item["percentage"] or 0.0),
            item["name"].lower(),
        ),
    )


def get_dashboard_metrics(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Compute all Module 5 analytics using SQLite aggregations and Python summaries."""
    with db_connection(db_path) as conn:
        total_students = int(
            conn.execute("SELECT COUNT(*) FROM students;").fetchone()[0]
        )

        branch_rows = conn.execute(
            """
            SELECT branch, COUNT(*) AS student_count
            FROM students
            GROUP BY branch
            ORDER BY student_count DESC, branch ASC;
            """
        ).fetchall()
        branch_counts = {row["branch"]: int(row["student_count"]) for row in branch_rows}

        semester_rows = conn.execute(
            """
            SELECT semester, COUNT(*) AS student_count
            FROM students
            GROUP BY semester
            ORDER BY semester ASC;
            """
        ).fetchall()
        semester_counts = {
            int(row["semester"]): int(row["student_count"]) for row in semester_rows
        }

        acad_avg_row = conn.execute(
            """
            SELECT ROUND(AVG(student_pct), 2) AS overall_academic_avg
            FROM (
                SELECT (SUM(marks) * 100.0 / SUM(maximum_marks)) AS student_pct
                FROM academics
                GROUP BY student_id
            );
            """
        ).fetchone()
        overall_academic_average: Optional[float] = (
            float(acad_avg_row["overall_academic_avg"])
            if acad_avg_row["overall_academic_avg"] is not None
            else None
        )

        att_avg_row = conn.execute(
            """
            SELECT ROUND(AVG(att_pct), 2) AS overall_attendance_avg
            FROM (
                SELECT (
                    SUM(CASE WHEN status = 'Present' THEN 1.0 ELSE 0.0 END) * 100.0
                    / COUNT(*)
                ) AS att_pct
                FROM attendance
                GROUP BY student_id
            );
            """
        ).fetchone()
        overall_attendance_average: Optional[float] = (
            float(att_avg_row["overall_attendance_avg"])
            if att_avg_row["overall_attendance_avg"] is not None
            else None
        )

    academic_summaries = get_all_academic_summaries(db_path=db_path)
    passed_count = sum(1 for item in academic_summaries if item["status"] == "Pass")
    failed_count = sum(1 for item in academic_summaries if item["status"] == "Fail")
    evaluated_count = len(academic_summaries)
    pass_percentage = (
        round((passed_count / evaluated_count) * 100.0, 2)
        if evaluated_count > 0
        else None
    )

    return {
        "total_students": total_students,
        "branch_counts": branch_counts,
        "semester_counts": semester_counts,
        "overall_academic_average": overall_academic_average,
        "overall_attendance_average": overall_attendance_average,
        "passed_count": passed_count,
        "failed_count": failed_count,
        "evaluated_count": evaluated_count,
        "pass_percentage": pass_percentage,
        "top_performers": get_top_students(limit=5, db_path=db_path),
        "attendance_shortages": get_attendance_shortages(db_path=db_path),
    }


def display_dashboard(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """Render the complete terminal analytics dashboard."""
    metrics = get_dashboard_metrics(db_path=db_path)

    acad_avg_text = (
        f"{metrics['overall_academic_average']:.2f}%"
        if metrics["overall_academic_average"] is not None
        else "N/A (no marks recorded)"
    )
    att_avg_text = (
        f"{metrics['overall_attendance_average']:.2f}%"
        if metrics["overall_attendance_average"] is not None
        else "N/A (no attendance recorded)"
    )
    pass_pct_text = (
        f"{metrics['pass_percentage']:.2f}% "
        f"({metrics['passed_count']}/{metrics['evaluated_count']} evaluated)"
        if metrics["pass_percentage"] is not None
        else "N/A (no marks recorded)"
    )

    print("\n============================================================")
    print("               ACADEMIC & SYSTEM DASHBOARD")
    print("============================================================")
    print(f"Total Registered Students  : {metrics['total_students']}")
    print(f"Overall Academic Average   : {acad_avg_text}")
    print(f"Overall Attendance Average : {att_avg_text}")
    print(f"Students Passed            : {metrics['passed_count']}")
    print(f"Students Failed            : {metrics['failed_count']}")
    print(f"Pass Percentage            : {pass_pct_text}")

    print("\n--- Students by Branch ---")
    if metrics["branch_counts"]:
        branch_rows = [[branch, count] for branch, count in metrics["branch_counts"].items()]
        print(format_table(["Branch", "Students"], branch_rows))
    else:
        print("No students registered yet.")

    print("\n--- Students by Semester ---")
    if metrics["semester_counts"]:
        sem_rows = [[f"Semester {sem}", count] for sem, count in metrics["semester_counts"].items()]
        print(format_table(["Semester", "Students"], sem_rows))
    else:
        print("No students registered yet.")

    print("\n--- Top 5 Academic Performers ---")
    display_academic_summaries_table(metrics["top_performers"])

    print("\n--- Attendance Shortages (Below 75%) ---")
    display_attendance_summaries_table(
        metrics["attendance_shortages"],
        empty_message="No attendance shortages detected.",
    )
    print("============================================================")


def handle_filter_by_branch(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to filter students by branch."""
    print("\n--- Filter Students by Branch ---")
    branch = prompt_valid_input("Enter Branch/Course (e.g., CSE): ", validate_branch)
    matches = filter_students_by_branch(branch, db_path=db_path)
    display_students_table(matches)


def handle_filter_by_semester(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to filter students by semester."""
    print("\n--- Filter Students by Semester ---")
    semester = prompt_valid_input("Enter Semester (1-10): ", validate_semester)
    matches = filter_students_by_semester(semester, db_path=db_path)
    display_students_table(matches)


def handle_sort_alphabetically(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display students sorted alphabetically."""
    print("\n--- Students Sorted Alphabetically ---")
    descending = prompt_valid_input(
        "Sort Z-A instead of A-Z? (y/n): ",
        validate_confirmation,
    )
    students = sort_students_alphabetically(reverse=descending, db_path=db_path)
    display_students_table(students)


def handle_sort_by_academic_percentage(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display students sorted by academic percentage."""
    print("\n--- Students Sorted by Academic Percentage ---")
    ranked = sort_students_by_academic_percentage(descending=True, db_path=db_path)
    if not ranked:
        print("\nNo student records found.")
        return

    headers = ["Student ID", "Name", "Branch", "Sem", "Percentage", "Grade", "Status"]
    rows = [
        [
            item["student_id"],
            item["name"],
            item["branch"],
            item["semester"],
            f"{item['percentage']:.2f}%" if item["percentage"] is not None else "N/A",
            item["grade"],
            item["status"],
        ]
        for item in ranked
    ]
    print()
    print(format_table(headers, rows))


def handle_show_dashboard(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display the analytics dashboard."""
    display_dashboard(db_path=db_path)
