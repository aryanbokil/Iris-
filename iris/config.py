import os
from dotenv import load_dotenv

load_dotenv()
AI_API_KEY = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
AI_MODEL = os.getenv("AI_MODEL", "").strip()
DB_PATH = os.getenv("IRIS_DB_PATH", "iris.db")

GLOBE_WS_HOST = os.getenv("IRIS_GLOBE_WS_HOST", "localhost").strip()
GLOBE_WS_PORT = int(os.getenv("IRIS_GLOBE_WS_PORT", "8765"))
