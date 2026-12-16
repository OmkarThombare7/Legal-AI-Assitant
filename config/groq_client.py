from functools import lru_cache
import os
from dotenv import load_dotenv
from groq import Groq

# Load .env from project root directory when running locally
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_PATH = os.path.join(BASE_DIR, ".env")
load_dotenv(ENV_PATH)

SUPPORTED_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "allam-2-7b",
]
DEFAULT_MODEL = SUPPORTED_MODELS[0]
VISION_OCR_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"

SUPPORTED_LANGUAGES = ["English", "Hindi", "Marathi"]
DEFAULT_LANGUAGE = SUPPORTED_LANGUAGES[0]


@lru_cache(maxsize=1)
def get_groq_client() -> Groq:
    """Return an initialized Groq client or raise a clear configuration error."""
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY not found. Set it in your environment variables (or .env locally)."
        )
    return Groq(api_key=api_key)
