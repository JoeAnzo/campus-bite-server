import re
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

class CustomPasswordValidator:
    def __init__(self):
        # Regex breakdown:
        # (?=.*[A-Z])       -> At least one uppercase letter
        # (?=.*\d)          -> At least one number (0-9)
        # (?=.*[^A-Za-z0-9])-> At least one symbol (any non-letter, non-number character)
        # .{8,}             -> At least 8 characters total
        self.regex = re.compile(r'^(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$')

    def validate(self, password, user=None):
        if not self.regex.match(password):
            raise ValidationError(
                _("Password must be at least 8 characters long and include an uppercase letter, a number, and a symbol."),
                code='invalid_password_format',
            )

    def get_help_text(self):
        return _("Your password must be at least 8 characters long and include an uppercase letter, a number, and a symbol.")
