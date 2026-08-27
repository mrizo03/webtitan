import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Cargar .env si existe
env_path = BASE_DIR / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

# Configuración de Base de Datos PostgreSQL
DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "Webtitan")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "Mr25580975/*")

# Configuración de WebTitan API
WEBTITAN_HOST = os.getenv("WEBTITAN_HOST", "usa2-api.webtitancloud.com:8443")
WEBTITAN_USER = os.getenv("WEBTITAN_USER", "mrizo03@gmail.com")
WEBTITAN_PASSWORD = os.getenv("WEBTITAN_PASSWORD", "")
WEBTITAN_CLIENT_ID = os.getenv("WEBTITAN_CLIENT_ID", "2")
WEBTITAN_INSECURE = os.getenv("WEBTITAN_INSECURE", "false").lower() in ("true", "1", "yes")

# Ruta de archivo de tokens
_default_token_file = BASE_DIR / "webtitan_tokens.json"
if not _default_token_file.exists():
    _dot_token_file = BASE_DIR / ".webtitan_tokens.json"
    if _dot_token_file.exists():
        _default_token_file = _dot_token_file

WEBTITAN_TOKEN_FILE = os.getenv("WEBTITAN_TOKEN_FILE", str(_default_token_file))
if not os.path.isabs(WEBTITAN_TOKEN_FILE):
    WEBTITAN_TOKEN_FILE = str(BASE_DIR / WEBTITAN_TOKEN_FILE)

# Parámetros de Extracción
API_PAGE_LIMIT = int(os.getenv("API_PAGE_LIMIT", "1000"))
MAX_HISTORY_ROWS = int(os.getenv("MAX_HISTORY_ROWS", "150000"))

# Directorio de logs
LOGS_DIR = BASE_DIR / "logs"
LOGS_DIR.mkdir(exist_ok=True)

