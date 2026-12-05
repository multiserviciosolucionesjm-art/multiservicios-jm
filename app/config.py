import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

PORT = int(os.getenv("PORT", "8000"))
HOST = os.getenv("HOST", "0.0.0.0")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
SECRET_KEY = os.getenv("SECRET_KEY", "multiservicios_jm_secret_key_2026")
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",")
    if origin.strip()
]

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'crm_multiservicios.db'}")

WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "multiservicios_webhook_verify_token_2026")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")

# Tokens para Facebook Messenger e Instagram Direct
META_VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN", WHATSAPP_VERIFY_TOKEN)
META_APP_SECRET = os.getenv("META_APP_SECRET", "")
META_PAGE_ACCESS_TOKEN = os.getenv("META_PAGE_ACCESS_TOKEN", "")
INSTAGRAM_PAGE_ACCESS_TOKEN = os.getenv("INSTAGRAM_PAGE_ACCESS_TOKEN", META_PAGE_ACCESS_TOKEN)

# Canales oficiales de Multiservicios y Soluciones JM
COMPANY_NAME = "Multiservicios y soluciones JM"
COMPANY_FACEBOOK = os.getenv("COMPANY_FACEBOOK", "https://www.facebook.com/profile.php?id=61596736514299")
COMPANY_INSTAGRAM = os.getenv("COMPANY_INSTAGRAM", "https://www.instagram.com/multiserviciosysolucionesjm/")
COMPANY_WHATSAPP = os.getenv("COMPANY_WHATSAPP", "5804242092923")
COMPANY_WHATSAPP_LINK = "https://wa.me/5804242092923"

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")

# Notificaciones internas al técnico / administrador cuando se agenda una cita
ADMIN_NOTIFY_TELEGRAM_CHAT_ID = os.getenv("ADMIN_NOTIFY_TELEGRAM_CHAT_ID", "")
ADMIN_NOTIFY_WHATSAPP = os.getenv("ADMIN_NOTIFY_WHATSAPP", "")
