from dj_rest_auth.registration.serializers import RegisterSerializer
from dj_rest_auth.serializers import PasswordResetSerializer
from rest_framework import serializers
from django.contrib.auth import get_user_model

User = get_user_model()

class CustomRegisterSerializer(RegisterSerializer):
    def validate_email(self, email):
        email = email.strip().lower()

        # 2. Custom Duplicate Email Message (replaces allauth's default message)
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("This email is already in use. Please log in or use another email.")

        # 3. Optional: Custom Email Regex or Domain Restriction
        # Example: Block disposable emails or enforce a specific format
        if not email.endswith(('.com', '.org', '.net', '.ug')):
            raise serializers.ValidationError("Please enter a valid email address with an allowed domain.")

        return email


class CustomPasswordResetSerializer(PasswordResetSerializer):
    def validate_email(self, value):
        value = value.strip().lower()
        # Optional: By default, dj-rest-auth succeeds silently even if the email doesn't exist (for security).
        # If you WANT to tell the user the email wasn't found, uncomment below:
        # if not User.objects.filter(email__iexact=value).exists():
        #     raise serializers.ValidationError("No account found with this email address.")
        return super().validate_email(value)
