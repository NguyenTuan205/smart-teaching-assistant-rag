from django.db import transaction

from config.excel import clean_cell, read_excel_dataframe
from .models import Course, Enrollment, User

def get_all_courses():
    return Course.objects.all()

def create_course(data: dict) -> dict:
    code = data.get('code')
    name = data.get('name')

    if Course.objects.filter(code=code).exists():
        return {
            "success": False,
            "message": f"Mã môn học '{code}' đã tồn tại.",
            "data": None
        }

    try:
        course = Course.objects.create(code=code, name=name)
        return {
            "success": True,
            "message": "Tạo môn học thành công.",
            "data": course
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Có lỗi xảy ra: {str(e)}",
            "data": None
        }

def get_course_detail(course_id: int) -> Course:
    return Course.objects.prefetch_related('teachers', 'enrollment_set__student').filter(id=course_id).first()

def update_course(course_id: int, data: dict) -> dict:
    course = get_course_detail(course_id)
    if not course:
        return {
            "success": False,
            "message": "Môn học không tồn tại.",
            "data": None
        }
    
    new_code = data.get('code')
    if new_code and new_code != course.code:
        if Course.objects.filter(code=new_code).exists():
            return {
                "success": False,
                "message": f"Mã môn học '{new_code}' đã bị trùng với môn khác.",
                "data": None
            }
        course.code = new_code
        
    if 'name' in data:
        course.name = data['name']
    
    course.save()
    return {
        "success": True,
        "message": "Cập nhật thông tin môn học thành công.",
        "data": course
    }

def delete_course(course_id: int) -> dict:
    course = get_course_detail(course_id)
    if not course:
        return {
                "success": False,
                "message": "Môn học không tồn tại hoặc đã bị xóa.",
                "data": None
            }
        
    course_title = course.name
    course.delete()
    return {
            "success": True,
            "message": f"Đã xóa tài liệu {course_title} thành công.",
            "data": None
        }

def add_student_to_course(course_id: int, student_id: int) -> dict:
    course = Course.objects.filter(id=course_id).first()
    student = User.objects.filter(id=student_id).first()

    if not course:
        return {"success": False, "message": "Môn học không tồn tại", "data": None}
    if not student:
        return {"success": False, "message": "Sinh viên không tồn tại", "data": None}
    
    if student.role != User.Role.STUDENT:
        return {
            "success": False,
            "message": "User này không phải là sinh viên",
            "data": None
        }
    
    enrollment, created = Enrollment.objects.get_or_create(
        course=course, 
        student=student
    )
    
    message = "Đăng ký môn cho sinh viên thành công." if created else "Sinh viên này đã đăng ký môn học từ trước."
    return {
        "success": True,
        "message": message,
        "data": enrollment
    }

def remove_student_from_course(course_id: int, student_id: int):
    deleted_count, _ = Enrollment.objects.filter(course_id=course_id, student_id=student_id).delete()
    if deleted_count > 0:
        return {"success": True, "message": "Đã xóa sinh viên khỏi môn học.", "data": None}
    return {"success": False, "message": "Sinh viên chưa đăng ký môn này.", "data": None}

def add_teacher_to_course(course_id: int, teacher_id: int) -> dict:
    course = Course.objects.filter(id=course_id).first()
    teacher = User.objects.filter(id=teacher_id).first()

    if not course:
        return {"success": False, "message": "Môn học không tồn tại", "data": None}
    
    if not teacher:
         return {"success": False, "message": "User không tồn tại", "data": None}
         
    if not teacher.is_teacher:
        return {"success": False, "message": "User này không phải là giáo viên", "data": None}
         
    course.teachers.add(teacher)
    
    return {
        "success": True,
        "message": f"Đã thêm giáo viên {teacher.email} vào môn học.",
        "data": course
    }
    
def remove_teacher_from_course(course_id: int, teacher_id: int) -> dict:
    course = Course.objects.filter(id=course_id).first()
    teacher = User.objects.filter(id=teacher_id).first()

    if not course:
        return {"success": False, "message": "Môn học không tồn tại.", "data": None}
    
    if not teacher:
        return {"success": False, "message": "User không tồn tại.", "data": None}

    if not course.teachers.filter(id=teacher_id).exists():
        return {
            "success": False, 
            "message": "Giáo viên này hiện không dạy môn học này.", 
            "data": None
        }

    course.teachers.remove(teacher)
    
    return {
        "success": True,
        "message": f"Đã xóa giáo viên {teacher.email} khỏi môn học.",
        "data": None
    }
    
def get_courses_by_teacher(teacher_id: int):
    return Course.objects.filter(teachers__id=teacher_id)

def get_courses_by_student(student_id: int):
    return Enrollment.objects.filter(student_id=student_id).select_related('course')

def update_student_grade(course_id: int, student_id: int, grade: float) -> dict:
    enrollment = Enrollment.objects.filter(course_id=course_id, student_id=student_id).first()
    
    if enrollment:
        enrollment.grade = grade
        enrollment.save()
        return {
            "success": True,
            "message": "Cập nhật điểm cho sinh viên thành công.",
            "data": enrollment
        }
        
    return {
        "success": False,
        "message": "Không tìm thấy thông tin đăng ký của sinh viên trong môn học này.",
        "data": None
    }

def import_courses_from_excel(file) -> dict:
    df, err = read_excel_dataframe(file, required_columns=("code", "name"))
    if err:
        return {
            "success": False,
            "message": err,
            "error": err,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "errors": [],
        }

    valid_rows = []
    seen_codes = set()
    errors = []

    for index, row in df.iterrows():
        row_number = index + 2
        code = clean_cell(row.get("code"))
        name = clean_cell(row.get("name"))

        if not code:
            errors.append({"row": row_number, "reason": "Thiếu mã khóa học (code)."})
            continue
        if not name:
            errors.append({"row": row_number, "reason": "Thiếu tên khóa học (name)."})
            continue
        if code in seen_codes:
            errors.append({"row": row_number, "reason": f"Mã khóa học '{code}' bị trùng trong file."})
            continue

        seen_codes.add(code)
        valid_rows.append({"code": code, "name": name})

    if not valid_rows:
        return {
            "success": True,
            "message": f"Import hoàn tất: tạo mới 0, cập nhật 0, bỏ qua {len(errors)}.",
            "created": 0,
            "updated": 0,
            "skipped": len(errors),
            "errors": errors,
        }

    existing_by_code = {c.code: c for c in Course.objects.filter(code__in=seen_codes)}
    to_create = []
    to_update = []

    for row in valid_rows:
        existing = existing_by_code.get(row["code"])
        if existing is None:
            to_create.append(Course(code=row["code"], name=row["name"]))
        else:
            existing.name = row["name"]
            to_update.append(existing)

    with transaction.atomic():
        if to_create:
            Course.objects.bulk_create(to_create, batch_size=500)
        if to_update:
            Course.objects.bulk_update(to_update, fields=["name"], batch_size=500)

    created_count = len(to_create)
    updated_count = len(to_update)
    skipped_count = len(errors)
    return {
        "success": True,
        "message": (
            f"Import hoàn tất: tạo mới {created_count}, "
            f"cập nhật {updated_count}, bỏ qua {skipped_count}."
        ),
        "created": created_count,
        "updated": updated_count,
        "skipped": skipped_count,
        "errors": errors,
    }


def import_members_to_course(file) -> dict:
    df, err = read_excel_dataframe(
        file,
        required_columns=("email", "course_code"),
        normalize_spaces=True,
    )
    if err:
        return {
            "success": False,
            "message": err,
            "error": err,
            "created": 0,
            "updated": 0,
            "skipped": 0,
            "errors": [],
        }

    parsed_rows = []
    seen_pairs = set()
    emails = set()
    codes = set()
    errors = []

    for index, row in df.iterrows():
        row_number = index + 2
        email = clean_cell(row.get("email")).lower()
        code = clean_cell(row.get("course_code"))

        if not email:
            errors.append({"row": row_number, "reason": "Thiếu email."})
            continue
        if not code:
            errors.append({"row": row_number, "reason": "Thiếu mã khóa học (course_code)."})
            continue

        pair = (email, code)
        if pair in seen_pairs:
            errors.append(
                {"row": row_number, "reason": f"Cặp ({email}, {code}) bị trùng trong file."}
            )
            continue

        seen_pairs.add(pair)
        emails.add(email)
        codes.add(code)
        parsed_rows.append((row_number, email, code))

    if not parsed_rows:
        return {
            "success": True,
            "message": f"Import hoàn tất: phân công 0, bỏ qua {len(errors)}.",
            "created": 0,
            "updated": 0,
            "skipped": len(errors),
            "errors": errors,
        }

    users_by_email = {u.email.lower(): u for u in User.objects.filter(email__in=emails)}
    courses_by_code = {c.code: c for c in Course.objects.filter(code__in=codes)}

    student_pairs = []
    teacher_pairs = []

    for row_number, email, code in parsed_rows:
        user = users_by_email.get(email)
        if not user:
            errors.append({"row": row_number, "reason": f"Không tìm thấy User '{email}'."})
            continue
        course = courses_by_code.get(code)
        if not course:
            errors.append({"row": row_number, "reason": f"Không tìm thấy Course '{code}'."})
            continue

        if user.is_student:
            student_pairs.append((row_number, user, course))
        elif user.is_teacher:
            teacher_pairs.append((row_number, user, course))
        else:
            errors.append(
                {"row": row_number, "reason": f"'{email}' là Admin, không thể thêm vào Course."}
            )

    new_enrollments = []
    if student_pairs:
        student_ids = {u.id for _, u, _ in student_pairs}
        course_ids = {c.id for _, _, c in student_pairs}
        existing_enrollments = set(
            Enrollment.objects.filter(
                student_id__in=student_ids,
                course_id__in=course_ids,
            ).values_list("student_id", "course_id")
        )
        for row_number, user, course in student_pairs:
            if (user.id, course.id) in existing_enrollments:
                errors.append(
                    {
                        "row": row_number,
                        "reason": f"Student '{user.email}' đã có Enrollment trong '{course.code}'.",
                    }
                )
            else:
                new_enrollments.append(Enrollment(student=user, course=course))

    teacher_through = Course.teachers.through
    new_teacher_links = []
    if teacher_pairs:
        teacher_ids = {u.id for _, u, _ in teacher_pairs}
        course_ids = {c.id for _, _, c in teacher_pairs}
        existing_teachers = set(
            teacher_through.objects.filter(
                user_id__in=teacher_ids,
                course_id__in=course_ids,
            ).values_list("user_id", "course_id")
        )
        for row_number, user, course in teacher_pairs:
            if (user.id, course.id) in existing_teachers:
                errors.append(
                    {
                        "row": row_number,
                        "reason": f"Teacher '{user.email}' đã được phân công dạy '{course.code}'.",
                    }
                )
            else:
                new_teacher_links.append(teacher_through(course_id=course.id, user_id=user.id))

    with transaction.atomic():
        if new_enrollments:
            Enrollment.objects.bulk_create(new_enrollments, batch_size=500, ignore_conflicts=True)
        if new_teacher_links:
            teacher_through.objects.bulk_create(
                new_teacher_links, batch_size=500, ignore_conflicts=True
            )

    created_count = len(new_enrollments) + len(new_teacher_links)
    skipped_count = len(errors)
    return {
        "success": True,
        "message": f"Import hoàn tất: phân công {created_count}, bỏ qua {skipped_count}.",
        "created": created_count,
        "updated": 0,
        "skipped": skipped_count,
        "errors": errors,
    }