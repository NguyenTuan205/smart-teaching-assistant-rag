from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from django.conf import settings
from courses import services as course_services
from config.pagination import paginate_response
from .serializers import GoogleAuthSerializer, UserProfileSerializer, UserListDetailSerializer, UserCreateUpdateSerializer
from . import services

User = get_user_model()

class GoogleLoginView(APIView):
    permission_classes = [AllowAny]
    def post(self, request):
        print("CLIENT_ID:", settings.GOOGLE_CLIENT_ID)
        serializer = GoogleAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # 1. Gọi Service để verify token
        token = serializer.validated_data['token']
        idinfo = services.verify_google_token(token)
        
        if not idinfo:
            return Response({"error": "Invalid Google Token"}, status=status.HTTP_400_BAD_REQUEST)

        # 2. Gọi Service để xử lý User
        user = services.get_or_create_google_user(idinfo)

        # 3. Tạo Token
        tokens = services.generate_tokens_for_user(user)
        
        return Response(tokens, status=status.HTTP_200_OK)
    
class UserListView(APIView):
    permission_classes = [IsAuthenticated] 

    def get(self, request):
        if not (getattr(request.user, 'is_admin', False) or getattr(request.user, 'is_teacher', False)):
            return Response(
                {"message": "Bạn không có quyền xem danh sách người dùng!"},
                status=status.HTTP_403_FORBIDDEN,
            )
        # Lấy danh sách User (?role=student hoặc ?role=teacher)
        role_filter = request.query_params.get('role', None)
        users = services.get_all_users(role=role_filter)
        return paginate_response(users, request, UserListDetailSerializer, view=self)

    def post(self, request):
        if not getattr(request.user, 'is_admin', False):
            return Response({
                "success": False,
                "message": "Bạn không có quyền thực hiện hành động này!",
                "data": None,
                "errors": None
            }, status=status.HTTP_403_FORBIDDEN)

        serializer = UserCreateUpdateSerializer(data=request.data)
        if serializer.is_valid():
            result = services.create_user_service(serializer.validated_data)
            
            if result["success"]:
                result["data"] = UserListDetailSerializer(result["data"]).data
                return Response(result, status=status.HTTP_201_CREATED)
            
            return Response(result, status=status.HTTP_400_BAD_REQUEST)

        return Response({
            "success": False,
            "message": "Dữ liệu không hợp lệ, vui lòng kiểm tra lại.",
            "data": None,
            "errors": serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)

class UserDetailView(APIView):
    permission_classes = [IsAuthenticated]
    
    def get_object(self, user_id):
        return get_object_or_404(User, id=user_id)

    def get(self, request, user_id):
        if not getattr(request.user, 'is_admin', False) and request.user.id != user_id:
            return Response(
                {"message": "Bạn không có quyền xem thông tin người dùng này!"},
                status=status.HTTP_403_FORBIDDEN,
            )
        user = self.get_object(user_id)
        serializer = UserListDetailSerializer(user)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def put(self, request, user_id):
        user = self.get_object(user_id)
        if not getattr(request.user, 'is_admin', False):
            return Response(
                {"message": "Bạn không có quyền này!"}, 
                status=status.HTTP_403_FORBIDDEN
            )
        serializer = UserCreateUpdateSerializer(user, data=request.data, partial=True) 
        if serializer.is_valid():
            result = services.update_user_service(user, serializer.validated_data)
            
            if result["success"]:
                result["data"] = UserListDetailSerializer(result["data"]).data
                return Response(result, status=status.HTTP_200_OK)
            
            return Response(result, status=status.HTTP_400_BAD_REQUEST)
        return Response({
                "success": False,
                "message": "Dữ liệu không hợp lệ, vui lòng kiểm tra lại.",
                "data": None,
                "errors": serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, user_id):
        user = self.get_object(user_id)
        if not getattr(request.user, 'is_admin', False):
            return Response(
                {"message": "Bạn không có quyền này!"}, 
                status=status.HTTP_403_FORBIDDEN
            )
        result = services.delete_user_service(user)
        
        status_code = status.HTTP_200_OK if result["success"] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=status_code)
    
class UserMeView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)

class ImportUserExcelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not getattr(request.user, 'is_admin', False):
            return Response({
                "success": False,
                "message": "Bạn không có quyền thực hiện hành động này!"
            }, status=status.HTTP_403_FORBIDDEN)

        file = request.FILES.get('file')
        if not file:
            return Response({"error": "Vui lòng đính kèm file Excel."}, status=status.HTTP_400_BAD_REQUEST)

        result = services.import_users_from_excel(file)
        status_code = status.HTTP_200_OK if result["success"] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=status_code)

class UserCoursesView(APIView):
    permission_classes = [IsAuthenticated]

    def get_object(self, user_id):
        return get_object_or_404(User, id=user_id)

    def get(self, request, user_id):
        if not getattr(request.user, 'is_admin', False) and request.user.id != user_id:
            return Response(
                {"message": "Bạn không có quyền xem danh sách môn học của người dùng này!"},
                status=status.HTTP_403_FORBIDDEN,
            )
        user = self.get_object(user_id)
        try:
            if user.role == User.Role.TEACHER:
                courses = user.teaching_courses.all()
            elif user.role == User.Role.STUDENT:
                courses = user.enrolled_courses.all()
            else:
                courses = [] 

            course_ids = list(courses.values_list('id', flat=True)) if courses else []
            return Response(course_ids, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({"error": f"Lỗi lấy dữ liệu môn học: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, user_id):
        if not getattr(request.user, 'is_admin', False):
            return Response({"message": "Bạn không có quyền phân công môn học!"}, status=status.HTTP_403_FORBIDDEN)
        
        user = self.get_object(user_id)
        course_ids = request.data.get('course_ids', [])
        
        try:
            if user.role == User.Role.TEACHER:
                user.teaching_courses.set(course_ids)
            elif user.role == User.Role.STUDENT:
                user.enrolled_courses.set(course_ids, clear=True)
            else:
                return Response({"message": "Không thể phân công môn học cho Admin!"}, status=status.HTTP_400_BAD_REQUEST)
            
            return Response({"message": "Cập nhật phân công môn học thành công!"}, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({"error": f"Lỗi khi cập nhật môn học: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)
        
class ImportCourseExcelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not getattr(request.user, 'is_admin', False):
            return Response({"message": "Không có quyền!"}, status=status.HTTP_403_FORBIDDEN)

        file = request.FILES.get('file')
        if not file:
            return Response({"error": "Vui lòng đính kèm file Excel."}, status=status.HTTP_400_BAD_REQUEST)

        result = course_services.import_courses_from_excel(file)
        status_code = status.HTTP_200_OK if result["success"] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=status_code)


class ImportMemberCourseExcelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not getattr(request.user, 'is_admin', False):
            return Response({"message": "Không có quyền!"}, status=status.HTTP_403_FORBIDDEN)

        file = request.FILES.get('file')
        if not file:
            return Response({"error": "Vui lòng đính kèm file Excel."}, status=status.HTTP_400_BAD_REQUEST)

        result = course_services.import_members_to_course(file)
        status_code = status.HTTP_200_OK if result["success"] else status.HTTP_400_BAD_REQUEST
        return Response(result, status=status_code)