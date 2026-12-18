from allauth.account.adapter import DefaultAccountAdapter

from .email import send_email_otp
from .models import EmailOTP


class OtpAccountAdapter(DefaultAccountAdapter):
    def send_confirmation_mail(self, request, emailconfirmation, signup):
        user = emailconfirmation.email_address.user
        otp = EmailOTP.objects.filter(user=user).first()
        if otp is None or otp.can_resend():
            send_email_otp(user)
