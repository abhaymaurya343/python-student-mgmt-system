"""Automated unittest suite covering all 13 validation scenarios for the Student Management System."""

from contextlib import redirect_stdout
from datetime import date, timedelta
import io
import os
import subprocess
import sys
import tempfile
import unittest

import academics
import attendance
from database import db_connection, get_database_info, initialize_database
import main
import reports
import student
from validation import ValidationError, validate_date, validate_menu_choice


def _make_student_payload(
    student_id: str = "STU001",
    name: str = "Aarav Sharma",
    email: str = "aarav@example.com",
    branch: str = "CSE",
    semester: int = 4,
) -> dict:
    """Build a valid student dictionary for tests."""
    return {
        "student_id": student_id,
        "name": name,
        "age": 20,
        "gender": "Male",
        "email": email,
        "phone": "9876543210",
        "branch": branch,
        "semester": semester,
        "admission_date": "2024-08-01",
    }


class TestStudentManagementSystem(unittest.TestCase):
    """End-to-end unit and integration tests using isolated temporary databases."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_students.db")
        self.log_path = os.path.join(self.temp_dir.name, "test_system.log")
        initialize_database(self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_01_add_student_valid(self) -> None:
        """Scenario 1: Adding a student with valid information persists normalized fields."""
        created = student.add_student(
            _make_student_payload(
                student_id=" stu001 ",
                name="  aarav   sharma ",
                email="AARAV@Example.COM",
                branch="cse",
            ),
            db_path=self.db_path,
        )
        self.assertEqual(created["student_id"], "STU001")
        self.assertEqual(created["name"], "Aarav Sharma")
        self.assertEqual(created["email"], "aarav@example.com")
        self.assertEqual(created["branch"], "CSE")

        fetched = student.get_student_by_id("STU001", db_path=self.db_path)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["name"], "Aarav Sharma")

    def test_02_add_student_duplicate_id_rejected(self) -> None:
        """Scenario 2: Adding a student with an already existing ID raises ValidationError."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        with self.assertRaises(ValidationError):
            student.add_student(
                _make_student_payload("stu001", "Other Student", "b@example.com"),
                db_path=self.db_path,
            )

    def test_03_search_existing_and_non_existing_student(self) -> None:
        """Scenario 3: Searching by ID and partial name handles both found and missing records."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)

        found = student.get_student_by_id("STU001", db_path=self.db_path)
        self.assertIsNotNone(found)
        self.assertEqual(found["student_id"], "STU001")

        missing = student.get_student_by_id("STU999", db_path=self.db_path)
        self.assertIsNone(missing)

        name_matches = student.search_students_by_name("sharma", db_path=self.db_path)
        self.assertEqual(len(name_matches), 1)
        self.assertEqual(student.search_students_by_name("Nobody", db_path=self.db_path), [])
        self.assertEqual(student.search_students_by_name("%", db_path=self.db_path), [])

    def test_04_update_student_information(self) -> None:
        """Scenario 4: Updating student information modifies targeted fields and keeps others."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        updated = student.update_student(
            "STU001",
            {"branch": "ece", "semester": 6, "phone": "+91 91234-56789"},
            db_path=self.db_path,
        )
        self.assertEqual(updated["branch"], "ECE")
        self.assertEqual(updated["semester"], 6)
        self.assertEqual(updated["phone"], "+919123456789")
        self.assertEqual(updated["name"], "Aarav Sharma")

    def test_05_delete_student_cascades_academics_and_attendance(self) -> None:
        """Scenario 5: Deleting a student removes linked academic and attendance rows."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        academics.add_marks("STU001", "Python", 90, db_path=self.db_path)
        attendance.mark_present("STU001", "2026-12-10", db_path=self.db_path)

        deleted = student.delete_student("STU001", db_path=self.db_path)
        self.assertTrue(deleted)
        self.assertIsNone(student.get_student_by_id("STU001", db_path=self.db_path))

        with db_connection(self.db_path) as conn:
            acad_left = conn.execute("SELECT COUNT(*) FROM academics").fetchone()[0]
            att_left = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
        self.assertEqual(acad_left, 0)
        self.assertEqual(att_left, 0)

    def test_06_invalid_marks_rejected(self) -> None:
        """Scenario 6: Marks below 0, above 100, or non-finite/non-numeric are rejected."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        for bad_mark in (-5, -0.01, 100.01, 150, "nan", "inf", "abc"):
            with self.subTest(bad_mark=bad_mark):
                with self.assertRaises(ValidationError):
                    academics.add_marks("STU001", "Math", bad_mark, db_path=self.db_path)

    def test_07_percentage_grades_and_pass_fail_rules(self) -> None:
        """Scenario 7: Total, percentage, grade scale, and single-subject fail rule work accurately."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        student.add_student(_make_student_payload("STU002", "Priya Verma", "p@example.com"), db_path=self.db_path)

        # Pass with A+
        academics.add_marks("STU001", "Python", 95, db_path=self.db_path)
        academics.add_marks("STU001", "DBMS", 90, db_path=self.db_path)
        s1 = academics.get_student_academic_summary("STU001", db_path=self.db_path)
        self.assertEqual(s1["total_marks"], 185.0)
        self.assertEqual(s1["percentage"], 92.5)
        self.assertEqual(s1["grade"], "A+")
        self.assertEqual(s1["status"], "Pass")

        # High average (65%) but failed one subject (<40) -> Fail and grade F
        academics.add_marks("STU002", "Python", 95, db_path=self.db_path)
        academics.add_marks("STU002", "DBMS", 35, db_path=self.db_path)
        s2 = academics.get_student_academic_summary("STU002", db_path=self.db_path)
        self.assertEqual(s2["percentage"], 65.0)
        self.assertEqual(s2["status"], "Fail")
        self.assertEqual(s2["grade"], "F")

        self.assertEqual(academics.get_class_average(db_path=self.db_path), 78.75)
        self.assertEqual(academics.get_highest_scoring_student(db_path=self.db_path)["student_id"], "STU001")
        self.assertEqual(academics.get_lowest_scoring_student(db_path=self.db_path)["student_id"], "STU002")

    def test_08_prevent_duplicate_subject_records(self) -> None:
        """Scenario 8: Duplicate subject records for the same student are prevented."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        academics.add_marks("STU001", "Python", 88, db_path=self.db_path)

        with self.assertRaises(ValidationError):
            academics.add_marks("STU001", "  python ", 92, db_path=self.db_path)

    def test_09_prevent_duplicate_attendance_same_date(self) -> None:
        """Scenario 9: Duplicate attendance entries on the same date are prevented."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        attendance.mark_present("STU001", "2026-12-10", db_path=self.db_path)

        with self.assertRaises(ValidationError):
            attendance.mark_absent("STU001", "2026-12-10", db_path=self.db_path)

        # Future dates are also rejected by date validator
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        with self.assertRaises(ValidationError):
            validate_date(tomorrow)

    def test_10_attendance_percentage_and_shortage_threshold(self) -> None:
        """Scenario 10: Attendance percentage and <75% shortage detection are accurate."""
        student.add_student(_make_student_payload("STU001", "Aarav Sharma", "a@example.com"), db_path=self.db_path)
        student.add_student(_make_student_payload("STU002", "Priya Verma", "p@example.com"), db_path=self.db_path)

        # STU001: 3/4 = 75.00% -> NOT shortage
        for d in ("2026-12-01", "2026-12-02", "2026-12-03"):
            attendance.mark_present("STU001", d, db_path=self.db_path)
        attendance.mark_absent("STU001", "2026-12-04", db_path=self.db_path)

        # STU002: 2/3 = 66.67% -> shortage (< 75%)
        for d in ("2026-12-01", "2026-12-02"):
            attendance.mark_present("STU002", d, db_path=self.db_path)
        attendance.mark_absent("STU002", "2026-12-03", db_path=self.db_path)

        s1 = attendance.get_student_attendance_summary("STU001", db_path=self.db_path)
        s2 = attendance.get_student_attendance_summary("STU002", db_path=self.db_path)
        self.assertEqual(s1["percentage"], 75.0)
        self.assertFalse(s1["is_shortage"])
        self.assertEqual(s2["percentage"], 66.67)
        self.assertTrue(s2["is_shortage"])

        shortages = attendance.get_attendance_shortages(db_path=self.db_path)
        self.assertEqual([item["student_id"] for item in shortages], ["STU002"])

    def test_11_empty_database_handling(self) -> None:
        """Scenario 11: Every read/analytics operation handles an empty database gracefully."""
        self.assertEqual(student.get_all_students(db_path=self.db_path), [])
        self.assertIsNone(student.get_student_by_id("STU001", db_path=self.db_path))
        self.assertIsNone(academics.get_class_average(db_path=self.db_path))
        self.assertIsNone(academics.get_highest_scoring_student(db_path=self.db_path))
        self.assertEqual(academics.get_top_students(db_path=self.db_path), [])
        self.assertEqual(attendance.get_attendance_shortages(db_path=self.db_path), [])
        self.assertIsNone(attendance.get_overall_attendance_average(db_path=self.db_path))

        metrics = reports.get_dashboard_metrics(db_path=self.db_path)
        self.assertEqual(metrics["total_students"], 0)
        self.assertIsNone(metrics["overall_academic_average"])
        self.assertIsNone(metrics["pass_percentage"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            reports.display_dashboard(db_path=self.db_path)
        self.assertIn("Total Registered Students  : 0", buf.getvalue())

    def test_12_invalid_menu_selection_handling(self) -> None:
        """Scenario 12: Invalid menu selections raise ValidationError and keep CLI loop running."""
        for bad_choice in ("", "0", "8", "abc"):
            with self.subTest(bad_choice=bad_choice):
                with self.assertRaises(ValidationError):
                    validate_menu_choice(bad_choice, ["1", "2", "3", "4", "5", "6", "7"])

        self.assertTrue(main.SystemSession.verify_credentials("admin", "admin123"))
        self.assertFalse(main.SystemSession.verify_credentials("admin", "wrong"))

    def test_13_restart_persistence_across_cli_sessions(self) -> None:
        """Scenario 13: Saved records remain available after restarting the CLI application."""
        runner = (
            f"import main; raise SystemExit(main.main({self.db_path!r}, log_path={self.log_path!r}))"
        )
        session1 = "\n".join([
            "admin", "admin123",
            "99",  # Invalid menu selection
            "1", "1",
            "STU501", "Neha Patel", "21", "F", "neha@example.com", "9876543210", "IT", "5", "2024-07-15",
            "7",
            "2", "1", "STU501", "Algorithms", "88", "6",
            "3", "1", "STU501", "2026-12-16", "8",
            "7",
        ]) + "\n"

        res1 = subprocess.run(
            [sys.executable, "-c", runner],
            input=session1,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("[Invalid Selection]", res1.stdout)
        self.assertIn("Student 'STU501 - Neha Patel' added successfully.", res1.stdout)

        # Launch a brand-new Python process against the same SQLite database file
        session2 = "\n".join([
            "admin", "admin123",
            "5", "1", "4",
            "7",
        ]) + "\n"
        res2 = subprocess.run(
            [sys.executable, "-c", runner],
            input=session2,
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("Total Registered Students  : 1", res2.stdout)
        self.assertIn("Overall Academic Average   : 88.00%", res2.stdout)
        self.assertIn("Overall Attendance Average : 100.00%", res2.stdout)

        info = get_database_info(self.db_path)
        self.assertTrue(info["foreign_keys_enabled"])
        self.assertEqual(info["tables"], ["academics", "attendance", "students"])

    def test_14_filter_and_sorting_reports(self) -> None:
        """Verify Module 4 filtering by branch/semester and sorting behaviors."""
        student.add_student(_make_student_payload("STU001", "Zoya Khan", "z@example.com", "CSE", 4), db_path=self.db_path)
        student.add_student(_make_student_payload("STU002", "Aarav Sharma", "a@example.com", "ECE", 6), db_path=self.db_path)
        student.add_student(_make_student_payload("STU003", "Meera Iyer", "m@example.com", "CSE", 6), db_path=self.db_path)

        academics.add_marks("STU001", "Python", 82, db_path=self.db_path)
        academics.add_marks("STU002", "Python", 91, db_path=self.db_path)
        # STU003 intentionally ungraded

        self.assertEqual(
            [s["student_id"] for s in reports.filter_students_by_branch("cse", db_path=self.db_path)],
            ["STU001", "STU003"],
        )
        self.assertEqual(
            [s["student_id"] for s in reports.filter_students_by_semester(6, db_path=self.db_path)],
            ["STU002", "STU003"],
        )
        self.assertEqual(
            [s["name"] for s in reports.sort_students_alphabetically(db_path=self.db_path)],
            ["Aarav Sharma", "Meera Iyer", "Zoya Khan"],
        )
        ranked = reports.sort_students_by_academic_percentage(descending=True, db_path=self.db_path)
        self.assertEqual([r["student_id"] for r in ranked], ["STU002", "STU001", "STU003"])
        self.assertIsNone(ranked[-1]["percentage"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
