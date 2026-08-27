import logging
from typing import Any, Dict, List, Optional
import requests

from src.auth import get_valid_token, jwt_claim
from src.config import (
    API_PAGE_LIMIT,
    MAX_HISTORY_ROWS,
    WEBTITAN_HOST,
    WEBTITAN_INSECURE,
    WEBTITAN_PASSWORD,
    WEBTITAN_TOKEN_FILE,
    WEBTITAN_USER,
)

logger = logging.getLogger("webtitan.api")


def fix_mojibake(s: Any) -> Any:
    """Corrige caracteres mal codificados (mojibake) como Ã­, Ã©, Ã³, etc."""
    if not isinstance(s, str):
        return s
    for _ in range(2):
        if any(c in s for c in ('Ã', 'Â', 'â', 'ã', '\xad')):
            try:
                s_clean = s.replace('\xad', '')
                fixed = s_clean.encode('latin1').decode('utf-8')
                s = fixed
            except Exception:
                try:
                    fixed = s.encode('latin1').decode('utf-8')
                    s = fixed
                except Exception:
                    break
        else:
            break
    replaces = {
        'BolÃ­var': 'Bolívar',
        'BolÃvar': 'Bolívar',
        'AndrÃ©s': 'Andrés',
        'FontibÃ³n': 'Fontibón',
        'BogotÃ¡': 'Bogotá',
        'Ã¡': 'á',
        'Ã©': 'é',
        'Ã­': 'í',
        'Ã³': 'ó',
        'Ãº': 'ú',
        'Ã±': 'ñ',
        'Ã\xad': 'í',
        'Ã': 'í',
    }
    for k, v in replaces.items():
        if k in s:
            s = s.replace(k, v)
    return s


def clean_payload(obj: Any) -> Any:
    """Aplica fix_mojibake recursivamente a estructuras dict/list/str."""
    if isinstance(obj, dict):
        return {fix_mojibake(k): clean_payload(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [clean_payload(item) for item in obj]
    elif isinstance(obj, str):
        return fix_mojibake(obj)
    return obj


def rows_from(payload: Any) -> List[Dict[str, Any]]:
    """Desempaqueta, normaliza y limpia respuestas de la API de WebTitan."""
    cleaned = clean_payload(payload)
    data = cleaned.get("data", cleaned) if isinstance(cleaned, dict) else cleaned
    if isinstance(data, list):
        return [d if isinstance(d, dict) else {"valor": d} for d in data]
    if isinstance(data, dict):
        flat, nested = {}, []
        for k, v in data.items():
            if isinstance(v, list):
                for item in v:
                    row = item if isinstance(item, dict) else {"valor": item}
                    nested.append({"bloque": k, **row})
            elif isinstance(v, dict):
                for sk, sv in v.items():
                    flat[f"{k}.{sk}"] = sv
            else:
                flat[k] = v
        return nested if nested else [flat]
    return [{"valor": data}]


class WebTitanClient:
    def __init__(
        self,
        host: str = WEBTITAN_HOST,
        user: str = WEBTITAN_USER,
        password: str = WEBTITAN_PASSWORD,
        token_file: str = WEBTITAN_TOKEN_FILE,
        insecure: bool = WEBTITAN_INSECURE,
    ):
        self.host = host
        self.user = user
        self.password = password
        self.token_file = token_file
        self.insecure = insecure
        self.base = f"https://{self.host}"

        self.session = requests.Session()
        self.session.verify = not self.insecure
        if self.insecure:
            requests.packages.urllib3.disable_warnings()

        self._token: Optional[str] = None
        self._customer_id: Optional[int] = None

    def get_token(self) -> str:
        if not self._token:
            self._token = get_valid_token(
                self.session,
                self.base,
                self.user,
                self.password,
                self.token_file,
            )
        return self._token

    def get_customer_id(self) -> int:
        if self._customer_id is not None:
            return self._customer_id

        token = self.get_token()
        cid = jwt_claim(token, "user_id")
        if not cid:
            try:
                res = self.api_get("/users")
                users = rows_from(res)
                if users and "id" in users[0]:
                    cid = users[0]["id"]
            except Exception as e:
                logger.debug(f"Error consultando /users: {e}")

        if not cid:
            raise RuntimeError("No se pudo obtener el ID de cliente desde el token ni la API.")

        self._customer_id = int(cid)
        return self._customer_id

    def api_get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        token = self.get_token()
        url = f"{self.base}/restapi{path}"
        r = self.session.get(
            url,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json; charset=utf-8"},
            params=params or {},
            timeout=120,
        )

        if r.status_code == 401:
            logger.info("Recibido 401 de WebTitan API; forzando renovación de token...")
            self._token = None
            token = self.get_token()
            r = self.session.get(
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json; charset=utf-8"},
                params=params or {},
                timeout=120,
            )

        if r.status_code != 200:
            raise RuntimeError(f"GET {path} -> HTTP {r.status_code}: {r.text[:400]}")

        try:
            # Asegurar decodificación UTF-8
            r.encoding = "utf-8"
            return clean_payload(r.json())
        except Exception:
            return clean_payload(r.json())

    def get_locations(self, customer_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Obtiene la lista de sedes / ubicaciones del cliente si el endpoint está disponible."""
        cid = customer_id or self.get_customer_id()
        try:
            payload = self.api_get(f"/users/{cid}/locations")
            return rows_from(payload)
        except Exception as e:
            logger.debug(f"Endpoint /users/{cid}/locations no disponible o vacío: {e}")
            return []

    def get_summary_stats(
        self,
        start_date: str,
        end_date: str,
        customer_id: Optional[int] = None,
        location_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Obtiene el resumen general de estadísticas (allowed, blocked, total)."""
        cid = customer_id or self.get_customer_id()
        if location_id:
            path = f"/users/{cid}/locations/{location_id}/stats"
        else:
            path = f"/users/{cid}/stats"

        params = {"start": start_date, "end": end_date}
        return self.api_get(path, params=params)

    def get_categories_stats(
        self,
        start_date: str,
        end_date: str,
        action: str = "allowed",
        customer_id: Optional[int] = None,
        location_id: Optional[int] = None,
        limit: int = 1000,
    ) -> List[Dict[str, Any]]:
        """Obtiene estadísticas de categorías para una acción ('allowed', 'blocked', 'bypassed')."""
        cid = customer_id or self.get_customer_id()
        if location_id:
            path = f"/users/{cid}/locations/{location_id}/stats/categories/{action}"
        else:
            path = f"/users/{cid}/stats/categories/{action}"

        params = {"start": start_date, "end": end_date, "limit": limit}
        payload = self.api_get(path, params=params)
        return rows_from(payload)

    def get_domains_stats(
        self,
        start_date: str,
        end_date: str,
        action: str = "allowed",
        customer_id: Optional[int] = None,
        location_id: Optional[int] = None,
        limit: int = 1000,
    ) -> List[Dict[str, Any]]:
        """Obtiene estadísticas de dominios / páginas para una acción ('allowed', 'blocked', 'bypassed')."""
        cid = customer_id or self.get_customer_id()
        if location_id:
            path = f"/users/{cid}/locations/{location_id}/stats/domains/{action}"
        else:
            path = f"/users/{cid}/stats/domains/{action}"

        params = {"start": start_date, "end": end_date, "limit": limit}
        payload = self.api_get(path, params=params)
        return rows_from(payload)

    def get_users_stats(
        self,
        start_date: str,
        end_date: str,
        action: str = "allowed",
        customer_id: Optional[int] = None,
        limit: int = 1000,
    ) -> List[Dict[str, Any]]:
        """Obtiene estadísticas de usuarios/IPs para una acción."""
        cid = customer_id or self.get_customer_id()
        path = f"/users/{cid}/stats/users/{action}"
        params = {"start": start_date, "end": end_date, "limit": limit}
        try:
            payload = self.api_get(path, params=params)
            return rows_from(payload)
        except Exception as e:
            logger.debug(f"Endpoint {path} no disponible: {e}")
            return []

    def get_history_page(
        self,
        date_str: str,
        action: str = "all",
        customer_id: Optional[int] = None,
        offset: int = 0,
        limit: int = API_PAGE_LIMIT,
    ) -> Dict[str, Any]:
        """Obtiene una página de historial detallado."""
        cid = customer_id or self.get_customer_id()
        path = f"/users/{cid}/history/{action}/{date_str}"
        return self.api_get(path, params={"offset": offset, "limit": limit, "order_dir": "asc"})
