# app/utils/email_validation.py
from email_validator import validate_email, EmailNotValidError

def validate_internal_email(email: str) -> str:
    """
    Validate an email address but allow internal/test domains such as .local or .lan.
    Raises ValueError if the format is invalid.
    """
    try:
        # skip MX / deliverability checks so internal domains pass
        valid = validate_email(email, check_deliverability=False)
        return valid.email
    except EmailNotValidError as e:
        raise ValueError(f"Invalid email address: {e}")
