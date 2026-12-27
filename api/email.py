from functools import partial

from django.conf import settings
from django.db import transaction
from django.template.loader import render_to_string
from .tasks import send_html_email
from .models import EmailOTP


def enqueue_html_email(subject, body, html_body, recipient):
    transaction.on_commit(
        partial(send_html_email.delay, subject, body, html_body, recipient)
    )


def send_email_otp(user, otp=None):
    otp = otp or EmailOTP.generate_for_user(user)
    subject = f"{otp.code} is your Campus Bite verification code"
    body = (
        f"Your Campus Bite verification code is {otp.code}.\n\n"
        "It expires in 10 minutes. If you did not create a Campus Bite "
        "account, you can safely ignore this email."
    )
    html_body = render_to_string(
        "email/email_otp.html",
        {
            "code": otp.code,
            "frontend_url": settings.FRONTEND_URL,
            "user": user,
        },
    )
    enqueue_html_email(subject, body, html_body, user.email)
    return otp


def send_welcome_email(user):
    subject = "Welcome to Campus Bite — let's plan your meals"
    body = (
        f"Hi {user.first_name or user.username},\n\n"
        "Welcome to Campus Bite! Your account is verified and ready. "
        "Set your weekly budget, add pantry items you already have, "
        "and explore meal ideas that fit your budget.\n\n"
        f"Get started: {settings.FRONTEND_URL}\n\n"
        "Fresh ideas, same student-friendly budget.\n"
        "The Campus Bite team"
    )
    html_body = render_to_string(
        "email/welcome.html",
        {
            "frontend_url": settings.FRONTEND_URL,
            "user": user,
        },
    )
    enqueue_html_email(subject, body, html_body, user.email)
