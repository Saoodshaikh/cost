from rest_framework import serializers
from .models import User, Organisation
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.utils.encoding import smart_bytes, smart_str, DjangoUnicodeDecodeError
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode

class OrganisationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organisation
        fields = '__all__'

    def validate_name(self, value):
        if Organisation.objects.filter(name=value).exists():
            raise serializers.ValidationError("Organisation must be unique")
    
class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = '__all__'

class UserRegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})
    password2 = serializers.CharField(write_only=True, style={'input_type':'password'})
    email = serializers.EmailField()

    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'phone_number', 'address', 'role', 'password']
        extra_kwargs = {
            'first_name':{'required':True},
            'last_name':{'required':True},
            'email':{'required':True}
                        }
        
    def validate_email(self, value):
        if User.objects.filter(email=value):
            raise serializers.ValidationError("Email must be unique")
        return value
    
    def validate_phone_number(self, value):
        if value and len(value) !=10:
            raise serializers.ValidationError("Phone Number must be 10 digits")
        
    def validate(self, data):
        if data['password'] != data['password2']:
            raise serializers.ValidationError("Password and password must be same")
        
        if len(data['password']) <8:
            raise serializers.ValidationError("password must be greater than 8 character")
        
        return data
    
    def create(self, validated_data):
        validated_data.pop('password2')
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user

class LoginSerializer(serializers.ModelSerializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={'input_type':'password'})

    class Meta:
        model = User
        fields = ['email', 'password']

    def validate(self, attrs):
        email = attrs.get("email")
        password = attrs.get("password")
        user = authenticate(email=email, password=password)
        if not user:
            raise serializers.ValidationError("Invalid Credentials")
        attrs['user'] = user
        return attrs
    
class ChangePasswordSerializer(serializers.ModelSerializer):
    old_password = serializers.CharField(required=True, write_only=True)
    new_password = serializers.CharField(required=True, write_only=True)

    class Meta:
        model = User
        fields = ['old_password', 'new_password']

    def validate(self, attrs):
        user = self.context['request'].user
        if not user.check_password(attrs['old_password']):
            raise serializers.ValidationError("Old password is incorrect")
        if attrs['old_password'] == attrs['new_password']:
            raise serializers.ValidationError("New password should not be match with old password")
        if len(attrs['new_password']) <8:
            raise serializers.ValidationError("Password length must be greater than 8")
        return attrs
    
    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save()
        return user
    
class ForgetPasswordSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=True)

    class Meta:
        model = User
        fields = ['email']

    def validate_email(self, value):
        if not User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email is Invalid")
        
        return value

class ResetPasswordSerializer(serializers.ModelSerializer):
    reset_password = serializers.CharField(required=True, write_only=True, min_length=8)
    re_enter_password = serializers.CharField(required=True, write_only=True, min_length=8)
    uidb64 = serializers.CharField(write_only=True)
    token = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['reset_password', 're_enter_password', 'uidb64', 'token']

    def validate(self, attrs):
        uidb64 = smart_str(urlsafe_base64_decode(attrs['uidb64']))
        user = User.objects.get(id=uidb64)
        if attrs['reset_password'] != attrs['re_enter_password']:
            raise serializers.ValidationError("password 1 and reset password must be matched")
        if not PasswordResetTokenGenerator().check_token(user, attrs['token']):
            raise serializers.ValidationError("The Reset link is invalid or Expired")
        attrs['user'] = user
        return attrs
    
    def save(self, **kwargs):
        user = self.validated_data['user']
        user.set_password(self.validated_data['reset_password'])
        user.sav()
        return user
    


    


    

    

