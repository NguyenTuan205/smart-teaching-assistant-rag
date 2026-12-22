from rest_framework import permissions


class IsAdminOrTeacher(permissions.BasePermission):
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return bool(getattr(request.user, "is_admin", False) or getattr(request.user, "is_teacher", False))


class IsAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        return bool(getattr(request.user, "is_admin", False))


def user_can_manage_course_documents(user, course) -> bool:
    """Return True if user is Admin or an assigned Teacher of course."""
    if not (user and user.is_authenticated):
        return False
    if getattr(user, "is_admin", False):
        return True
    if getattr(user, "is_teacher", False):
        return course.teachers.filter(id=user.id).exists()
    return False


def user_can_access_course(user, course) -> bool:
    """Return True if user is Admin, assigned Teacher, or enrolled Student of course."""
    if user_can_manage_course_documents(user, course):
        return True
    if not (user and user.is_authenticated):
        return False
    return course.students.filter(id=user.id).exists()
