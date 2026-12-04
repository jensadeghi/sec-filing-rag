import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent

# The SEC asks automated clients to identify themselves with a name and email.
# https://www.sec.gov/os/accessing-edgar-data
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "").strip()
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", ROOT / "chroma_db"))
EMBED_MODEL = os.getenv("EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
COLLECTION = "sec_filings"


def require_user_agent() -> str:
    if not SEC_USER_AGENT or "@" not in SEC_USER_AGENT:
        raise SystemExit(
            "Set SEC_USER_AGENT in .env to a name and email, e.g. "
            '"Jennifer research@example.com" (see .env.example). '
            "The SEC blocks requests without one."
        )
    return SEC_USER_AGENT
