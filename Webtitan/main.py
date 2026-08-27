#!/usr/bin/env python3
"""
Sincronizador Diario de WebTitan API a PostgreSQL.
Permite extraer métricas de navegación (categorías, páginas/dominios más consultados,
bloqueados, permitidos, sedes/zonas e historial detallado) y cargarlos a PostgreSQL.

Uso:
    # Sincronización automática de ayer (modo diario por defecto):
    python main.py --yesterday

    # Sincronización de una fecha específica:
    python main.py --date 2026-08-24

    # Sincronización de un rango de fechas:
    python main.py --start 2026-08-01 --end 2026-08-24

    # Inicializar la base de datos antes de ejecutar:
    python main.py --init-db --yesterday
"""

import argparse
import datetime as dt
import logging
import sys
from pathlib import Path

from src.config import LOGS_DIR
from src.db import init_db
from src.sync_service import SyncService


def setup_logger():
    today_str = dt.date.today().strftime("%Y%m%d")
    log_file = LOGS_DIR / f"sync_{today_str}.log"

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s]: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Consola
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Archivo
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    return root_logger


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--yesterday",
        action="store_true",
        help="Sincroniza los datos del día anterior (ideal para ejecución diaria programada)",
    )
    parser.add_argument(
        "--date",
        help="Fecha específica a sincronizar en formato YYYY-MM-DD",
    )
    parser.add_argument(
        "--start",
        help="Fecha inicial para rango en formato YYYY-MM-DD",
    )
    parser.add_argument(
        "--end",
        help="Fecha final para rango en formato YYYY-MM-DD",
    )
    parser.add_argument(
        "--customer-id",
        type=int,
        help="ID del cliente de WebTitan (opcional, se deduce del token JWT)",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Omitir la descarga del historial de peticiones detalladas",
    )
    parser.add_argument(
        "--no-stats",
        action="store_true",
        help="Omitir la descarga de estadísticas de categorías, dominios y usuarios",
    )
    parser.add_argument(
        "--init-db",
        action="store_true",
        help="Ejecutar inicialización de tablas y vistas en PostgreSQL antes de sincronizar",
    )

    args = parser.parse_args()
    logger = setup_logger()

    if args.init_db:
        logger.info("Inicializando esquema de base de datos...")
        init_db()

    # Determinar fechas a procesar
    sync_dates = []
    if args.yesterday:
        ayer = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        sync_dates = [ayer]
    elif args.date:
        sync_dates = [args.date]
    elif args.start and args.end:
        d = dt.date.fromisoformat(args.start)
        last = dt.date.fromisoformat(args.end)
        while d <= last:
            sync_dates.append(d.isoformat())
            d += dt.timedelta(days=1)
    else:
        # Por defecto si no se pasa argumento: procesar ayer
        ayer = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        logger.info(f"No se especificó fecha; ejecutando por defecto para el día de ayer: {ayer}")
        sync_dates = [ayer]

    logger.info(f"Fechas a procesar ({len(sync_dates)}): {sync_dates}")

    service = SyncService()
    total_records = 0

    for current_date in sync_dates:
        try:
            summary = service.sync_date(
                date_str=current_date,
                customer_id=args.customer_id,
                sync_history=not args.no_history,
                sync_stats=not args.no_stats,
            )
            day_total = sum(summary.values())
            total_records += day_total
            logger.info(f"Fecha {current_date} procesada con éxito. Total registros: {day_total}")
        except Exception as e:
            logger.error(f"Error procesando la fecha {current_date}: {e}", exc_info=True)

    logger.info(f"Proceso ETL completado. Registros totales procesados: {total_records}")


if __name__ == "__main__":
    main()

