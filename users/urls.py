from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TenantCreateView, Userviewset, RegistraionAPIView, LoginAPIView, ChangePasswordAPIView, ForgetPasswordView, ResetPasswordAPIView

router = DefaultRouter()
router.register(r"organisation", TenantCreateView, basename="tenant")
router.register(r"users", Userviewset, basename='user')
router.register(r"signup", RegistraionAPIView, basename="register")
# router.register(r"login", LoginAPIView, basename="login")

urlpatterns = [
    path('', include(router.urls)),
    path('login/', LoginAPIView.as_view(), name='login'),
    path('change/', ChangePasswordAPIView.as_view(), name='change'),
    path('forgot/', ForgetPasswordView.as_view(), name='forgot'),
    path('reset/', ResetPasswordAPIView.as_view(), name='reset')

]
