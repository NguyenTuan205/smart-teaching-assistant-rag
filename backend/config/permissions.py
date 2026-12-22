from rest_framework import permissions


class IsAdminOrTeacher(permissions.BasePermission):
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False

        user_role = getattr(request.user, "role", "STUDENT").upper()
        return user_role in ("ADMIN", "TEACHER")


class IsAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False

        user_role = getattr(request.user, "role", "STUDENT").upper()
        return user_role == "ADMIN"


def user_can_access_course(user, course) -> bool:
    """Return True if user is Admin, assigned Teacher, or enrolled Student of course."""
    if not (user and user.is_authenticated):
        return False
    if getattr(user, "is_admin", False):
        return True
    if getattr(user, "is_teacher", False):
        return course.teachers.filter(id=user.id).exists()
    return course.students.filter(id=user.id).exists()


def user_can_manage_course_documents(user, course) -> bool:
    """Return True if user is Admin or an assigned Teacher of course."""
    if not (user and user.is_authenticated):
        return False
    if getattr(user, "is_admin", False):
        return True
    if getattr(user, "is_teacher", False):
        return course.teachers.filter(id=user.id).exists()
    return False
