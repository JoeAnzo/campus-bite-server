from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .models import EmailOTP


def send_email_otp(user, otp=None):
    otp = otp or EmailOTP.generate_for_user(user)
    message = EmailMultiAlternatives(
        subject=f"{otp.code} is your Campus Bite verification code",
        body=(
            f"Your Campus Bite verification code is {otp.code}.\n\n"
            "It expires in 10 minutes. If you did not create a Campus Bite "
            "account, you can safely ignore this email."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    message.attach_alternative(
        render_to_string(
            "email/email_otp.html",
            {
                "code": otp.code,
                "frontend_url": settings.FRONTEND_URL,
                "user": user,
            },
        ),
        "text/html",
    )
    message.send(fail_silently=False)
    return otp


def send_welcome_email(user):
    message = EmailMultiAlternatives(
        subject="Welcome to Campus Bite — let's plan your meals",
        body=(
            f"Hi {user.first_name or user.username},\n\n"
            "Welcome to Campus Bite! Your account is verified and ready. "
            "Set your weekly budget, add pantry items you already have, "
            "and explore meal ideas that fit your budget.\n\n"
            f"Get started: {settings.FRONTEND_URL}\n\n"
            "Fresh ideas, same student-friendly budget.\n"
            "The Campus Bite team"
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    message.attach_alternative(
        render_to_string(
            "email/welcome.html",
            {
                "frontend_url": settings.FRONTEND_URL,
                "user": user,
            },
        ),
        "text/html",
    )
    message.send(fail_silently=False)
