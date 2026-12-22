import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from google.auth.transport import requests
from google.oauth2 import id_token
from rest_framework_simplejwt.tokens import RefreshToken

from config.excel import clean_cell, read_excel_dataframe
from courses.models import Enrollment

User = get_user_model()

ROLE_CODE_PREFIX = {
    "STUDENT": "SV",
    "TEACHER": "GV",
    "ADMIN": "AD",
}

def verify_google_token(token: str):
    # Xác thực token với Google và trả về thông tin user
    try:
        idinfo = id_token.verify_oauth2_token(
            token, requests.Request(), settings.GOOGLE_CLIENT_ID, clock_skew_in_seconds=10
        )
        return idinfo
    except Exception as e:
        return None

def get_or_create_google_user(idinfo: dict):
    # Lấy hoặc tạo mới User từ dữ liệu Google cung cấp
    email = idinfo['email']
    name = idinfo.get('name', '')
    avatar = idinfo.get('picture', '')

    user, created = User.objects.get_or_create(
        email=email,
        defaults={
            'name': name,
            'avatar': avatar,
            'is_active': True,
        }
    )
    
    if not created:
        user.name = name
        user.avatar = avatar
        user.last_login = timezone.now()
        user.save(update_fields=["name", "avatar", "last_login"])
        
    return user

def get_user_by_id(user_id):
    return get_object_or_404(User, id=user_id)

def generate_tokens_for_user(user):
    # Tạo cặp Access & Refresh Token cho User
    refresh = RefreshToken.for_user(user)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }
    
# Quản lý user
def generate_user_code(role: str) -> str:
    prefix_map = {
        "STUDENT": "SV",
        "TEACHER": "GV",
        "ADMIN": "AD"
    }

    prefix = prefix_map.get(role, "US")

    users = User.objects.filter(user_code__startswith=prefix)

    max_number = 0
    for u in users:
        match = re.search(rf"{prefix}(\d+)", u.user_code or "")
        if match:
            num = int(match.group(1))
            max_number = max(max_number, num)

    return f"{prefix}{max_number + 1:03d}"

def get_all_users(role: str = None):
    queryset = User.objects.all().order_by('-created_at')
    if role:
        queryset = queryset.filter(role=role)
    return queryset

def create_user_service(validated_data: dict):
    try:
        validated_data['user_code'] = generate_user_code(validated_data['role'])
        
        user = User(**validated_data)
        user.set_unusable_password() 
        user.save()
        
        return {
            "success": True,
            "message": "Tạo mới người dùng thành công!",
            "data": user
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Không thể tạo người dùng: {str(e)}",
            "data": None
        }

def update_user_service(user_instance, validated_data: dict):
    try:
        # 1. Lưu lại role cũ trước khi cập nhật
        old_role = user_instance.role
        new_role = validated_data.get('role', old_role)

        # 2. Cập nhật các trường dữ liệu mới
        for attr, value in validated_data.items():
            setattr(user_instance, attr, value)
        
        # 3. XỬ LÝ ĐẶC BIỆT NẾU ROLE BỊ THAY ĐỔI
        if old_role != new_role:
            # Tạo lại user_code mới (VD: từ SV... thành GV...)
            user_instance.user_code = generate_user_code(new_role)

            # Dọn dẹp dữ liệu khóa ngoại cũ để tránh lỗi CSDL
            if old_role == 'STUDENT':
                # Nếu trước đó là học sinh -> Xóa lịch sử học
                Enrollment.objects.filter(student=user_instance).delete()
            elif old_role == 'TEACHER':
                # Nếu trước đó là giáo viên -> Xóa lịch sử dạy
                user_instance.teaching_courses.clear()
        
        # 4. Lưu vào CSDL
        user_instance.save()
        
        return {
            "success": True,
            "message": "Cập nhật thông tin thành công!",
            "data": user_instance
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"Lỗi khi cập nhật: {str(e)}",
            "data": None
        }

def delete_user_service(user_instance):
    try:
        user_instance.delete()
        return {
            "success": True,
            "message": "Đã xóa người dùng khỏi hệ thống.",
            "data": None
        }
    except Exception as e:
        return {
            "success": False,
            "message": "Không thể xóa người dùng này.",
            "data": None
        }

def _load_role_code_counters() -> dict[str, int]:
    """Compute current max numeric suffix per role prefix in a single query."""
    counters = {prefix: 0 for prefix in ROLE_CODE_PREFIX.values()}
    counters["US"] = 0
    existing_codes = User.objects.exclude(user_code__isnull=True).values_list("user_code", flat=True)
    for code in existing_codes:
        if not code:
            continue
        match = re.match(r"^([A-Z]+)(\d+)$", code)
        if match:
            prefix, num_str = match.group(1), match.group(2)
            if prefix in counters:
                counters[prefix] = max(counters[prefix], int(num_str))
    return counters


def _next_user_code(role: str, counters: dict[str, int]) -> str:
    prefix = ROLE_CODE_PREFIX.get(role, "US")
    counters[prefix] = counters.get(prefix, 0) + 1
    return f"{prefix}{counters[prefix]:03d}"


def import_users_from_excel(file) -> dict:
    df, err = read_excel_dataframe(file, required_columns=("name", "email", "role"))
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
    seen_emails = set()
    errors = []
    valid_roles = set(User.Role.values)

    for index, row in df.iterrows():
        row_number = index + 2
        raw_email = clean_cell(row.get("email")).lower()
        name = clean_cell(row.get("name"))
        raw_role = clean_cell(row.get("role")).upper() or User.Role.STUDENT

        if not raw_email:
            errors.append({"row": row_number, "reason": "Thiếu email."})
            continue
        try:
            validate_email(raw_email)
        except ValidationError:
            errors.append({"row": row_number, "reason": f"Email '{raw_email}' không hợp lệ."})
            continue
        if raw_role not in valid_roles:
            errors.append({"row": row_number, "reason": f"Role '{raw_role}' không hợp lệ."})
            continue
        if raw_email in seen_emails:
            errors.append({"row": row_number, "reason": f"Email '{raw_email}' bị trùng trong file."})
            continue

        seen_emails.add(raw_email)
        valid_rows.append({"email": raw_email, "name": name, "role": raw_role})

    if not valid_rows:
        return {
            "success": True,
            "message": f"Import hoàn tất: tạo mới 0, cập nhật 0, bỏ qua {len(errors)}.",
            "created": 0,
            "updated": 0,
            "skipped": len(errors),
            "errors": errors,
        }

    existing_by_email = {
        u.email.lower(): u for u in User.objects.filter(email__in=seen_emails)
    }

    needs_code = any(
        (r["email"] not in existing_by_email)
        or (existing_by_email[r["email"]].role != r["role"])
        or (not existing_by_email[r["email"]].user_code)
        for r in valid_rows
    )
    counters = _load_role_code_counters() if needs_code else {}

    to_create = []
    to_update = []

    for row in valid_rows:
        existing = existing_by_email.get(row["email"])
        if existing is None:
            user = User(
                email=row["email"],
                name=row["name"],
                role=row["role"],
                is_staff=(row["role"] == User.Role.ADMIN),
                is_active=True,
                user_code=_next_user_code(row["role"], counters),
            )
            user.set_unusable_password()
            to_create.append(user)
        else:
            role_changed = existing.role != row["role"]
            existing.name = row["name"]
            existing.role = row["role"]
            existing.is_staff = existing.is_superuser or (row["role"] == User.Role.ADMIN)
            if role_changed or not existing.user_code:
                existing.user_code = _next_user_code(row["role"], counters)
            to_update.append(existing)

    with transaction.atomic():
        if to_create:
            User.objects.bulk_create(to_create, batch_size=500)
        if to_update:
            User.objects.bulk_update(
                to_update,
                fields=["name", "role", "is_staff", "user_code"],
                batch_size=500,
            )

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