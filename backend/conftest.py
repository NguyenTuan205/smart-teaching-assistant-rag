import pytest
from rest_framework.test import APIClient

from courses.models import Course
from users.models import User


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def admin_user(db):
    user = User.objects.create_user(
        email="admin@test.edu",
        name="Admin User",
        role=User.Role.ADMIN,
    )
    return user


@pytest.fixture
def teacher_user(db):
    user = User.objects.create_user(
        email="teacher@test.edu",
        name="Teacher User",
        role=User.Role.TEACHER,
    )
    return user


@pytest.fixture
def student_user(db):
    user = User.objects.create_user(
        email="student@test.edu",
        name="Student User",
        role=User.Role.STUDENT,
    )
    return user


@pytest.fixture
def sample_course(db, teacher_user):
    course = Course.objects.create(code="CS101", name="Intro to CS")
    course.teachers.add(teacher_user)
    return course
