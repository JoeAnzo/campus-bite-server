from django.conf import settings
from django.template.loader import render_to_string
from allauth.account.adapter import DefaultAccountAdapter

from urllib.parse import quote

from .email import enqueue_html_email, send_email_otp
from .models import EmailOTP


class OtpAccountAdapter(DefaultAccountAdapter):
    def send_confirmation_mail(self, request, emailconfirmation, signup):
        user = emailconfirmation.email_address.user
        otp = EmailOTP.objects.filter(user=user).first()
        if otp is None or otp.can_resend():
            send_email_otp(user)

    def get_reset_password_from_key_url(self, key):
        uid, token = key.split('-', 1)
        return (
            f"{settings.FRONTEND_URL}/reset-password"
            f"?uid={quote(uid, safe='')}&token={quote(token, safe='')}"
        )

    def send_mail(self, template_prefix, email, context):
        if template_prefix != "account/email/password_reset_key":
            return super().send_mail(template_prefix, email, context)

        user = context["user"]
        context["frontend_url"] = settings.FRONTEND_URL
        reset_url = context["password_reset_url"]
        subject = "Reset your Campus Bite password"
        body = (
            f"Hi {user.first_name or user.username},\n\n"
            "We received a request to reset your Campus Bite password.\n"
            f"Reset it here: {reset_url}\n\n"
            "If you did not request this, you can safely ignore this email."
        )
        html_body = render_to_string("email/password_reset.html", context)
        enqueue_html_email(subject, body, html_body, email)
