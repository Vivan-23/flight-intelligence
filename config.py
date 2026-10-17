"""Read API credentials from the project's ``.env`` file."""

import os
from pathlib import Path



def load_env_file() -> None:
    """Load simple ``NAME=value`` entries from the project .env file.

    This keeps the small API test independent of an additional dotenv package.
    Existing environment variables always take precedence.
    """
    env_path = Path(__file__).with_name(".env")
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


load_env_file()


def get_api_key(provider: str) -> str | None:
    """Return the API key for a provider, or ``None`` if it is not configured."""
    return os.getenv(f"{provider.upper()}_API_KEY")


def get_aerodatabox_api_key() -> str | None:
    """Return the AeroDataBox key, accepting the existing legacy variable name."""
    return os.getenv("AERODATABOX_API_KEY") or os.getenv("AERODATABASE_API_KEY")


def get_aerodatabox_base_url() -> str:
    """Return the configured AeroDataBox gateway without exposing credentials.

    API.Market remains the documented default.  Keeping the host in the
    environment makes a provider migration explicit and avoids hard-coding it
    throughout collectors.
    """
    return os.getenv(
        "AERODATABOX_BASE_URL",
        "https://prod.api.market/api/v1/aedbx/aerodatabox",
    ).rstrip("/")

def get_airlabs_api_key() -> str:
    return os.getenv("AIRLABS_API_KEY", "")
