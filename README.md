# Campus Bite backend

## Email verification API

New email/password registrations use a four-digit email OTP. A code is sent during
registration, expires after 10 minutes, and allows up to five verification
attempts. Resending is limited to once every 60 seconds.

- `POST /api/v1/auth/email/verify/` — JSON body: `{"email":"student@example.com","code":"0123"}`
- `POST /api/v1/auth/email/resend/` — JSON body: `{"email":"student@example.com"}`

Successful verification marks the allauth email address as verified, which
allows the account to sign in. The resend response does not disclose whether an
email belongs to an account.

In development, email is written to the console. Production must configure an
SMTP provider using `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` or `EMAIL_USE_SSL`, and a provider-
verified `DEFAULT_FROM_EMAIL`. `EMAIL_BACKEND` can be set to a compatible
Django email backend.