import os
from dotenv import load_dotenv

# Load environment variables from the backend root .env file
load_dotenv()

class Config:
    PORT = int(os.getenv("PORT", 5000))

    # DB configuration
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "corporate_gift_portal")

    # Gemini AI configuration
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

    # -----------------------------------------------------------------
    # Gmail SMTP configuration
    # Supports both naming styles:
    #   Primary:   EMAIL_USER, EMAIL_PASS, ADMIN_EMAIL
    #   Alternate: SMTP_EMAIL, SMTP_PASSWORD
    # Gmail App Passwords must be 16 characters with no spaces.
    # We strip() all values here to prevent hidden-whitespace failures.
    # -----------------------------------------------------------------
    EMAIL_USER = (
        os.getenv("EMAIL_USER", "")
        or os.getenv("SMTP_EMAIL", "")
    ).strip()

    EMAIL_PASS = (
        os.getenv("EMAIL_PASS", "")
        or os.getenv("SMTP_PASSWORD", "")
    ).replace(" ", "").strip()   # remove ALL spaces — Gmail app passwords must not have spaces

    ADMIN_EMAIL = (
        os.getenv("ADMIN_EMAIL", "")
        or os.getenv("SMTP_EMAIL", "")
    ).strip()

    # SMTP server settings (can be overridden via .env, defaults to Gmail)
    SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com").strip()
    SMTP_PORT   = int(os.getenv("SMTP_PORT", 587))

    @classmethod
    def is_email_configured(cls):
        """
        Returns True only when real, usable SMTP credentials are present.
        Credentials are considered missing/invalid when:
          - EMAIL_USER or EMAIL_PASS is empty
          - EMAIL_PASS still contains the placeholder text "YOUR_"
        """
        return bool(
            cls.EMAIL_USER
            and cls.EMAIL_PASS
            and "YOUR_" not in cls.EMAIL_PASS
            and cls.EMAIL_PASS != ""
        )

    @classmethod
    def is_gemini_configured(cls):
        return bool(cls.GEMINI_API_KEY and "YOUR_" not in cls.GEMINI_API_KEY and cls.GEMINI_API_KEY.strip() != "")

