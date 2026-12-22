import io

import pandas as pd
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from courses.models import Course, Enrollment
from documents.models import Document
from users.models import User


def _make_excel_upload(rows: list[dict], filename: str = "import.xlsx") -> SimpleUploadedFile:
    buf = io.BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
    buf.seek(0)
    return SimpleUploadedFile(
        filename,
        buf.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@pytest.mark.django_db
class TestUnifiedBulkImport:
    def test_bulk_import_users_500_rows_under_10_queries_and_invariants(
        self, api_client, admin_user, django_assert_max_num_queries
    ):
        rows = [
            {
                "Name": f"User {i}",
                "Email": f"bulk_user_{i}@test.edu",
                "Role": "ADMIN" if i == 0 else ("TEACHER" if i % 50 == 0 else "STUDENT"),
            }
            for i in range(500)
        ]
        excel = _make_excel_upload(rows, "users_500.xlsx")

        api_client.force_authenticate(user=admin_user)
        with django_assert_max_num_queries(9):
            res = api_client.post("/api/users/import-excel/", {"file": excel}, format="multipart")

        assert res.status_code == 200
        assert res.data["created"] == 500
        assert res.data["updated"] == 0
        assert res.data["skipped"] == 0
        assert res.data["errors"] == []

        new_admin = User.objects.get(email="bulk_user_0@test.edu")
        assert new_admin.is_staff is True
        assert new_admin.user_code.startswith("AD")
        assert not new_admin.has_usable_password()

        new_student = User.objects.get(email="bulk_user_1@test.edu")
        assert new_student.is_staff is False
        assert new_student.user_code.startswith("SV")
        assert not new_student.has_usable_password()

    def test_bulk_import_users_upsert_and_partial_success(self, api_client, admin_user):
        existing = User.objects.create_user(
            email="existing@test.edu",
            name="Old Name",
            role=User.Role.STUDENT,
        )
        rows = [
            {"Name": "Updated Name", "Email": "existing@test.edu", "Role": "ADMIN"},
            {"Name": "Brand New", "Email": "brandnew@test.edu", "Role": "TEACHER"},
            {"Name": "Bad Email", "Email": "not-an-email", "Role": "STUDENT"},
            {"Name": "Bad Role", "Email": "badrole@test.edu", "Role": "SUPER_HACKER"},
            {"Name": "Dup In File", "Email": "brandnew@test.edu", "Role": "STUDENT"},
        ]
        excel = _make_excel_upload(rows, "users_partial.xlsx")

        api_client.force_authenticate(user=admin_user)
        res = api_client.post("/api/users/import-excel/", {"file": excel}, format="multipart")

        assert res.status_code == 200
        assert res.data["created"] == 1
        assert res.data["updated"] == 1
        assert res.data["skipped"] == 3
        assert len(res.data["errors"]) == 3
        assert all("row" in err and "reason" in err for err in res.data["errors"])

        existing.refresh_from_db()
        assert existing.name == "Updated Name"
        assert existing.role == User.Role.ADMIN
        assert existing.is_staff is True

        created_user = User.objects.get(email="brandnew@test.edu")
        assert created_user.role == User.Role.TEACHER
        assert created_user.user_code.startswith("GV")

    def test_bulk_import_preserves_superuser_admin_invariant(self, api_client, admin_user):
        superuser = User.objects.create_superuser(
            email="root@test.edu",
            password="secret",
            name="Root",
        )
        excel = _make_excel_upload(
            [{"Name": "Root Renamed", "Email": "root@test.edu", "Role": "STUDENT"}],
            "superuser.xlsx",
        )
        api_client.force_authenticate(user=admin_user)
        res = api_client.post("/api/users/import-excel/", {"file": excel}, format="multipart")
        assert res.status_code == 200
        superuser.refresh_from_db()
        assert superuser.name == "Root Renamed"
        assert superuser.role == User.Role.ADMIN
        assert superuser.is_staff is True

    def test_bulk_import_courses_500_rows_and_both_endpoints_unified(
        self, api_client, admin_user, django_assert_max_num_queries
    ):
        Course.objects.create(code="CS000", name="Old Intro")
        rows = [{"Code": f"CS{i:03d}", "Name": f"Course {i}"} for i in range(500)]
        excel = _make_excel_upload(rows, "courses_500.xlsx")

        api_client.force_authenticate(user=admin_user)
        with django_assert_max_num_queries(9):
            res = api_client.post("/api/users/import-courses/", {"file": excel}, format="multipart")

        assert res.status_code == 200
        assert res.data["created"] == 499
        assert res.data["updated"] == 1
        assert Course.objects.get(code="CS000").name == "Course 0"

        # Second endpoint uses the exact same unified upsert + partial-success service
        rows_v2 = [
            {"Code": "CS000", "Name": "Updated Via Courses URL"},
            {"Code": "", "Name": "Missing Code"},
        ]
        excel_v2 = _make_excel_upload(rows_v2, "courses_v2.xlsx")
        res_v2 = api_client.post("/api/courses/import/", {"file": excel_v2}, format="multipart")
        assert res_v2.status_code == 200
        assert res_v2.data["updated"] == 1
        assert res_v2.data["skipped"] == 1
        assert len(res_v2.data["errors"]) == 1
        assert Course.objects.get(code="CS000").name == "Updated Via Courses URL"

    def test_bulk_import_enrollments_and_assignments_500_rows_under_10_queries(
        self, api_client, admin_user, django_assert_max_num_queries
    ):
        course = Course.objects.create(code="BULK101", name="Bulk Course")
        teachers = [
            User(email=f"t{i}@test.edu", name=f"T{i}", role=User.Role.TEACHER)
            for i in range(5)
        ]
        students = [
            User(email=f"s{i}@test.edu", name=f"S{i}", role=User.Role.STUDENT)
            for i in range(495)
        ]
        User.objects.bulk_create(teachers + students)

        rows = [
            {"Email": f"t{i}@test.edu", "Course Code": "BULK101"} for i in range(5)
        ] + [
            {"Email": f"s{i}@test.edu", "Course Code": "BULK101"} for i in range(495)
        ]
        excel = _make_excel_upload(rows, "enrollments_500.xlsx")

        api_client.force_authenticate(user=admin_user)
        with django_assert_max_num_queries(9):
            res = api_client.post("/api/users/import-members/", {"file": excel}, format="multipart")

        assert res.status_code == 200
        assert res.data["created"] == 500
        assert res.data["skipped"] == 0
        assert course.teachers.count() == 5
        assert Enrollment.objects.filter(course=course).count() == 495

        # Partial errors via /api/courses/import/members/
        bad_rows = [
            {"Email": admin_user.email, "Course Code": "BULK101"},
            {"Email": "ghost@test.edu", "Course Code": "BULK101"},
            {"Email": "s0@test.edu", "Course Code": "NO_SUCH_COURSE"},
            {"Email": "s0@test.edu", "Course Code": "BULK101"},  # already enrolled
        ]
        excel_bad = _make_excel_upload(bad_rows, "enrollments_bad.xlsx")
        res_bad = api_client.post(
            "/api/courses/import/members/", {"file": excel_bad}, format="multipart"
        )
        assert res_bad.status_code == 200
        assert res_bad.data["created"] == 0
        assert res_bad.data["skipped"] == 4
        assert len(res_bad.data["errors"]) == 4

    def test_document_list_uses_select_related_without_n_plus_1(
        self, api_client, admin_user, sample_course, django_assert_max_num_queries
    ):
        for i in range(5):
            Document.objects.create(
                course=sample_course,
                title=f"doc_{i}.txt",
                file=f"documents/doc_{i}.txt",
                file_size=100,
                file_type=".txt",
                uploaded_by=admin_user,
                checksum=f"hash_{i}",
            )

        api_client.force_authenticate(user=admin_user)
        with django_assert_max_num_queries(2):
            res = api_client.get("/api/documents/")

        assert res.status_code == 200
        assert res.data["count"] == 5
