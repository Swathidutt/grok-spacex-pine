import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).split("#", 1)[0].strip()


COINGECKO_API_KEY = _env("COINGECKO_API_KEY")
ETHERSCAN_API_KEY = _env("ETHERSCAN_API_KEY")
COINGECKO_API_PLAN = _env("COINGECKO_API_PLAN", "demo").lower()
OLOSTEP_API_KEY = _env("OLOSTEP_API_KEY")
DEMO_MODE = _env("DEMO_MODE", "live").lower()
PINE_TOKEN = _env("PINE_TOKEN")
HOST = _env("PINE_HOST", "127.0.0.1")
PORT = int(_env("PINE_PORT", "8000"))
CACHE_DIR = Path(__file__).resolve().parent / "cache"
HTTP_TIMEOUT_S = 8.0
CRASH_CONTEXT_THRESHOLD_PCT = float(_env("CRASH_CONTEXT_THRESHOLD_PCT", "5") or "5")
