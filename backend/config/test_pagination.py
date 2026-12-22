import pytest

from chat.models import ChatSession
from courses.models import Course, Enrollment
from documents.models import Document
from users.models import User


@pytest.mark.django_db
class TestStandardPagination:
    def test_users_list_is_paginated(self, api_client, admin_user):
        for i in range(5):
            User.objects.create_user(
                email=f"student{i}@test.edu",
                name=f"Student {i}",
                role=User.Role.STUDENT,
            )

        api_client.force_authenticate(user=admin_user)
        res = api_client.get("/api/users/?page_size=2")
        assert res.status_code == 200
        assert set(res.data.keys()) == {"count", "next", "previous", "results"}
        assert res.data["count"] == 6  # 5 students + admin_user
        assert len(res.data["results"]) == 2
        assert res.data["next"] is not None
        assert res.data["previous"] is None

        res_p2 = api_client.get("/api/users/?page=2&page_size=2")
        assert res_p2.status_code == 200
        assert len(res_p2.data["results"]) == 2
        assert res_p2.data["previous"] is not None

    def test_courses_list_is_paginated_for_all_roles(
        self, api_client, admin_user, teacher_user, student_user
    ):
        for i in range(5):
            course = Course.objects.create(code=f"CS20{i}", name=f"Course {i}")
            course.teachers.add(teacher_user)
            Enrollment.objects.create(student=student_user, course=course)

        for user in (admin_user, teacher_user, student_user):
            api_client.force_authenticate(user=user)
            res = api_client.get("/api/courses/?page_size=2")
            assert res.status_code == 200
            assert set(res.data.keys()) == {"count", "next", "previous", "results"}
            assert res.data["count"] == 5
            assert len(res.data["results"]) == 2

            res_p3 = api_client.get("/api/courses/?page=3&page_size=2")
            assert res_p3.status_code == 200
            assert len(res_p3.data["results"]) == 1
            assert res_p3.data["next"] is None

    def test_documents_list_is_paginated(self, api_client, admin_user, sample_course):
        for i in range(4):
            Document.objects.create(
                course=sample_course,
                title=f"doc_{i}.txt",
                file=f"documents/doc_{i}.txt",
                file_size=100,
                file_type=".txt",
                uploaded_by=admin_user,
                checksum=f"checksum_{i}",
            )

        api_client.force_authenticate(user=admin_user)
        res = api_client.get("/api/documents/?page_size=2")
        assert res.status_code == 200
        assert set(res.data.keys()) == {"count", "next", "previous", "results"}
        assert res.data["count"] == 4
        assert len(res.data["results"]) == 2
        assert res.data["next"] is not None

        res_p2 = api_client.get("/api/documents/?page=2&page_size=2")
        assert res_p2.status_code == 200
        assert len(res_p2.data["results"]) == 2
        assert res_p2.data["previous"] is not None
        assert res_p2.data["next"] is None

    def test_chat_sessions_list_is_paginated(self, api_client, admin_user, sample_course):
        for i in range(4):
            ChatSession.objects.create(
                user=admin_user,
                course=sample_course,
                title=f"Session {i}",
            )

        api_client.force_authenticate(user=admin_user)
        res = api_client.get("/api/chat/sessions/?page_size=2")
        assert res.status_code == 200
        assert set(res.data.keys()) == {"count", "next", "previous", "results"}
        assert res.data["count"] == 4
        assert len(res.data["results"]) == 2
        assert res.data["next"] is not None

        res_p2 = api_client.get("/api/chat/sessions/?page=2&page_size=2")
        assert res_p2.status_code == 200
        assert len(res_p2.data["results"]) == 2
        assert res_p2.data["previous"] is not None
        assert res_p2.data["next"] is None
