"""Entry point and Module 6 (System Management) for the Student Management System CLI."""

from datetime import datetime
import getpass
import hashlib
import hmac
import logging
import os
from pathlib import Path
import sqlite3
import sys
from typing import Callable, Optional, Sequence, Tuple, Union

import academics
import attendance
from database import DEFAULT_DB_PATH, get_database_info, initialize_database
import reports
import student
from validation import ValidationError, validate_menu_choice

LOG_PATH = Path(__file__).resolve().parent / "system.log"

# Documented local demonstration credential (stored only as salted SHA-256 hash).
_DEMO_ADMIN_USER = "admin"
_DEMO_SALT = "sms_local_demo_v1"
_DEMO_PASSWORD_HASH = "89dfbba4291f135b92218812b55c6a14f6ec5b37b8b788d919a9658ef300dd16"
MAX_LOGIN_ATTEMPTS = 3

logger = logging.getLogger(__name__)

MenuOption = Tuple[str, str, Callable[[], None]]


def configure_logging(log_path: Optional[Union[str, Path]] = None) -> None:
    """Configure file-based activity logging without cluttering terminal menus."""
    root_logger = logging.getLogger()
    if root_logger.handlers:
        return

    target_log = Path(log_path) if log_path is not None else LOG_PATH
    root_logger.setLevel(logging.INFO)
    handler = logging.FileHandler(target_log, encoding="utf-8")
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)


def _hash_password(password: str, salt: str = _DEMO_SALT) -> str:
    """Return the salted SHA-256 hex digest for credential comparison."""
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


class SystemSession:
    """Manages administrator authentication and system diagnostics (Module 6)."""

    def __init__(self) -> None:
        self.authenticated = False
        self.username: Optional[str] = None
        self.login_timestamp: Optional[str] = None

    @staticmethod
    def verify_credentials(username: str, password: str) -> bool:
        """Validate administrator credentials using constant-time digest comparison."""
        expected_user = os.environ.get("SMS_ADMIN_USER", _DEMO_ADMIN_USER).strip()
        env_password = os.environ.get("SMS_ADMIN_PASSWORD")
        expected_hash = (
            _hash_password(env_password)
            if env_password is not None
            else os.environ.get("SMS_ADMIN_PASS_HASH", _DEMO_PASSWORD_HASH)
        )

        user_matches = hmac.compare_digest(username.strip(), expected_user)
        pass_matches = hmac.compare_digest(_hash_password(password), expected_hash)
        return user_matches and pass_matches

    def login(self) -> bool:
        """Prompt for administrator login with bounded retry attempts."""
        print("\n========================================")
        print("      STUDENT MANAGEMENT SYSTEM")
        print("========================================")
        print("Administrator Login Required (Max 3 attempts)")

        for attempt in range(1, MAX_LOGIN_ATTEMPTS + 1):
            username = input("Username: ").strip()
            # Use getpass in interactive terminals; fall back to input when stdin is piped.
            password = (
                getpass.getpass("Password: ")
                if sys.stdin.isatty()
                else input("Password: ")
            )

            if self.verify_credentials(username, password):
                self.authenticated = True
                self.username = username
                self.login_timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                logger.info("Administrator '%s' logged in.", username)
                print(f"\nWelcome, Administrator ({username})! Login successful.")
                return True

            remaining = MAX_LOGIN_ATTEMPTS - attempt
            logger.warning("Failed login attempt %d for username '%s'.", attempt, username)
            if remaining > 0:
                print(f"[Auth Error] Invalid credentials. {remaining} attempt(s) remaining.\n")

        print("\nToo many failed login attempts. Exiting safely.")
        logger.error("Application exited after %d failed login attempts.", MAX_LOGIN_ATTEMPTS)
        return False


def _read_recent_logs(
    log_path: Optional[Union[str, Path]] = None,
    max_lines: int = 20,
) -> list[str]:
    """Read the most recent lines from the system activity log."""
    path = Path(log_path) if log_path is not None else LOG_PATH
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as log_file:
        lines = [line.rstrip("\n") for line in log_file]
    return lines[-max_lines:]


def handle_system_status(
    session: SystemSession,
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
    log_path: Optional[Union[str, Path]] = None,
) -> None:
    """Display active session, database file, and schema integrity information."""
    info = get_database_info(db_path=db_path)
    active_log = Path(log_path) if log_path is not None else LOG_PATH
    print("\n--- System & Database Status ---")
    print(f"Logged-in User       : {session.username}")
    print(f"Login Time           : {session.login_timestamp}")
    print(f"Database Path        : {db_path}")
    print(f"Database Tables      : {', '.join(info['tables'])}")
    print(f"Foreign Keys Active  : {info['foreign_keys_enabled']}")
    print(f"Activity Log File    : {active_log}")


def handle_view_logs(log_path: Optional[Union[str, Path]] = None) -> None:
    """Display the latest activity log entries."""
    print("\n--- Recent Activity Log (Last 20 Entries) ---")
    entries = _read_recent_logs(log_path=log_path)
    if not entries:
        print("No activity log entries found yet.")
        return
    for entry in entries:
        print(entry)


def run_menu(
    title: str,
    options: Sequence[MenuOption],
    exit_label: str = "Back to Main Menu",
    banner_subtitle: Optional[str] = None,
) -> None:
    """Display a numbered menu, validate choices, and dispatch actions safely."""
    exit_key = str(len(options) + 1)
    valid_keys = {key for key, _, _ in options} | {exit_key}

    while True:
        print(f"\n========================================")
        print(f"  {title}")
        print("========================================")
        if banner_subtitle:
            print(f"{banner_subtitle}\n")

        for key, label, _ in options:
            print(f"{key}. {label}")
        print(f"{exit_key}. {exit_label}")

        raw_choice = input("\nEnter your choice: ")
        try:
            choice = validate_menu_choice(raw_choice, valid_keys)
        except ValidationError as exc:
            print(f"[Invalid Selection] {exc}")
            continue

        if choice == exit_key:
            return

        action = next(fn for key, _, fn in options if key == choice)
        try:
            action()
        except ValidationError as exc:
            print(f"[Validation Error] {exc}")
        except sqlite3.Error as exc:
            logger.exception("Database error during menu action '%s': %s", choice, exc)
            print(f"[Database Error] An unexpected database error occurred: {exc}")
        except Exception as exc:
            logger.exception("Unexpected error during menu action '%s': %s", choice, exc)
            print(f"[Error] Operation failed unexpectedly: {exc}")


def build_student_menu(db_path: Union[str, Path]) -> Callable[[], None]:
    """Return the submenu handler for Module 1 (Student Management)."""
    options: list[MenuOption] = [
        ("1", "Add New Student", lambda: student.handle_add_student(db_path=db_path)),
        ("2", "View All Registered Students", lambda: student.handle_view_all_students(db_path=db_path)),
        ("3", "View Individual Student Details (by ID)", lambda: student.handle_search_by_id(db_path=db_path)),
        ("4", "Search Students by Name", lambda: student.handle_search_by_name(db_path=db_path)),
        ("5", "Update Student Information", lambda: student.handle_update_student(db_path=db_path)),
        ("6", "Delete Student Record", lambda: student.handle_delete_student(db_path=db_path)),
    ]
    return lambda: run_menu("STUDENT MANAGEMENT", options)


def build_academic_menu(db_path: Union[str, Path]) -> Callable[[], None]:
    """Return the submenu handler for Module 2 (Academic Management)."""
    options: list[MenuOption] = [
        ("1", "Add Subject Marks", lambda: academics.handle_add_marks(db_path=db_path)),
        ("2", "Update Subject Marks", lambda: academics.handle_update_marks(db_path=db_path)),
        ("3", "View Student Academic Record", lambda: academics.handle_view_student_academics(db_path=db_path)),
        ("4", "View All Academic Records & Class Stats", lambda: academics.handle_view_all_academics(db_path=db_path)),
        ("5", "View Top 5 Students", lambda: academics.handle_view_top_students(limit=5, db_path=db_path)),
    ]
    return lambda: run_menu("ACADEMIC PERFORMANCE MANAGEMENT", options)


def build_attendance_menu(db_path: Union[str, Path]) -> Callable[[], None]:
    """Return the submenu handler for Module 3 (Attendance Management)."""
    options: list[MenuOption] = [
        ("1", "Mark Student Present", lambda: attendance.handle_mark_attendance("Present", db_path=db_path)),
        ("2", "Mark Student Absent", lambda: attendance.handle_mark_attendance("Absent", db_path=db_path)),
        ("3", "Record Attendance (Choose Status & Date)", lambda: attendance.handle_mark_attendance(None, db_path=db_path)),
        ("4", "View Student Attendance History", lambda: attendance.handle_view_student_attendance(db_path=db_path)),
        ("5", "Update Attendance Record", lambda: attendance.handle_update_attendance(db_path=db_path)),
        ("6", "View Overall Attendance Summary", lambda: attendance.handle_view_attendance_summary(db_path=db_path)),
        ("7", "View Attendance Shortages (< 75%)", lambda: attendance.handle_view_attendance_shortages(db_path=db_path)),
    ]
    return lambda: run_menu("ATTENDANCE MANAGEMENT", options)


def build_search_filter_menu(db_path: Union[str, Path]) -> Callable[[], None]:
    """Return the submenu handler for Module 4 (Search, Filter & Sorting)."""
    options: list[MenuOption] = [
        ("1", "Search Student by ID", lambda: student.handle_search_by_id(db_path=db_path)),
        ("2", "Search Students by Name", lambda: student.handle_search_by_name(db_path=db_path)),
        ("3", "Filter Students by Branch", lambda: reports.handle_filter_by_branch(db_path=db_path)),
        ("4", "Filter Students by Semester", lambda: reports.handle_filter_by_semester(db_path=db_path)),
        ("5", "Sort Students Alphabetically", lambda: reports.handle_sort_alphabetically(db_path=db_path)),
        ("6", "Sort Students by Academic Percentage", lambda: reports.handle_sort_by_academic_percentage(db_path=db_path)),
        ("7", "Find Students Below 75% Attendance", lambda: attendance.handle_view_attendance_shortages(db_path=db_path)),
        ("8", "Display Top 5 Academic Performers", lambda: academics.handle_view_top_students(limit=5, db_path=db_path)),
    ]
    return lambda: run_menu("SEARCH, FILTER AND SORTING", options)


def build_reports_menu(db_path: Union[str, Path]) -> Callable[[], None]:
    """Return the submenu handler for Module 5 (Reports & Analytics)."""
    options: list[MenuOption] = [
        ("1", "View Complete Analytics Dashboard", lambda: reports.handle_show_dashboard(db_path=db_path)),
        ("2", "View Top 5 Academic Performers", lambda: academics.handle_view_top_students(limit=5, db_path=db_path)),
        ("3", "View Attendance Shortages (< 75%)", lambda: attendance.handle_view_attendance_shortages(db_path=db_path)),
    ]
    return lambda: run_menu("REPORTS AND ANALYTICS", options)


def build_system_menu(
    session: SystemSession,
    db_path: Union[str, Path],
    log_path: Optional[Union[str, Path]] = None,
) -> Callable[[], None]:
    """Return the submenu handler for Module 6 (System Management)."""
    options: list[MenuOption] = [
        (
            "1",
            "View System & Database Status",
            lambda: handle_system_status(session, db_path=db_path, log_path=log_path),
        ),
        ("2", "View Recent Activity Log", lambda: handle_view_logs(log_path=log_path)),
        ("3", "Verify / Re-authenticate Session", lambda: _reauthenticate(session)),
    ]
    return lambda: run_menu("SYSTEM MANAGEMENT", options)


def _reauthenticate(session: SystemSession) -> None:
    """Allow the administrator to re-verify credentials during an active session."""
    if not session.login():
        raise SystemExit(1)


def main(
    db_path: Union[str, Path] = DEFAULT_DB_PATH,
    log_path: Optional[Union[str, Path]] = None,
) -> int:
    """Initialize logging/database, authenticate admin, and start the CLI loop."""
    configure_logging(log_path=log_path)
    try:
        initialize_database(db_path=db_path)
    except sqlite3.Error as exc:
        logger.exception("Failed to initialize database: %s", exc)
        print(f"[Fatal Database Error] Unable to initialize database: {exc}")
        return 1

    session = SystemSession()
    try:
        if not session.login():
            return 1

        main_options: list[MenuOption] = [
            ("1", "Student Management", build_student_menu(db_path)),
            ("2", "Academic Management", build_academic_menu(db_path)),
            ("3", "Attendance Management", build_attendance_menu(db_path)),
            ("4", "Search and Filter", build_search_filter_menu(db_path)),
            ("5", "Reports and Analytics", build_reports_menu(db_path)),
            ("6", "System Management", build_system_menu(session, db_path, log_path)),
        ]
        run_menu(
            "STUDENT MANAGEMENT SYSTEM",
            main_options,
            exit_label="Exit",
            banner_subtitle=f"Welcome, Administrator ({session.username})!",
        )
    except (KeyboardInterrupt, EOFError):
        print("\n\nSession interrupted. Exiting safely...")
    finally:
        if session.authenticated:
            logger.info("Administrator '%s' exited application.", session.username)

    print("\nThank you for using the Student Management System. Goodbye!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
