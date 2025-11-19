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

    # ADD THIS:
    FORGERANGE_FERNET_KEY = os.getenv("FORGERANGE_FERNET_KEY")

settings = Settings()
