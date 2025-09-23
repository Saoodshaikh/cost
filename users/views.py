from django.shortcuts import render
from rest_framework import viewsets, status, permissions
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from .serializer import UserRegistrationSerializer, OrganisationSerializer, UserSerializer, LoginSerializer, ChangePasswordSerializer, ForgetPasswordSerializer, ResetPasswordSerializer
from .models import User, Organisation
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework.views import APIView
from django.contrib.auth import authenticate
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import smart_bytes
from django.contrib.auth.tokens import PasswordResetTokenGenerator

class TenantCreateView(viewsets.ModelViewSet):
    queryset = Organisation.objects.all()
    serializer_class = OrganisationSerializer
    permission_classes = [permissions.IsAdminUser, permissions.IsAuthenticated]

    def perform_create(self, serializer):
        if not self.request.user.is_superuser:
            raise PermissionDenied("Only system admin can create tenants")
        serializer.save()

class Userviewset(viewsets.ModelViewSet):
    # queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if user.role == 'admin':
            return User.objects.all()
        elif user.role == 'manager':
            return User.objects.filter(org=user.org)
        else:
            return User.objects.filter(id=user.id)
        
    def perform_create(self, serializer):
        user = self.request.user
        if user.role == "admin":
            serializer.save()
        elif user.roll == "manager":
            serializer.save(org = user.org, role ="employee")
        else:
            raise PermissionDenied("Employee cannot create user")

class RegistraionAPIView(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserRegistrationSerializer
    permission_classes = [AllowAny]

class LoginAPIView(APIView):
    permission_classes = [AllowAny]
    def post(self, request, *args, **kwargs):
        serializer = LoginSerializer(data=request.data, context={'request':request})
        if serializer.is_valid(raise_exception=True):
            user = serializer.validated_data['user']
            refresh = RefreshToken.for_user(user)
            return Response({
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            }, status=status.HTTP_200_OK)
            
        else:
            return Response(serializer.errors)

class ChangePasswordAPIView(APIView):
    # permission_classes = [AllowAny]
    serializer_class = ChangePasswordSerializer
    permission_classes = [IsAuthenticated]
    def post(self, request, *args, **kwargs):
       
        serializer = ChangePasswordSerializer(data=request.data, context={'request':request})
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
class ForgetPasswordView(APIView):
    permission_classes = [AllowAny]
    def post(self, request, *args, **kwargs):
        serializer = ForgetPasswordSerializer(data=request.data, context={'request':request})
        if serializer.is_valid():
            serializer = serializer.validated_data['email']
            user = User.objects.get(email=serializer)
            uuid64 =  urlsafe_base64_encode(smart_bytes(user.id))
            token = PasswordResetTokenGenerator().make_token(user)
            reset_link = f"http://localhost:8000/reset-password/{uuid64}/{token}/"
            print("send this link via email", reset_link)
            return Response({"message":"password reset link send succesfuuly"}, status=status.HTTP_200_OK)
        return Response(serializer._errors)

class ResetPasswordAPIView(APIView):
    permission_classes = [AllowAny]
    def post(self, request, *args, **kwargs):
        serializer = ResetPasswordSerializer(data=request.data, context={'request':request})
        if serializer.is_valid():
            serializer.save()
            return Response(status=status.HTTP_200_OK)
        else:
            return Response(serializer.errors)


            









        