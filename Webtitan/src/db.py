import json
import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import psycopg2
from psycopg2.extras import Json, execute_values

from src.config import (
    BASE_DIR,
    DB_HOST,
    DB_NAME,
    DB_PASSWORD,
    DB_PORT,
    DB_USER,
)

logger = logging.getLogger("webtitan.db")


@contextmanager
def get_db_connection(dbname: Optional[str] = None):
    target_db = dbname or DB_NAME
    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=target_db,
        user=DB_USER,
        password=DB_PASSWORD,
    )
    try:
        yield conn
    finally:
        conn.close()


def ensure_database_exists():
    """Verifica si la base de datos existe en PostgreSQL; si no, la crea."""
    try:
        with get_db_connection(dbname="postgres") as conn:
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM pg_database WHERE lower(datname) = lower(%s);",
                    (DB_NAME,),
                )
                exists = cur.fetchone()
                if not exists:
                    logger.info(f"Creando base de datos '{DB_NAME}'...")
                    cur.execute(f'CREATE DATABASE "{DB_NAME}";')
                    logger.info(f"Base de datos '{DB_NAME}' creada con éxito.")
                else:
                    logger.info(f"Base de datos '{DB_NAME}' ya existe.")
    except Exception as e:
        logger.error(f"Error asegurando existencia de la base de datos '{DB_NAME}': {e}")
        raise


def init_db():
    """Ejecuta los scripts DDL schema.sql y views.sql para crear tablas e índices."""
    ensure_database_exists()
    schema_file = BASE_DIR / "sql" / "schema.sql"
    views_file = BASE_DIR / "sql" / "views.sql"

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            if schema_file.exists():
                logger.info("Aplicando esquema de tablas (schema.sql)...")
                cur.execute(schema_file.read_text(encoding="utf-8"))
            if views_file.exists():
                logger.info("Aplicando vistas analíticas (views.sql)...")
                cur.execute(views_file.read_text(encoding="utf-8"))
        conn.commit()
    logger.info("Inicialización de tablas y vistas completada exitosamente.")


# -----------------------------------------------------------------------------
# Funciones de Inserción / Upsert idempotentes
# -----------------------------------------------------------------------------

def upsert_sedes(sedes: List[Dict[str, Any]], cliente_id: int):
    """Guarda o actualiza el catálogo de sedes / zonas de WebTitan."""
    if not sedes:
        return 0

    tuples = []
    for s in sedes:
        sede_id = s.get("id") or s.get("location_id") or s.get("locationid") or None
        nombre = s.get("name") or s.get("location_name") or s.get("nombre") or s.get("location")
        if not nombre:
            continue
        ip = s.get("ip") or s.get("ip_address") or s.get("ip_red") or s.get("externalip") or ""
        desc = s.get("description") or s.get("desc") or ""
        tuples.append((sede_id, cliente_id, str(nombre).strip(), str(ip).strip(), str(desc).strip()))

    if not tuples:
        return 0

    query = """
        INSERT INTO webtitan_sedes (sede_id, cliente_id, nombre_sede, ip_red, descripcion)
        VALUES %s
        ON CONFLICT (cliente_id, nombre_sede) DO UPDATE SET
            sede_id = COALESCE(EXCLUDED.sede_id, webtitan_sedes.sede_id),
            ip_red = CASE WHEN EXCLUDED.ip_red != '' THEN EXCLUDED.ip_red ELSE webtitan_sedes.ip_red END,
            descripcion = CASE WHEN EXCLUDED.descripcion != '' THEN EXCLUDED.descripcion ELSE webtitan_sedes.descripcion END,
            actualizado_en = CURRENT_TIMESTAMP;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, query, tuples)
            # Asegurar que sede_id tome el valor de id si está nulo
            cur.execute(
                "UPDATE webtitan_sedes SET sede_id = id WHERE sede_id IS NULL AND cliente_id = %s;",
                (cliente_id,),
            )
        conn.commit()
    return len(tuples)


def upsert_resumen_diario(summary: Dict[str, Any], fecha: str, cliente_id: int):
    """Guarda o actualiza las métricas de resumen diario."""
    if not summary:
        return 0

    totales = summary.get("requests") or summary.get("total") or 0
    permitidas = summary.get("allowed") or 0
    bloqueadas = summary.get("blocked") or 0
    bypassed = summary.get("bypassed") or 0

    query = """
        INSERT INTO webtitan_resumen_diario 
            (fecha, cliente_id, solicitudes_totales, solicitudes_permitidas, solicitudes_bloqueadas, solicitudes_bypassed)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (fecha, cliente_id) DO UPDATE SET
            solicitudes_totales = EXCLUDED.solicitudes_totales,
            solicitudes_permitidas = EXCLUDED.solicitudes_permitidas,
            solicitudes_bloqueadas = EXCLUDED.solicitudes_bloqueadas,
            solicitudes_bypassed = EXCLUDED.solicitudes_bypassed;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (fecha, cliente_id, totales, permitidas, bloqueadas, bypassed))
        conn.commit()
    return 1


def upsert_stats_categorias(
    rows: List[Dict[str, Any]],
    fecha: str,
    cliente_id: int,
    sede_id: int = 0,
    zona_nombre: str = "Global",
    accion: str = "allowed",
):
    """Guarda o actualiza las estadísticas diarias por categoría."""
    if not rows:
        return 0

    tuples = []
    for r in rows:
        categoria = r.get("name") or r.get("category") or r.get("categoria") or r.get("valor") or "Desconocida"
        solicitudes = r.get("count") or r.get("requests") or r.get("solicitudes") or r.get("total") or 0
        bloque = r.get("bloque") or ""

        try:
            solicitudes = int(solicitudes)
        except (ValueError, TypeError):
            solicitudes = 0

        tuples.append((
            fecha,
            cliente_id,
            sede_id,
            zona_nombre,
            str(categoria).strip(),
            accion,
            solicitudes,
            str(bloque).strip(),
        ))

    if not tuples:
        return 0

    query = """
        INSERT INTO webtitan_stats_categorias 
            (fecha, cliente_id, sede_id, zona_nombre, categoria, accion, solicitudes, bloque)
        VALUES %s
        ON CONFLICT (fecha, cliente_id, sede_id, categoria, accion) DO UPDATE SET
            solicitudes = EXCLUDED.solicitudes,
            zona_nombre = EXCLUDED.zona_nombre,
            bloque = EXCLUDED.bloque;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, query, tuples)
        conn.commit()
    return len(tuples)


def upsert_stats_dominios(
    rows: List[Dict[str, Any]],
    fecha: str,
    cliente_id: int,
    sede_id: int = 0,
    zona_nombre: str = "Global",
    accion: str = "allowed",
):
    """Guarda o actualiza las estadísticas diarias por dominio/página."""
    if not rows:
        return 0

    tuples = []
    for r in rows:
        dominio = r.get("name") or r.get("domain") or r.get("dominio") or r.get("valor") or "Desconocido"
        solicitudes = r.get("count") or r.get("requests") or r.get("solicitudes") or r.get("total") or 0
        bloque = r.get("bloque") or ""

        try:
            solicitudes = int(solicitudes)
        except (ValueError, TypeError):
            solicitudes = 0

        tuples.append((
            fecha,
            cliente_id,
            sede_id,
            zona_nombre,
            str(dominio).strip(),
            accion,
            solicitudes,
            str(bloque).strip(),
        ))

    if not tuples:
        return 0

    query = """
        INSERT INTO webtitan_stats_dominios 
            (fecha, cliente_id, sede_id, zona_nombre, dominio, accion, solicitudes, bloque)
        VALUES %s
        ON CONFLICT (fecha, cliente_id, sede_id, dominio, accion) DO UPDATE SET
            solicitudes = EXCLUDED.solicitudes,
            zona_nombre = EXCLUDED.zona_nombre,
            bloque = EXCLUDED.bloque;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, query, tuples)
        conn.commit()
    return len(tuples)


def upsert_stats_usuarios(
    rows: List[Dict[str, Any]],
    fecha: str,
    cliente_id: int,
    sede_id: int = 0,
    accion: str = "allowed",
):
    """Guarda o actualiza estadísticas diarias por usuario/IP."""
    if not rows:
        return 0

    tuples = []
    for r in rows:
        usuario_ip = r.get("name") or r.get("user") or r.get("usuario") or r.get("ip") or r.get("valor") or "Desconocido"
        solicitudes = r.get("count") or r.get("requests") or r.get("solicitudes") or r.get("total") or 0

        try:
            solicitudes = int(solicitudes)
        except (ValueError, TypeError):
            solicitudes = 0

        tuples.append((
            fecha,
            cliente_id,
            sede_id,
            str(usuario_ip).strip(),
            accion,
            solicitudes,
        ))

    if not tuples:
        return 0

    query = """
        INSERT INTO webtitan_stats_usuarios 
            (fecha, cliente_id, sede_id, usuario_ip, accion, solicitudes)
        VALUES %s
        ON CONFLICT (fecha, cliente_id, sede_id, usuario_ip, accion) DO UPDATE SET
            solicitudes = EXCLUDED.solicitudes;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, query, tuples)
        conn.commit()
    return len(tuples)


def insert_historial_batch(
    rows: List[Dict[str, Any]],
    fecha: str,
    cliente_id: int,
    chunk_size: int = 2000,
):
    """Inserta registros en el historial detallado en lotes de alto rendimiento."""
    if not rows:
        return 0

    # 1. Asegurar catálogo de sedes previas y mapa de nombres -> sede_id
    zonas_set = {
        str(r.get("location") or r.get("location_name") or "").strip()
        for r in rows
        if r.get("location") or r.get("location_name")
    }
    if zonas_set:
        sedes_data = [{"name": z, "id": None} for z in zonas_set if z]
        upsert_sedes(sedes_data, cliente_id)

    sedes_map = {}
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT nombre_sede, COALESCE(sede_id, id) FROM webtitan_sedes WHERE cliente_id = %s;",
                (cliente_id,),
            )
            for r in cur.fetchall():
                sedes_map[r[0]] = r[1]

    tuples = []
    for r in rows:
        hora_texto = r.get("time") or ""
        usuario = r.get("user") or r.get("username") or ""
        ip_cliente = r.get("externalip") or r.get("ip") or r.get("client_ip") or ""
        ip_interna = r.get("internalip") or ""
        dominio = r.get("url") or r.get("domain") or r.get("host") or ""
        categoria = r.get("category") or r.get("categoria") or ""
        accion = r.get("action") or r.get("accion") or ""
        politica = r.get("policy") or ""
        regla = r.get("rule") or ""
        zona_nombre = str(r.get("location") or r.get("location_name") or "").strip()
        sede_id = sedes_map.get(zona_nombre) or r.get("location_id") or r.get("locationid") or None

        ts_consulta = None
        if hora_texto and len(hora_texto) >= 5:
            try:
                ts_consulta = f"{fecha} {hora_texto}"
            except Exception:
                ts_consulta = None

        tuples.append((
            fecha,
            ts_consulta,
            hora_texto,
            cliente_id,
            sede_id,
            zona_nombre,
            str(usuario),
            str(ip_cliente),
            str(ip_interna),
            str(dominio),
            str(categoria),
            str(accion),
            str(politica),
            str(regla),
            Json(r),
        ))

    query = """
        INSERT INTO webtitan_historial 
            (fecha, timestamp_consulta, hora_texto, cliente_id, sede_id, zona_nombre, usuario, ip_cliente, ip_interna, dominio, categoria, accion, politica, regla, raw_data)
        VALUES %s;
    """

    total_inserted = 0
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            for i in range(0, len(tuples), chunk_size):
                chunk = tuples[i : i + chunk_size]
                execute_values(cur, query, chunk, page_size=chunk_size)
                total_inserted += len(chunk)
        conn.commit()

    return total_inserted


def delete_historial_por_fecha(fecha: str, cliente_id: int):
    """Elimina historial previo de una fecha para evitar duplicados en re-procesamientos."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM webtitan_historial WHERE fecha = %s AND cliente_id = %s;",
                (fecha, cliente_id),
            )
        conn.commit()


# -----------------------------------------------------------------------------
# Control de Logs y Auditoría
# -----------------------------------------------------------------------------

def log_sync_start(fecha_proceso: str, tipo_reporte: str, cliente_id: int, sede_id: int = 0) -> int:
    query = """
        INSERT INTO webtitan_sync_log (fecha_proceso, tipo_reporte, cliente_id, sede_id, registros, estado, mensaje)
        VALUES (%s, %s, %s, %s, 0, 'IN_PROGRESS', 'Iniciando sincronización')
        RETURNING id;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (fecha_proceso, tipo_reporte, cliente_id, sede_id))
            log_id = cur.fetchone()[0]
        conn.commit()
    return log_id


def log_sync_end(log_id: int, registros: int, estado: str, mensaje: Optional[str] = None):
    query = """
        UPDATE webtitan_sync_log
        SET registros = %s,
            estado = %s,
            mensaje = %s,
            finalizado_en = CURRENT_TIMESTAMP
        WHERE id = %s;
    """
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (registros, estado, mensaje, log_id))
        conn.commit()
