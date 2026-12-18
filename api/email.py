from django.conf import settings
from django.core.mail import send_mail

from .models import EmailOTP


def send_email_otp(user, otp=None):
    otp = otp or EmailOTP.generate_for_user(user)
    send_mail(
        subject="Your Campus Bite verification code",
        message=(
            f"Your Campus Bite verification code is {otp.code}.\n\n"
            "It expires in 10 minutes. If you did not request this code, "
            "you can ignore this email."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    return otp
