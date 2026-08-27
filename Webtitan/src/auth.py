import base64
import datetime as dt
import hashlib
import json
import logging
import os
import re
import secrets
import string
import sys
import urllib.parse

from src.config import WEBTITAN_CLIENT_ID

logger = logging.getLogger("webtitan.auth")


def random_string(n: int) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def pkce_pair():
    verifier = random_string(128)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def jwt_claim(token: str, claim: str):
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get(claim)
    except Exception as e:
        logger.debug(f"Error decodificando JWT claim '{claim}': {e}")
        return None


def jwt_expired(token: str, margin_seconds: int = 300) -> bool:
    exp = jwt_claim(token, "exp")
    if not exp:
        return True
    now_ts = dt.datetime.now(dt.timezone.utc).timestamp()
    return now_ts >= (exp - margin_seconds)


def save_tokens(token_file: str, access: str, refresh: str, username: str):
    data = {
        "access_token": access,
        "refresh_token": refresh,
        "username": username,
        "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    try:
        with open(token_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        logger.info(f"Tokens actualizados y guardados en {token_file}")
    except Exception as e:
        logger.error(f"Error al guardar tokens en {token_file}: {e}")


def load_tokens(token_file: str):
    if not os.path.exists(token_file):
        logger.warning(f"Archivo de tokens no encontrado: {token_file}")
        return None
    try:
        with open(token_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Error leyendo archivo de tokens {token_file}: {e}")
        return None


def authenticate_pkce(session, base: str, username: str, password: str, twofa: str = None):
    verifier, challenge = pkce_pair()
    params = {
        "response_type": "code",
        "client_id": WEBTITAN_CLIENT_ID,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "state": random_string(40),
        "code_verifier": verifier,
        "redirect_uri": f"{base}/restapi/oauth/callback",
    }
    if twofa:
        params["code"] = twofa

    r = session.get(
        f"{base}/restapi/oauth/authorize",
        params=params,
        auth=(username, password),
        allow_redirects=True,
        timeout=60,
    )

    access = refresh = None
    try:
        body = r.json()
        access = body.get("access_token")
        refresh = body.get("refresh_token")
    except ValueError:
        pass

    if not access:
        for url in [resp.headers.get("Location", "") for resp in r.history] + [r.url]:
            m = re.search(r"access_token=([^&#]+)", url or "")
            if m:
                access = urllib.parse.unquote(m.group(1))
            m2 = re.search(r"refresh_token=([^&#]+)", url or "")
            if m2:
                refresh = urllib.parse.unquote(m2.group(1))

    if not access:
        raise RuntimeError(
            f"No se obtuvo access_token (HTTP {r.status_code}).\n"
            f"Respuesta: {r.text[:500]}"
        )
    return access, refresh


def refresh_access_token(session, base: str, refresh_token: str):
    try:
        r = session.post(
            f"{base}/restapi/token/refresh",
            json={"refresh_token": refresh_token},
            headers={"Accept": "application/json"},
            timeout=60,
        )
        if r.status_code == 200:
            body = r.json()
            return body.get("access_token"), body.get("refresh_token", refresh_token)
        else:
            logger.warning(f"Fallo al renovar token (HTTP {r.status_code}): {r.text[:300]}")
    except Exception as e:
        logger.error(f"Excepción al renovar access_token: {e}")
    return None


def get_valid_token(session, base: str, username: str, password: str, token_file: str, twofa: str = None) -> str:
    saved = load_tokens(token_file)
    if saved and (not username or saved.get("username") == username or not saved.get("username")):
        at = saved.get("access_token")
        rt = saved.get("refresh_token")
        actual_user = saved.get("username") or username

        if at and not jwt_expired(at):
            logger.info("Access token vigente en archivo de tokens.")
            return at

        if rt:
            logger.info("Access token expirado o por expirar; renovando con refresh_token...")
            result = refresh_access_token(session, base, rt)
            if result and result[0]:
                logger.info("Token renovado exitosamente.")
                save_tokens(token_file, result[0], result[1], actual_user)
                return result[0]
            logger.warning("Refresh token caducado o inválido; re-autenticando...")

    if not password:
        raise RuntimeError(
            "Se requiere re-autenticar pero no hay contraseña disponible.\n"
            "Opciones:\n"
            "  1. Ejecutar interactivamente para ingresar la contraseña.\n"
            "  2. Definir la variable de entorno WEBTITAN_PASSWORD en el archivo .env.\n"
        )

    logger.info("Autenticando con usuario/contraseña vía PKCE...")
    access, refresh = authenticate_pkce(session, base, username, password, twofa)
    if refresh:
        save_tokens(token_file, access, refresh, username)
        logger.info("Tokens guardados exitosamente para futuras ejecuciones.")
    else:
        logger.warning("La API no devolvió refresh_token; se requerirá autenticar cada vez.")
        save_tokens(token_file, access, "", username)
    return access

