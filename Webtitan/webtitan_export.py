#!/usr/bin/env python3
"""
Exporta reportes de WebTitan Cloud a Excel (.xlsx) para un rango de fechas.
Pensado para ejecucion automatica diaria (Task Scheduler / cron).

Autenticacion: OAuth 2.0 + PKCE contra
    https://<host>/restapi/oauth/authorize
con manejo automatico de tokens:
  - Primera ejecucion: autentica con usuario/contraseña y guarda los tokens.
  - Ejecuciones posteriores: usa el refresh_token (30 dias) para renovar
    el access_token (24h) sin necesitar la contraseña.
  - Si el refresh_token caduca, re-autentica con la contraseña guardada
    en la variable de entorno WEBTITAN_PASSWORD (o la pide por consola).

Ejemplos:
    # Primera vez (pide contraseña y guarda tokens):
    python webtitan_export.py --user wifi.bogota@empresa.com --report categorias --yesterday

    # Automatizado (usa tokens guardados, sin interaccion):
    python webtitan_export.py --user wifi.bogota@empresa.com --report historial --yesterday --action all

    # Rango manual:
    python webtitan_export.py --user wifi.bogota@empresa.com --report dominios \\
        --start 2026-07-01 --end 2026-07-31 --action blocked --limit 50
"""

import argparse
import base64
import datetime as dt
import getpass
import hashlib
import json
import os
import re
import secrets
import string
import sys
import urllib.parse

import pandas as pd
import requests

DEFAULT_HOST = "usa2-api.webtitancloud.com:8443"
CLIENT_ID = "2"
DEFAULT_TOKEN_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".webtitan_tokens.json"
)

REPORTS = {
    "resumen":     ("/users/{id}/stats", "rango"),
    "categorias":  ("/users/{id}/stats/categories/{action}", "rango"),
    "dominios":    ("/users/{id}/stats/domains/{action}", "rango"),
    "usuarios":    ("/users/{id}/stats/users/{action}", "rango"),
    "historial":   ("/users/{id}/history/{action}/{date}", "diario"),
    "trafico":     ("/users/{id}/stats/history/{days}", "dias"),
    "sede":        ("/users/{id}/locations/{locationid}/stats", "rango"),
    "sede-categorias": ("/users/{id}/locations/{locationid}/stats/categories/{action}", "rango"),
    "sede-dominios":   ("/users/{id}/locations/{locationid}/stats/domains/{action}", "rango"),
}


def random_string(n):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


def pkce_pair():
    verifier = random_string(128)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def jwt_claim(token, claim):
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get(claim)
    except Exception:
        return None


def jwt_expired(token, margin_seconds=300):
    exp = jwt_claim(token, "exp")
    if not exp:
        return True
    return dt.datetime.now(dt.timezone.utc).timestamp() >= (exp - margin_seconds)


# --- Token persistence ---

def save_tokens(token_file, access, refresh, username):
    data = {
        "access_token": access,
        "refresh_token": refresh,
        "username": username,
        "saved_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    with open(token_file, "w") as f:
        json.dump(data, f, indent=2)


def load_tokens(token_file):
    if not os.path.exists(token_file):
        return None
    with open(token_file) as f:
        return json.load(f)


# --- Auth flows ---

def authenticate_pkce(session, base, username, password, twofa=None):
    verifier, challenge = pkce_pair()
    params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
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
        sys.exit(
            f"No se obtuvo access_token (HTTP {r.status_code}).\n"
            f"Respuesta: {r.text[:500]}"
        )
    return access, refresh


def refresh_access_token(session, base, refresh_token):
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
    except Exception:
        pass
    return None


def get_valid_token(session, base, username, password, token_file, twofa=None):
    saved = load_tokens(token_file)
    if saved and saved.get("username") == username:
        at = saved.get("access_token")
        rt = saved.get("refresh_token")

        if at and not jwt_expired(at):
            print("Token guardado vigente.")
            return at

        if rt:
            print("access_token expirado; renovando con refresh_token...")
            result = refresh_access_token(session, base, rt)
            if result and result[0]:
                print("Token renovado exitosamente.")
                save_tokens(token_file, result[0], result[1], username)
                return result[0]
            print("refresh_token caducado o invalido; re-autenticando...")

    if not password:
        sys.exit(
            "Se requiere re-autenticar pero no hay contraseña disponible.\n"
            "Opciones:\n"
            "  1. Ejecutar manualmente para ingresar la contraseña.\n"
            "  2. Definir la variable de entorno WEBTITAN_PASSWORD.\n"
        )

    print("Autenticando con usuario/contraseña (PKCE)...")
    access, refresh = authenticate_pkce(session, base, username, password, twofa)
    if refresh:
        save_tokens(token_file, access, refresh, username)
        print("Tokens guardados para futuras ejecuciones.")
    else:
        print("AVISO: la API no devolvio refresh_token; habra que autenticar cada vez.")
        save_tokens(token_file, access, "", username)
    return access


# --- API ---

def api_get(session, base, path, token, params=None):
    r = session.get(
        f"{base}/restapi{path}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        params=params or {},
        timeout=120,
    )
    if r.status_code != 200:
        sys.exit(f"GET {path} -> HTTP {r.status_code}\n{r.text[:500]}")
    return r.json()


def rows_from(payload):
    data = payload.get("data", payload) if isinstance(payload, dict) else payload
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


def daterange(start, end):
    d = dt.date.fromisoformat(start)
    last = dt.date.fromisoformat(end)
    while d <= last:
        yield d.isoformat()
        d += dt.timedelta(days=1)


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--host", default=DEFAULT_HOST,
                    help=f"host:puerto de la API (def. {DEFAULT_HOST})")
    ap.add_argument("--user", required=True,
                    help="usuario (email) de WebTitan")
    ap.add_argument("--twofa",
                    help="codigo de 6 digitos si el usuario tiene 2FA")
    ap.add_argument("--report", required=True, choices=sorted(REPORTS),
                    help="reporte a exportar")
    ap.add_argument("--start",
                    help="fecha inicial YYYY-MM-DD")
    ap.add_argument("--end",
                    help="fecha final YYYY-MM-DD (debe ser anterior a hoy)")
    ap.add_argument("--yesterday", action="store_true",
                    help="equivale a --start=ayer --end=ayer (ideal para automatizacion diaria)")
    ap.add_argument("--action", default="all",
                    help="allowed | blocked | bypassed | all (segun el reporte)")
    ap.add_argument("--customer-id", type=int,
                    help="id del cliente (por defecto se toma del token JWT)")
    ap.add_argument("--location-id", type=int,
                    help="id de la sede, para los reportes 'sede*'")
    ap.add_argument("--days", type=int, default=30,
                    help="dias hacia atras para el reporte 'trafico'")
    ap.add_argument("--limit", type=int, default=1000,
                    help="numero de registros por pagina")
    ap.add_argument("--max-rows", type=int, default=150000,
                    help="maximo de filas a descargar en total (def. 150000, 0=sin limite)")
    ap.add_argument("--out",
                    help="archivo .xlsx de salida (por defecto se genera el nombre)")
    ap.add_argument("--out-dir", default=".",
                    help="directorio donde dejar los .xlsx generados")
    ap.add_argument("--insecure", action="store_true",
                    help="no validar el certificado TLS")
    ap.add_argument("--token-file", default=DEFAULT_TOKEN_FILE,
                    help="ruta del archivo de tokens persistidos")
    args = ap.parse_args()

    token_file = args.token_file

    if args.yesterday:
        ayer = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        args.start = ayer
        args.end = ayer

    path_tpl, mode = REPORTS[args.report]
    if mode in ("rango", "diario") and not (args.start and args.end):
        ap.error("--start y --end son obligatorios para este reporte (o usa --yesterday)")
    if "{locationid}" in path_tpl and not args.location_id:
        ap.error("--location-id es obligatorio para los reportes de sede")

    password = os.environ.get("WEBTITAN_PASSWORD")
    interactive = sys.stdin.isatty()
    if not password and interactive:
        password = getpass.getpass("Contraseña de WebTitan: ")

    base = f"https://{args.host}"
    session = requests.Session()
    session.verify = not args.insecure
    if args.insecure:
        requests.packages.urllib3.disable_warnings()

    token = get_valid_token(session, base, args.user, password, token_file, args.twofa)
    customer_id = args.customer_id or jwt_claim(token, "user_id")
    if not customer_id:
        sys.exit(
            "No se pudo determinar el id de cliente; pasalo con --customer-id\n"
            "(GET /restapi/users lista las cuentas visibles)."
        )
    print(f"Cliente id={customer_id}")

    rows = []
    if mode == "rango":
        path = path_tpl.format(
            id=customer_id, action=args.action, locationid=args.location_id,
        )
        payload = api_get(session, base, path, token,
                          {"start": args.start, "end": args.end, "limit": args.limit})
        rows = [{"desde": args.start, "hasta": args.end, **r} for r in rows_from(payload)]

    elif mode == "diario":
        max_rows = args.max_rows if args.max_rows > 0 else float("inf")
        stop = False
        for day in daterange(args.start, args.end):
            if stop:
                break
            offset, total = 0, None
            while True:
                path = path_tpl.format(
                    id=customer_id, action=args.action, date=day,
                )
                payload = api_get(session, base, path, token,
                                  {"offset": offset, "limit": args.limit, "order_dir": "asc"})
                page = rows_from(payload)
                rows.extend({"fecha": day, **r} for r in page)
                total = payload.get("total") if isinstance(payload, dict) else None
                offset += len(page)
                if len(rows) >= max_rows:
                    rows = rows[:int(max_rows)]
                    stop = True
                    break
                if not page or total is None or offset >= total:
                    break
            print(f"  {day}: {offset} registros (total acumulado: {len(rows)})")

    else:  # dias
        path = path_tpl.format(id=customer_id, days=args.days)
        rows = rows_from(api_get(session, base, path, token))

    if not rows:
        print("La consulta no devolvio registros.")
        sys.exit(0)

    df = pd.DataFrame(rows)
    if args.out:
        out = args.out
    else:
        name = f"webtitan_{args.report}_{args.start or args.days}_{args.end or ''}.xlsx".replace("__", "_")
        out = os.path.join(args.out_dir, name)

    meta = pd.DataFrame([
        {"parametro": "host", "valor": args.host},
        {"parametro": "reporte", "valor": args.report},
        {"parametro": "endpoint", "valor": "/restapi" + path_tpl},
        {"parametro": "cliente_id", "valor": customer_id},
        {"parametro": "accion", "valor": args.action},
        {"parametro": "desde", "valor": args.start},
        {"parametro": "hasta", "valor": args.end},
        {"parametro": "generado", "valor": dt.datetime.now().isoformat(timespec="seconds")},
    ])
    with pd.ExcelWriter(out, engine="openpyxl") as xl:
        df.to_excel(xl, sheet_name="Datos", index=False)
        meta.to_excel(xl, sheet_name="Parametros", index=False)
    print(f"Listo: {out} ({len(df)} filas)")


if __name__ == "__main__":
    main()
