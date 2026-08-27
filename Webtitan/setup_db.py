#!/usr/bin/env python3
"""
Script de inicialización de Base de Datos para WebTitan en PostgreSQL.
Verifica que la base de datos 'Webtitan' exista, y aplica los scripts DDL
de tablas (schema.sql) y vistas analíticas (views.sql).
"""

import logging
import sys

from src.db import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)

logger = logging.getLogger("setup_db")

if __name__ == "__main__":
    logger.info("Iniciando verificación y configuración de base de datos PostgreSQL...")
    try:
        init_db()
        logger.info("¡Base de datos y tablas inicializadas correctamente!")
    except Exception as e:
        logger.critical(f"Error fatal inicializando la base de datos: {e}", exc_info=True)
        sys.exit(1)

