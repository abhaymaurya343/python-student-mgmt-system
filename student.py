"""Module 1: Student Profile Management (CRUD operations, search, and display)."""

import logging
from pathlib import Path
import sqlite3
from typing import Any, Optional, Sequence, Union

from database import DEFAULT_DB_PATH, db_connection
from validation import (
    ValidationError,
    prompt_valid_input,
    validate_age,
    validate_branch,
    validate_confirmation,
    validate_date,
    validate_email,
    validate_gender,
    validate_name,
    validate_non_empty,
    validate_phone,
    validate_semester,
    validate_student_id,
)

logger = logging.getLogger(__name__)

UPDATABLE_FIELDS = (
    "name",
    "age",
    "gender",
    "email",
    "phone",
    "branch",
    "semester",
    "admission_date",
)

_PROFILE_FIELD_SPECS = (
    ("name", "Full Name", validate_name),
    ("age", "Age (15-100)", validate_age),
    ("gender", "Gender (M/F/O)", validate_gender),
    ("email", "Email Address", validate_email),
    ("phone", "Phone Number (10-15 digits)", validate_phone),
    ("branch", "Course/Branch (e.g., CSE)", validate_branch),
    ("semester", "Semester (1-10)", validate_semester),
    (
        "admission_date",
        "Admission Date (YYYY-MM-DD)",
        lambda val: validate_date(val, field_name="Admission date"),
    ),
)


class Student:
    """Represents a validated student profile."""

    def __init__(
        self,
        student_id: str,
        name: str,
        age: int,
        gender: str,
        email: str,
        phone: str,
        branch: str,
        semester: int,
        admission_date: str,
    ) -> None:
        self.student_id = validate_student_id(student_id)
        self.name = validate_name(name)
        self.age = validate_age(age)
        self.gender = validate_gender(gender)
        self.email = validate_email(email)
        self.phone = validate_phone(phone)
        self.branch = validate_branch(branch)
        self.semester = validate_semester(semester)
        self.admission_date = validate_date(admission_date, field_name="Admission date")

    def to_dict(self) -> dict[str, Any]:
        """Convert the student instance into a dictionary matching database columns."""
        return {
            "student_id": self.student_id,
            "name": self.name,
            "age": self.age,
            "gender": self.gender,
            "email": self.email,
            "phone": self.phone,
            "branch": self.branch,
            "semester": self.semester,
            "admission_date": self.admission_date,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Student":
        """Create a validated Student instance from a dictionary."""
        return cls(
            student_id=data["student_id"],
            name=data["name"],
            age=data["age"],
            gender=data["gender"],
            email=data["email"],
            phone=data["phone"],
            branch=data["branch"],
            semester=data["semester"],
            admission_date=data["admission_date"],
        )

    def __str__(self) -> str:
        return f"{self.student_id} - {self.name} ({self.branch}, Sem {self.semester})"


def format_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    """Format headers and rows into a readable ASCII terminal table."""
    if not rows:
        return "(No records found.)"

    str_rows = [[str(cell) for cell in row] for row in rows]
    widths = [
        max([len(str(headers[idx]))] + [len(row[idx]) for row in str_rows])
        for idx in range(len(headers))
    ]
    border = "+-" + "-+-".join("-" * w for w in widths) + "-+"
    header_row = "| " + " | ".join(
        str(headers[idx]).ljust(widths[idx]) for idx in range(len(headers))
    ) + " |"
    body_rows = [
        "| " + " | ".join(row[idx].ljust(widths[idx]) for idx in range(len(headers))) + " |"
        for row in str_rows
    ]
    return "\n".join([border, header_row, border, *body_rows, border])


def student_exists(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> bool:
    """Return True if a student with the given ID exists in the database."""
    normalized_id = validate_student_id(student_id)
    with db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM students WHERE student_id = ?;",
            (normalized_id,),
        ).fetchone()
    return row is not None


def add_student(
    student_data: dict[str, Any],
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Validate and insert a new student record into SQLite."""
    student = Student.from_dict(student_data)
    record = student.to_dict()

    if student_exists(record["student_id"], db_path=db_path):
        raise ValidationError(f"Student ID '{record['student_id']}' already exists.")

    try:
        with db_connection(db_path) as conn:
            conn.execute(
                """
                INSERT INTO students (
                    student_id, name, age, gender, email,
                    phone, branch, semester, admission_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    record["student_id"],
                    record["name"],
                    record["age"],
                    record["gender"],
                    record["email"],
                    record["phone"],
                    record["branch"],
                    record["semester"],
                    record["admission_date"],
                ),
            )
    except sqlite3.IntegrityError as exc:
        if "email" in str(exc).lower():
            raise ValidationError(
                f"Email '{record['email']}' is already registered to another student."
            ) from exc
        raise ValidationError(
            f"Could not add student '{record['student_id']}' due to a duplicate constraint."
        ) from exc

    logger.info("Added student %s (%s)", record["student_id"], record["name"])
    return record


def get_all_students(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return all registered students sorted by student_id."""
    with db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT student_id, name, age, gender, email,
                   phone, branch, semester, admission_date
            FROM students
            ORDER BY student_id ASC;
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_student_by_id(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    """Fetch a single student dictionary by ID, or None if not found."""
    normalized_id = validate_student_id(student_id)
    with db_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT student_id, name, age, gender, email,
                   phone, branch, semester, admission_date
            FROM students
            WHERE student_id = ?;
            """,
            (normalized_id,),
        ).fetchone()
    return dict(row) if row is not None else None


def search_students_by_name(
    name_query: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Search students using a case-insensitive partial name match."""
    cleaned_query = validate_non_empty(name_query, field_name="Search name")
    # Escape SQL LIKE wildcards so literal '%' or '_' in user input do not match everything.
    escaped = cleaned_query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"

    with db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT student_id, name, age, gender, email,
                   phone, branch, semester, admission_date
            FROM students
            WHERE LOWER(name) LIKE LOWER(?) ESCAPE '\\'
            ORDER BY name ASC, student_id ASC;
            """,
            (pattern,),
        ).fetchall()
    return [dict(row) for row in rows]


def update_student(
    student_id: str,
    updates: dict[str, Any],
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Validate and update one or more fields for an existing student."""
    existing = get_student_by_id(student_id, db_path=db_path)
    if existing is None:
        raise ValidationError(f"No student found with ID '{validate_student_id(student_id)}'.")

    merged = dict(existing)
    for field in UPDATABLE_FIELDS:
        if field in updates and updates[field] is not None:
            merged[field] = updates[field]

    validated = Student.from_dict(merged).to_dict()

    try:
        with db_connection(db_path) as conn:
            conn.execute(
                """
                UPDATE students
                SET name = ?,
                    age = ?,
                    gender = ?,
                    email = ?,
                    phone = ?,
                    branch = ?,
                    semester = ?,
                    admission_date = ?
                WHERE student_id = ?;
                """,
                (
                    validated["name"],
                    validated["age"],
                    validated["gender"],
                    validated["email"],
                    validated["phone"],
                    validated["branch"],
                    validated["semester"],
                    validated["admission_date"],
                    validated["student_id"],
                ),
            )
    except sqlite3.IntegrityError as exc:
        if "email" in str(exc).lower():
            raise ValidationError(
                f"Email '{validated['email']}' is already registered to another student."
            ) from exc
        raise ValidationError("Update failed due to a database constraint.") from exc

    logger.info("Updated student %s", validated["student_id"])
    return validated


def delete_student(
    student_id: str,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
) -> bool:
    """Delete a student by ID (cascading to academics and attendance). Returns True if deleted."""
    normalized_id = validate_student_id(student_id)
    with db_connection(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM students WHERE student_id = ?;",
            (normalized_id,),
        )
    deleted = cursor.rowcount > 0
    if deleted:
        logger.info("Deleted student %s and cascaded related records", normalized_id)
    return deleted


def display_students_table(students: Sequence[dict[str, Any]]) -> None:
    """Print a list of student dictionaries in a formatted terminal table."""
    if not students:
        print("\nNo student records found.")
        return

    headers = [
        "Student ID",
        "Name",
        "Age",
        "Gender",
        "Email",
        "Phone",
        "Branch",
        "Sem",
        "Admission Date",
    ]
    rows = [
        [
            s["student_id"],
            s["name"],
            s["age"],
            s["gender"],
            s["email"],
            s["phone"],
            s["branch"],
            s["semester"],
            s["admission_date"],
        ]
        for s in students
    ]
    print()
    print(format_table(headers, rows))
    print(f"Total records: {len(students)}")


def display_student_details(student: dict[str, Any]) -> None:
    """Print detailed profile fields for a single student."""
    print("\n--- Student Profile ---")
    print(f"Student ID     : {student['student_id']}")
    print(f"Full Name      : {student['name']}")
    print(f"Age            : {student['age']}")
    print(f"Gender         : {student['gender']}")
    print(f"Email          : {student['email']}")
    print(f"Phone          : {student['phone']}")
    print(f"Branch/Course  : {student['branch']}")
    print(f"Semester       : {student['semester']}")
    print(f"Admission Date : {student['admission_date']}")
    print("-----------------------")


def _prompt_profile_fields(existing: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Prompt for all updatable profile fields; blank preserves existing values on update."""
    collected: dict[str, Any] = {}
    for key, label, validator in _PROFILE_FIELD_SPECS:
        if existing is None:
            collected[key] = prompt_valid_input(f"{label}: ", validator)
        else:
            current = existing[key]
            collected[key] = prompt_valid_input(
                f"{label} [{current}]: ",
                validator,
                allow_blank=True,
                default=current,
            )
    return collected


def handle_add_student(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to register a new student with duplicate ID protection."""
    print("\n--- Add New Student ---")
    while True:
        student_id = prompt_valid_input("Student ID (e.g., STU001): ", validate_student_id)
        if student_exists(student_id, db_path=db_path):
            print(f"  [Duplicate ID] Student ID '{student_id}' already exists. Try another.")
            continue
        break

    student_data = {"student_id": student_id, **_prompt_profile_fields()}

    try:
        created = add_student(student_data, db_path=db_path)
        print(f"\nStudent '{created['student_id']} - {created['name']}' added successfully.")
    except (ValidationError, sqlite3.Error) as exc:
        print(f"\n[Error] Could not add student: {exc}")


def handle_view_all_students(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to display all registered students."""
    print("\n--- All Registered Students ---")
    students = get_all_students(db_path=db_path)
    display_students_table(students)


def handle_search_by_id(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to view or search an individual student by Student ID."""
    print("\n--- Find Student by ID ---")
    student_id = prompt_valid_input("Enter Student ID: ", validate_student_id)
    student = get_student_by_id(student_id, db_path=db_path)
    if student is None:
        print(f"No student found with ID '{student_id}'.")
        return
    display_student_details(student)


def handle_search_by_name(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to search students by partial name."""
    print("\n--- Search Students by Name ---")
    query = prompt_valid_input(
        "Enter full or partial name: ",
        lambda val: validate_non_empty(val, field_name="Name query"),
    )
    matches = search_students_by_name(query, db_path=db_path)
    display_students_table(matches)


def handle_update_student(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to update an existing student's information."""
    print("\n--- Update Student Information ---")
    student_id = prompt_valid_input("Enter Student ID to update: ", validate_student_id)
    existing = get_student_by_id(student_id, db_path=db_path)
    if existing is None:
        print(f"No student found with ID '{student_id}'.")
        return

    display_student_details(existing)
    print("Press Enter to keep the current value in brackets.")
    updates = _prompt_profile_fields(existing=existing)

    try:
        updated = update_student(student_id, updates, db_path=db_path)
        print(f"\nStudent '{updated['student_id']}' updated successfully.")
        display_student_details(updated)
    except (ValidationError, sqlite3.Error) as exc:
        print(f"\n[Error] Could not update student: {exc}")


def handle_delete_student(db_path: Union[str, Path] = DEFAULT_DB_PATH) -> None:
    """CLI handler to delete a student after explicit confirmation."""
    print("\n--- Delete Student Record ---")
    student_id = prompt_valid_input("Enter Student ID to delete: ", validate_student_id)
    existing = get_student_by_id(student_id, db_path=db_path)
    if existing is None:
        print(f"No student found with ID '{student_id}'.")
        return

    display_student_details(existing)
    print("Warning: Deleting this student will also delete their academic and attendance records.")
    confirmed = prompt_valid_input(
        f"Confirm deletion of '{student_id}' (y/n): ",
        validate_confirmation,
    )
    if not confirmed:
        print("Deletion cancelled.")
        return

    if delete_student(student_id, db_path=db_path):
        print(f"Student '{student_id}' and related records deleted.")
    else:
        print(f"Student '{student_id}' was not found.")
