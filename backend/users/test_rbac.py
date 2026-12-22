from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from courses.models import Enrollment
from documents.models import Document
from users.models import User


@pytest.fixture
def other_teacher(db):
    return User.objects.create_user(
        email="other_teacher@test.edu",
        name="Other Teacher",
        role=User.Role.TEACHER,
    )


@pytest.fixture
def other_student(db):
    return User.objects.create_user(
        email="other_student@test.edu",
        name="Other Student",
        role=User.Role.STUDENT,
    )


@pytest.fixture
def enrolled_student(db, student_user, sample_course):
    Enrollment.objects.create(student=student_user, course=sample_course)
    return student_user


@pytest.mark.django_db
class TestDefaultAuthenticationAndPermissions:
    def test_unauthenticated_requests_rejected_on_protected_endpoints(
        self, api_client, sample_course, student_user
    ):
        for url in (
            "/api/users/",
            f"/api/users/{student_user.id}/",
            f"/api/users/{student_user.id}/courses/",
            "/api/courses/",
            f"/api/courses/{sample_course.id}/",
            "/api/documents/",
            "/api/chat/sessions/",
        ):
            res = api_client.get(url)
            assert res.status_code == 401, f"Expected 401 for {url}, got {res.status_code}"

    def test_google_login_remains_public(self, api_client):
        res = api_client.post("/api/users/auth/google/", data={})
        assert res.status_code == 400


@pytest.mark.django_db
class TestUsersRBAC:
    def test_student_cannot_list_all_users(self, api_client, student_user):
        api_client.force_authenticate(user=student_user)
        res = api_client.get("/api/users/")
        assert res.status_code == 403

    def test_admin_and_teacher_can_list_users(self, api_client, admin_user, teacher_user):
        api_client.force_authenticate(user=admin_user)
        assert api_client.get("/api/users/").status_code == 200

        api_client.force_authenticate(user=teacher_user)
        assert api_client.get("/api/users/").status_code == 200

    def test_user_detail_restricted_to_admin_or_self(
        self, api_client, admin_user, teacher_user, student_user, other_student
    ):
        api_client.force_authenticate(user=student_user)
        assert api_client.get(f"/api/users/{student_user.id}/").status_code == 200
        assert api_client.get(f"/api/users/{other_student.id}/").status_code == 403
        # Non-existent user ID must also return 403 (no existence leak)
        assert api_client.get("/api/users/999999/").status_code == 403

        api_client.force_authenticate(user=teacher_user)
        assert api_client.get(f"/api/users/{other_student.id}/").status_code == 403

        api_client.force_authenticate(user=admin_user)
        assert api_client.get(f"/api/users/{other_student.id}/").status_code == 200

    def test_user_courses_restricted_to_admin_or_self(
        self, api_client, admin_user, teacher_user, student_user, other_student
    ):
        api_client.force_authenticate(user=student_user)
        assert api_client.get(f"/api/users/{student_user.id}/courses/").status_code == 200
        assert api_client.get(f"/api/users/{other_student.id}/courses/").status_code == 403
        assert api_client.get("/api/users/999999/courses/").status_code == 403

        api_client.force_authenticate(user=teacher_user)
        assert api_client.get(f"/api/users/{other_student.id}/courses/").status_code == 403

        api_client.force_authenticate(user=admin_user)
        assert api_client.get(f"/api/users/{other_student.id}/courses/").status_code == 200


@pytest.mark.django_db
class TestCoursesRBACAndCleanup:
    def test_course_detail_object_level_rbac(
        self,
        api_client,
        admin_user,
        teacher_user,
        other_teacher,
        enrolled_student,
        other_student,
        sample_course,
    ):
        url = f"/api/courses/{sample_course.id}/"

        # Allowed: Admin, assigned Teacher, enrolled Student
        for user in (admin_user, teacher_user, enrolled_student):
            api_client.force_authenticate(user=user)
            assert api_client.get(url).status_code == 200

        # Forbidden: unassigned Teacher, unenrolled Student
        for user in (other_teacher, other_student):
            api_client.force_authenticate(user=user)
            assert api_client.get(url).status_code == 403

    def test_teacher_courses_restricted_to_admin_or_self(
        self, api_client, admin_user, teacher_user, other_teacher, student_user
    ):
        url = f"/api/courses/teachers/{teacher_user.id}/"

        for user in (admin_user, teacher_user):
            api_client.force_authenticate(user=user)
            assert api_client.get(url).status_code == 200

        for user in (other_teacher, student_user):
            api_client.force_authenticate(user=user)
            assert api_client.get(url).status_code == 403

    def test_unused_course_views_are_removed(self):
        from courses import views as course_views

        for removed_view in ("CourseStudentView", "StudentGradeView", "StudentCoursesView"):
            assert not hasattr(course_views, removed_view)


@pytest.mark.django_db
class TestDocumentsRBACAndSerializer:
    def test_student_forbidden_from_documents_list_and_upload(
        self, api_client, student_user, sample_course
    ):
        api_client.force_authenticate(user=student_user)
        assert api_client.get("/api/documents/").status_code == 403

        dummy_file = SimpleUploadedFile("notes.txt", b"hello world", content_type="text/plain")
        res = api_client.post(
            "/api/documents/",
            data={"course_id": sample_course.id, "file": dummy_file},
            format="multipart",
        )
        assert res.status_code == 403

    def test_teacher_cannot_upload_to_unassigned_course(
        self, api_client, other_teacher, sample_course
    ):
        api_client.force_authenticate(user=other_teacher)
        dummy_file = SimpleUploadedFile("notes.txt", b"hello world", content_type="text/plain")
        res = api_client.post(
            "/api/documents/",
            data={"course_id": sample_course.id, "file": dummy_file},
            format="multipart",
        )
        assert res.status_code == 403

    def test_assigned_teacher_can_upload_and_uploader_name_is_populated(
        self, api_client, teacher_user, sample_course, tmp_path, settings
    ):
        settings.MEDIA_ROOT = str(tmp_path)
        api_client.force_authenticate(user=teacher_user)
        dummy_file = SimpleUploadedFile("syllabus.txt", b"week 1 intro", content_type="text/plain")

        with patch("documents.services.threading.Thread") as mock_thread:
            res = api_client.post(
                "/api/documents/",
                data={"course_id": sample_course.id, "file": dummy_file},
                format="multipart",
            )

        assert res.status_code == 201
        mock_thread.assert_called_once()
        assert res.data["data"]["uploader_name"] == teacher_user.name

    def test_admin_can_upload_to_any_course(
        self, api_client, admin_user, sample_course, tmp_path, settings
    ):
        settings.MEDIA_ROOT = str(tmp_path)
        api_client.force_authenticate(user=admin_user)
        dummy_file = SimpleUploadedFile("admin_doc.txt", b"admin content", content_type="text/plain")

        with patch("documents.services.threading.Thread") as mock_thread:
            res = api_client.post(
                "/api/documents/",
                data={"course_id": sample_course.id, "file": dummy_file},
                format="multipart",
            )

        assert res.status_code == 201
        mock_thread.assert_called_once()
        assert res.data["data"]["uploader_name"] == admin_user.name

    def test_document_uploader_name_falls_back_to_email_when_name_blank(
        self, api_client, admin_user, sample_course, tmp_path, settings
    ):
        settings.MEDIA_ROOT = str(tmp_path)
        nameless_teacher = User.objects.create_user(
            email="noname@test.edu",
            name="   ",
            role=User.Role.TEACHER,
        )
        Document.objects.create(
            course=sample_course,
            title="doc.txt",
            file="documents/doc.txt",
            file_size=10,
            file_type=".txt",
            uploaded_by=nameless_teacher,
            checksum="abc123",
        )
        api_client.force_authenticate(user=admin_user)
        res = api_client.get("/api/documents/")
        assert res.status_code == 200
        items = res.data if isinstance(res.data, list) else res.data["results"]
        assert items[0]["uploader_name"] == "noname@test.edu"


@pytest.mark.django_db
class TestChatRBAC:
    def test_unenrolled_student_and_unassigned_teacher_cannot_send_chat(
        self, api_client, other_student, other_teacher, sample_course
    ):
        for user in (other_student, other_teacher):
            api_client.force_authenticate(user=user)
            res = api_client.post(
                "/api/chat/send/",
                data={"course_id": sample_course.id, "message": "Hello"},
                format="json",
            )
            assert res.status_code == 403

    def test_enrolled_student_assigned_teacher_and_admin_can_send_chat(
        self, api_client, admin_user, teacher_user, enrolled_student, sample_course
    ):
        def fake_stream(*args, **kwargs):
            yield "Hi there"

        with patch("chat.services.generate_chat_response", side_effect=fake_stream):
            for user in (admin_user, teacher_user, enrolled_student):
                api_client.force_authenticate(user=user)
                res = api_client.post(
                    "/api/chat/send/",
                    data={"course_id": sample_course.id, "message": "Hello"},
                    format="json",
                )
                assert res.status_code == 200
                body = b"".join(res.streaming_content).decode("utf-8")
                assert "Hi there" in body
