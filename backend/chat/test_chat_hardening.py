from unittest.mock import MagicMock, patch

import pytest

from chat.models import ChatMessage, ChatSession
from courses.models import Course, Enrollment


@pytest.fixture
def enrolled_student(db, student_user, sample_course):
    Enrollment.objects.create(student=student_user, course=sample_course)
    return student_user


@pytest.fixture
def second_course(db, teacher_user, student_user):
    course = Course.objects.create(code="CS102", name="Data Structures")
    course.teachers.add(teacher_user)
    Enrollment.objects.create(student=student_user, course=course)
    return course


@pytest.mark.django_db
class TestChatBugFixesAndHardening:
    def test_multi_turn_history_preserves_user_and_ai_roles(
        self, api_client, enrolled_student, sample_course
    ):
        session = ChatSession.objects.create(
            user=enrolled_student, course=sample_course, title="Multi-turn"
        )
        ChatMessage.objects.create(session=session, sender_role="user", content="Q1")
        ChatMessage.objects.create(session=session, sender_role="ai", content="A1")

        captured = {}

        def fake_generate(user_message, raw_chat_history, course_id=None, model_name=None):
            captured["history"] = raw_chat_history
            yield "A2"

        api_client.force_authenticate(user=enrolled_student)
        with patch("chat.services.generate_chat_response", side_effect=fake_generate):
            res = api_client.post(
                "/api/chat/send/",
                data={
                    "course_id": sample_course.id,
                    "session_id": session.id,
                    "message": "Q2",
                },
                format="json",
            )
            assert res.status_code == 200
            list(res.streaming_content)

        assert captured["history"] == [
            {"role": "user", "content": "Q1"},
            {"role": "ai", "content": "A1"},
        ]

    def test_new_session_creation_uses_resolved_session_and_saves_messages(
        self, api_client, enrolled_student, sample_course
    ):
        captured = {}

        def fake_generate(user_message, raw_chat_history, course_id=None, model_name=None):
            captured["history"] = raw_chat_history
            captured["model_name"] = model_name
            yield "Welcome answer"

        api_client.force_authenticate(user=enrolled_student)
        with patch("chat.services.generate_chat_response", side_effect=fake_generate):
            res = api_client.post(
                "/api/chat/send/",
                data={"course_id": sample_course.id, "message": "First question"},
                format="json",
            )
            assert res.status_code == 200
            list(res.streaming_content)

        session_id = int(res["X-Chat-Session-Id"])
        assert captured["history"] == []
        saved_roles = list(
            ChatMessage.objects.filter(session_id=session_id)
            .order_by("id")
            .values_list("sender_role", flat=True)
        )
        assert saved_roles == ["user", "ai"]

    def test_invalid_course_returns_400_without_unpack_crash(
        self, api_client, admin_user
    ):
        api_client.force_authenticate(user=admin_user)
        res = api_client.post(
            "/api/chat/send/",
            data={"course_id": 999999, "message": "Hello"},
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["success"] is False

    def test_invalid_session_returns_400_without_unpack_crash(
        self, api_client, enrolled_student, sample_course
    ):
        api_client.force_authenticate(user=enrolled_student)
        res = api_client.post(
            "/api/chat/send/",
            data={
                "course_id": sample_course.id,
                "session_id": 999999,
                "message": "Hello",
            },
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["success"] is False

    def test_cross_course_session_posting_is_rejected(
        self, api_client, enrolled_student, sample_course, second_course
    ):
        session = ChatSession.objects.create(
            user=enrolled_student, course=sample_course, title="CS101 Session"
        )
        api_client.force_authenticate(user=enrolled_student)
        res = api_client.post(
            "/api/chat/send/",
            data={
                "course_id": second_course.id,
                "session_id": session.id,
                "message": "Trying to post to wrong course",
            },
            format="json",
        )
        assert res.status_code == 400
        assert res.json()["success"] is False

    def test_unapproved_gemini_model_rejected_with_400(
        self, api_client, enrolled_student, sample_course, settings
    ):
        api_client.force_authenticate(user=enrolled_student)
        res = api_client.post(
            "/api/chat/send/",
            data={
                "course_id": sample_course.id,
                "message": "Hello",
                "model_name": "gemini-ultra-expensive-999",
            },
            format="json",
        )
        assert res.status_code == 400

        # Customizing ALLOWED_GEMINI_MODELS updates both validation and omitted default
        settings.ALLOWED_GEMINI_MODELS = ("gemini-3-flash-preview",)
        res_rejected = api_client.post(
            "/api/chat/send/",
            data={
                "course_id": sample_course.id,
                "message": "Hello",
                "model_name": "gemini-2.5-flash",
            },
            format="json",
        )
        assert res_rejected.status_code == 400

        captured = {}

        def fake_generate(user_message, raw_chat_history, course_id=None, model_name=None):
            captured["model_name"] = model_name
            yield "OK"

        with patch("chat.services.generate_chat_response", side_effect=fake_generate):
            res_default = api_client.post(
                "/api/chat/send/",
                data={"course_id": sample_course.id, "message": "Hello"},
                format="json",
            )
            assert res_default.status_code == 200
            list(res_default.streaming_content)

        assert captured["model_name"] == "gemini-3-flash-preview"

    def test_cursor_pagination_before_returns_strictly_older_messages(
        self, api_client, enrolled_student, sample_course
    ):
        session = ChatSession.objects.create(
            user=enrolled_student, course=sample_course, title="Long chat"
        )
        msgs = [
            ChatMessage.objects.create(
                session=session,
                sender_role="user" if i % 2 == 0 else "ai",
                content=f"msg-{i}",
            )
            for i in range(5)
        ]

        api_client.force_authenticate(user=enrolled_student)
        cutoff_id = msgs[3].id
        res = api_client.get(f"/api/chat/sessions/{session.id}/?before={cutoff_id}")
        assert res.status_code == 200
        returned_ids = [m["id"] for m in res.data]
        assert returned_ids == [msgs[2].id, msgs[1].id, msgs[0].id]

        res_zero = api_client.get(f"/api/chat/sessions/{session.id}/?before=0")
        assert res_zero.status_code == 200
        assert res_zero.data == []

    def test_chat_session_list_omits_messages_and_includes_course_name(
        self, api_client, enrolled_student, sample_course, django_assert_max_num_queries
    ):
        for i in range(3):
            s = ChatSession.objects.create(
                user=enrolled_student, course=sample_course, title=f"Session {i}"
            )
            ChatMessage.objects.create(session=s, sender_role="user", content="hello")

        api_client.force_authenticate(user=enrolled_student)
        # Count query + select_related session query (no N+1 per session)
        with django_assert_max_num_queries(2):
            res = api_client.get("/api/chat/sessions/")

        assert res.status_code == 200
        results = res.data["results"]
        assert len(results) == 3
        for item in results:
            assert "messages" not in item
            assert item["course_name"] == sample_course.name
            assert {"id", "course", "course_name", "title", "created_at"} <= set(item.keys())

    def test_generate_chat_response_does_not_sleep_on_hot_path(self):
        from chat.services import generate_chat_response

        fake_doc = MagicMock()
        fake_doc.page_content = "Sample lecture content"
        fake_doc.metadata = {"title": "Lecture 1", "page": 1, "chunk_index": 0}

        fake_retriever = MagicMock()
        fake_retriever.invoke.return_value = [fake_doc]

        fake_rewritten = MagicMock()
        fake_rewritten.content = "Rewritten standalone question"

        fake_qa_chain = MagicMock()
        fake_qa_chain.stream.return_value = ["Answer ", "chunk"]

        with (
            patch("chat.services.get_retriever", return_value=fake_retriever),
            patch("chat.services.ChatGoogleGenerativeAI"),
            patch("chat.services.safe_invoke", return_value=fake_rewritten),
            patch("chat.services.create_stuff_documents_chain", return_value=fake_qa_chain),
            patch("chat.services.time.sleep") as mock_sleep,
        ):
            chunks = list(
                generate_chat_response(
                    user_message="Tell me more",
                    raw_chat_history=[
                        {"role": "user", "content": "What is BFS?"},
                        {"role": "ai", "content": "Breadth-first search."},
                    ],
                    course_id=1,
                    model_name="gemini-2.5-flash",
                )
            )

        mock_sleep.assert_not_called()
        assert any("Answer " in c for c in chunks)
