from dotenv import load_dotenv
import os

load_dotenv()

class Settings:
    POSTGRES_URL = os.getenv("POSTGRES_URL")
    LRS_URL = os.getenv("LRS_URL")
    JWT_SECRET = os.getenv("JWT_SECRET")
    JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
    SERVICE_NAME = os.getenv("SERVICE_NAME", "ForgeRange")
    ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")

    FORGERANGE_FERNET_KEY = os.getenv("FORGERANGE_FERNET_KEY")

    # Browser origins allowed to call the API with the session cookie
    # (comma-separated). The frontend's own URL must be listed here or the
    # browser blocks every request. Local dev origins are the default.
    CORS_ORIGINS = [
        origin.strip().rstrip("/")
        for origin in os.getenv(
            "FORGERANGE_CORS_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if origin.strip()
    ]

    # Yet Analytics SQL LRS. No default: an unset value is a configuration
    # error, not a reason to guess a host.
    LRS_BASE_URL = os.getenv("FORGERANGE_LRS_BASE_URL")

settings = Settings()
