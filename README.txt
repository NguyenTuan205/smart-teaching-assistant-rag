1.Hướng dẫn cài đặt và khởi chạy
Hệ thống đã được đóng gói hoàn toàn bằng Docker. Chỉ cần thực hiện 1 lệnh duy nhất:
    1. Mở Terminal tại thư mục gốc của dự án.
    2. Chạy lệnh: `docker-compose up`
    3. Chờ khoảng 2-3 phút để các container (Frontend, Backend, Database) khởi động.

Các đường dẫn truy cập:
    Ứng dụng web: http://localhost:5173/
    PhPmyadmin: http://localhost:8081/
    Django: http://localhost:8000/admin/

2.Tài khoản quản trị (Admin)

Cách 1: Tạo tài khoản Superadmin bằng lệnh
  - Chạy lệnh: `docker-compose exec backend python manage.py createsuperuser`

Cách 2: Nếu dùng Google Auth để đăng nhập tài khoản mới nhưng muốn có quyền admin
  1. Đăng nhập bằng tài khoản Google bất kỳ.
  2. Truy cập phpMyAdmin tại http://localhost:8081/, đăng nhập bằng tài khoản `root` và `MYSQL_ROOT_PASSWORD` đã cấu hình trong file `.env`.
  3. Mở bảng `users_user`, tìm email vừa đăng nhập và đổi cột `role` thành `ADMIN`.
  4. F5 lại trang web để nhận quyền Quản trị viên.