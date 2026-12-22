"""
Benchmark script for 1,000-row Bulk Import operations (Users, Courses, Course Assignments & Enrollments).

Usage (from repo root):
    .venv/Scripts/python.exe backend/scripts/benchmark_import.py
"""
import io
import os
import sys
import time
from pathlib import Path

import django
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings_test")
django.setup()

from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext

from courses.services import import_courses_from_excel, import_members_to_course
from users.services import import_users_from_excel


def _build_excel_buffer(rows: list[dict]) -> io.BytesIO:
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    return buf


def _measure(label: str, fn, excel_buf: io.BytesIO):
    with CaptureQueriesContext(connection) as ctx:
        start = time.perf_counter()
        result = fn(excel_buf)
        elapsed_ms = (time.perf_counter() - start) * 1000
    return {
        "label": label,
        "queries": len(ctx),
        "elapsed_ms": elapsed_ms,
        "created": result.get("created", 0),
        "updated": result.get("updated", 0),
        "skipped": result.get("skipped", 0),
    }


def main(row_count: int = 1000):
    call_command("migrate", verbosity=0)

    user_rows = [
        {
            "Name": f"User {i}",
            "Email": f"bench_user_{i}@test.edu",
            "Role": "TEACHER" if i < 20 else "STUDENT",
        }
        for i in range(row_count)
    ]
    course_rows = [{"Code": f"BENCH{i:04d}", "Name": f"Benchmark Course {i}"} for i in range(row_count)]
    enrollment_rows = [
        {
            "Email": f"bench_user_{i}@test.edu",
            "Course Code": f"BENCH{i % 20:04d}",
        }
        for i in range(row_count)
    ]

    results = [
        _measure(f"Bulk Import Users ({row_count} rows)", import_users_from_excel, _build_excel_buffer(user_rows)),
        _measure(f"Bulk Import Courses ({row_count} rows)", import_courses_from_excel, _build_excel_buffer(course_rows)),
        _measure(
            f"Bulk Import Enrollments & Assignments ({row_count} rows)",
            import_members_to_course,
            _build_excel_buffer(enrollment_rows),
        ),
    ]

    print("\n| Operation | SQL Queries | Time (ms) | Created | Updated | Skipped |")
    print("|---|---:|---:|---:|---:|---:|")
    for r in results:
        print(
            f"| {r['label']} | {r['queries']} | {r['elapsed_ms']:.1f} | "
            f"{r['created']} | {r['updated']} | {r['skipped']} |"
        )


if __name__ == "__main__":
    main()
