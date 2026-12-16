"""Centralized input validation and normalization helpers for the Student Management System."""

from datetime import date, datetime
import math
import re
from typing import Any, Callable, Iterable, Optional, TypeVar

T = TypeVar("T")

# Valid lookup mappings and sets for constrained fields.
_GENDER_MAP = {
    "m": "Male",
    "male": "Male",
    "f": "Female",
    "female": "Female",
    "o": "Other",
    "other": "Other",
}

_ATTENDANCE_STATUS_MAP = {
    "p": "Present",
    "present": "Present",
    "a": "Absent",
    "absent": "Absent",
}

VALID_ATTENDANCE_STATUSES = {"Present", "Absent"}

_STUDENT_ID_PATTERN = re.compile(r"^[A-Z0-9_-]{2,20}$")
_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,99}$")
_EMAIL_PATTERN = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
_BRANCH_PATTERN = re.compile(r"^[A-Z0-9 &.-]{2,30}$")
_SUBJECT_PATTERN = re.compile(r"^[A-Za-z0-9 &+\-/.()]{2,50}$")


class ValidationError(ValueError):
    """Raised when user input fails format, range, or rule validation."""


def _collapse_spaces(value: Any) -> str:
    """Ensure input is a string and collapse consecutive whitespace."""
    if not isinstance(value, str):
        value = str(value) if value is not None else ""
    return " ".join(value.strip().split())


def validate_non_empty(value: Any, field_name: str = "Input") -> str:
    """Validate that a text value is non-empty after trimming whitespace."""
    cleaned = _collapse_spaces(value)
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty.")
    return cleaned


def validate_student_id(value: Any) -> str:
    """Validate and normalize a student ID (uppercase, 2-20 chars: A-Z, 0-9, -, _)."""
    cleaned = _collapse_spaces(value).upper()
    if not cleaned:
        raise ValidationError("Student ID cannot be empty.")
    if not _STUDENT_ID_PATTERN.fullmatch(cleaned):
        raise ValidationError(
            "Student ID must be 2-20 characters using only letters, digits, '-' or '_'."
        )
    return cleaned


def validate_name(value: Any, field_name: str = "Full name") -> str:
    """Validate and normalize a person's full name."""
    cleaned = _collapse_spaces(value)
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty.")
    if not _NAME_PATTERN.fullmatch(cleaned) or not any(ch.isalpha() for ch in cleaned):
        raise ValidationError(
            f"{field_name} must be 2-100 characters and contain only letters, spaces, '.', '-' or \"'\"."
        )
    return cleaned.title()


def _validate_int_range(value: Any, field_name: str, min_val: int, max_val: int) -> int:
    """Parse an integer (excluding booleans) and verify it falls inside [min_val, max_val]."""
    if isinstance(value, bool):
        raise ValidationError(
            f"{field_name} must be a valid whole number between {min_val} and {max_val}."
        )
    try:
        parsed = int(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field_name} must be a valid whole number.") from exc

    if not (min_val <= parsed <= max_val):
        raise ValidationError(f"{field_name} must be between {min_val} and {max_val}.")
    return parsed


def validate_age(value: Any) -> int:
    """Validate student age as an integer between 15 and 100."""
    return _validate_int_range(value, "Age", 15, 100)


def validate_gender(value: Any) -> str:
    """Validate and normalize gender (Male/M, Female/F, Other/O)."""
    cleaned = _collapse_spaces(value).lower()
    if cleaned not in _GENDER_MAP:
        raise ValidationError("Gender must be Male (M), Female (F), or Other (O).")
    return _GENDER_MAP[cleaned]


def validate_email(value: Any) -> str:
    """Validate and normalize an email address."""
    cleaned = _collapse_spaces(value).lower()
    if not cleaned:
        raise ValidationError("Email address cannot be empty.")
    if not _EMAIL_PATTERN.fullmatch(cleaned):
        raise ValidationError("Please enter a valid email address (e.g., name@example.com).")
    return cleaned


def validate_phone(value: Any) -> str:
    """Validate a phone number containing 10 to 15 digits (optional leading '+')."""
    raw = _collapse_spaces(value)
    if not raw:
        raise ValidationError("Phone number cannot be empty.")

    # Remove common formatting characters like spaces, hyphens, and parentheses.
    compact = re.sub(r"[\s\-()]", "", raw)
    if compact.startswith("+"):
        digits = compact[1:]
        prefix = "+"
    else:
        digits = compact
        prefix = ""

    if not digits.isdigit() or not (10 <= len(digits) <= 15):
        raise ValidationError(
            "Phone number must contain 10 to 15 digits (optional leading '+')."
        )
    return f"{prefix}{digits}"


def validate_branch(value: Any) -> str:
    """Validate and normalize a branch/course name (uppercase, 2-30 chars)."""
    cleaned = _collapse_spaces(value).upper()
    if not cleaned:
        raise ValidationError("Branch/Course cannot be empty.")
    if not _BRANCH_PATTERN.fullmatch(cleaned) or not any(ch.isalpha() for ch in cleaned):
        raise ValidationError(
            "Branch/Course must be 2-30 characters and include letters."
        )
    return cleaned


def validate_semester(value: Any) -> int:
    """Validate semester as an integer between 1 and 10."""
    return _validate_int_range(value, "Semester", 1, 10)


def validate_date(
    value: Any,
    field_name: str = "Date",
    allow_future: bool = False,
) -> str:
    """Validate a YYYY-MM-DD date string using Python's datetime module."""
    cleaned = _collapse_spaces(value)
    if not cleaned:
        raise ValidationError(f"{field_name} cannot be empty.")

    try:
        parsed_date = datetime.strptime(cleaned, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError(
            f"{field_name} must be a valid date in YYYY-MM-DD format (e.g., 2026-12-16)."
        ) from exc

    if not allow_future and parsed_date > date.today():
        raise ValidationError(f"{field_name} cannot be in the future.")
    return parsed_date.isoformat()


def validate_subject(value: Any) -> str:
    """Validate and normalize a subject name to Title Case to avoid case duplicates."""
    cleaned = _collapse_spaces(value)
    if not cleaned:
        raise ValidationError("Subject name cannot be empty.")
    if not _SUBJECT_PATTERN.fullmatch(cleaned) or not any(ch.isalpha() for ch in cleaned):
        raise ValidationError(
            "Subject name must be 2-50 characters and contain letters."
        )
    return cleaned.title()


def validate_marks(value: Any, max_marks: float = 100.0) -> float:
    """Validate numeric marks within [0, max_marks], rejecting NaN/Inf/booleans."""
    if isinstance(value, bool):
        raise ValidationError(f"Marks must be a number between 0 and {max_marks:g}.")
    try:
        marks = float(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValidationError("Marks must be a valid number.") from exc

    if not math.isfinite(marks) or not (0.0 <= marks <= max_marks):
        raise ValidationError(f"Marks must be between 0 and {max_marks:g}.")
    return round(marks, 2)


def validate_attendance_status(value: Any) -> str:
    """Validate and normalize attendance status to 'Present' or 'Absent'."""
    cleaned = _collapse_spaces(value).lower()
    if cleaned not in _ATTENDANCE_STATUS_MAP:
        raise ValidationError("Attendance status must be 'Present' (P) or 'Absent' (A).")
    return _ATTENDANCE_STATUS_MAP[cleaned]


def validate_menu_choice(value: Any, valid_options: Iterable[str]) -> str:
    """Validate a CLI menu choice against allowed options."""
    allowed = {str(option).strip() for option in valid_options}
    cleaned = _collapse_spaces(value)
    if cleaned not in allowed:
        raise ValidationError(
            f"Invalid selection '{cleaned}'. Choose one of: {', '.join(sorted(allowed))}."
        )
    return cleaned


def validate_confirmation(value: Any) -> bool:
    """Parse a yes/no confirmation prompt (y/yes -> True, n/no -> False)."""
    cleaned = _collapse_spaces(value).lower()
    if cleaned in {"y", "yes"}:
        return True
    if cleaned in {"n", "no"}:
        return False
    raise ValidationError("Please enter 'y' (yes) or 'n' (no).")


def prompt_valid_input(
    prompt_text: str,
    validator: Callable[[str], T],
    allow_blank: bool = False,
    default: Optional[T] = None,
) -> T:
    """Repeatedly prompt until input passes the given validator or blank keeps default."""
    while True:
        raw_value = input(prompt_text)
        if allow_blank and not raw_value.strip():
            return default  # type: ignore[return-value]
        try:
            return validator(raw_value)
        except ValidationError as exc:
            print(f"  [Invalid Input] {exc}")
