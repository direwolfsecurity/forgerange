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

    # "single": one organization owns everything on this server (a
    # classroom); FORGERANGE_ORG_ID is that organization, and new logins go
    # into it. "multi" (the default): several organizations, as on a hosted
    # range. Set by deploy/classroom/install.sh --single-org.
    ORG_MODE = os.getenv("FORGERANGE_ORG_MODE", "multi").strip().lower()
    ORG_ID = os.getenv("FORGERANGE_ORG_ID") or None

    # Send the session cookie only over HTTPS. Set to "true" when the site is
    # served over HTTPS (the classroom installer does this when given a
    # certificate). Left false, the cookie also works over plain HTTP.
    COOKIE_SECURE = os.getenv("FORGERANGE_COOKIE_SECURE", "false").strip().lower() in (
        "1", "true", "yes",
    )

    # Log every SQL statement (and its values) to the backend log. Off by
    # default: the values can include password hashes. Turn on to debug.
    SQL_ECHO = os.getenv("FORGERANGE_SQL_ECHO", "false").strip().lower() in (
        "1", "true", "yes",
    )

    # Uploaded files (team logos, player pictures), served at /uploads/.
    UPLOAD_DIR = os.getenv("FORGERANGE_UPLOAD_DIR", "/opt/forgerange/uploads")
    # The learn repo the Content library offers (owner/name on GitHub).
    LEARN_REPO = os.getenv("FORGERANGE_LEARN_REPO", "direwolfsecurity/learn")
    # Practice labs (pack type "lab"). A second built-in Content library source; empty = none.
    LABS_REPO = os.getenv("FORGERANGE_LABS_REPO", "direwolfsecurity/labs")
    # The range repo whose core/build-core.sh "Build the grey core" runs on a
    # Proxmox host (owner/name on GitHub, and the branch or tag). With no
    # internet, put a .tar.gz of that repo on this server and name it in
    # FORGERANGE_RANGE_BUNDLE instead: then nothing is downloaded.
    RANGE_REPO = os.getenv("FORGERANGE_RANGE_REPO", "direwolfsecurity/range")
    RANGE_REF = os.getenv("FORGERANGE_RANGE_REF", "heads/main")
    RANGE_BUNDLE = os.getenv("FORGERANGE_RANGE_BUNDLE") or None

    # Config backup server (Oxidized's /v1/ API, range repo). Both unset =
    # the Range Inventory page shows no backup column and nothing is sent.
    # The token needs the "control" scope: ForgeRange sends it the device and
    # team list (Oxidized's router.db, rangeplay's teams.csv) and starts
    # rangeplay changes from Admin > Range > Ansible. "read" is enough for
    # the backup column only.
    OXIDIZED_URL = os.getenv("FORGERANGE_OXIDIZED_URL") or None
    OXIDIZED_TOKEN = os.getenv("FORGERANGE_OXIDIZED_TOKEN") or None

    # Service checker (range repo, assets/white/checker). Both unset = Admin >
    # Range > Service checker says it is not set up. The token needs the
    # "control" scope (checker token add forgerange control): ForgeRange sends
    # it each team's services and marker, and starts and pauses its rounds.
    # CHECKER_CA: the range CA certificate, to trust the checker's HTTPS.
    CHECKER_URL = os.getenv("FORGERANGE_CHECKER_URL") or None
    CHECKER_TOKEN = os.getenv("FORGERANGE_CHECKER_TOKEN") or None
    CHECKER_CA = os.getenv("FORGERANGE_CHECKER_CA") or None
    # The range sensor (range repo assets/white/range-sensor,
    # https://172.16.12.70:8443): IDS alerts on a SPAN copy of the core's edge
    # uplinks, for the defense event timeline. A token with scope "read":
    #   sudo range-sensor token add forgerange
    # Unset = the timeline has no alerts lane. RANGE_SENSOR_CA: the range CA.
    RANGE_SENSOR_URL = os.getenv("FORGERANGE_RANGE_SENSOR_URL") or None
    RANGE_SENSOR_TOKEN = os.getenv("FORGERANGE_RANGE_SENSOR_TOKEN") or None
    RANGE_SENSOR_CA = os.getenv("FORGERANGE_RANGE_SENSOR_CA") or None
    # greyctl, the range control server (range repo assets/white/control,
    # https://172.16.12.40:8443). A token with scope "exercise":
    #   sudo greyctl token add forgerange exercise
    # GREYCTL_CA: the range CA certificate (often the same file as CHECKER_CA).
    GREYCTL_URL = os.getenv("FORGERANGE_GREYCTL_URL") or None
    GREYCTL_TOKEN = os.getenv("FORGERANGE_GREYCTL_TOKEN") or None
    GREYCTL_CA = os.getenv("FORGERANGE_GREYCTL_CA") or None
    # The door red players put in dw-beacon (the same address their boxes reach
    # ForgeRange on). Shown on the red player's page; dw-beacon posts to
    # BEACON_URL/api/beacon over HTTPS, so the token is encrypted on the wire.
    BEACON_URL = os.getenv("FORGERANGE_BEACON_URL") or "https://register.lab"

settings = Settings()
