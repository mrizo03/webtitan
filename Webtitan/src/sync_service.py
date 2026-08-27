import datetime as dt
import logging
from typing import Dict, List, Optional

from src.api_client import WebTitanClient
from src.config import API_PAGE_LIMIT, MAX_HISTORY_ROWS
from src.db import (
    delete_historial_por_fecha,
    insert_historial_batch,
    log_sync_end,
    log_sync_start,
    upsert_resumen_diario,
    upsert_sedes,
    upsert_stats_categorias,
    upsert_stats_dominios,
    upsert_stats_usuarios,
)

logger = logging.getLogger("webtitan.sync")


class SyncService:
    def __init__(self, client: Optional[WebTitanClient] = None):
        self.client = client or WebTitanClient()

    def sync_date(
        self,
        date_str: str,
        customer_id: Optional[int] = None,
        sync_history: bool = True,
        sync_stats: bool = True,
    ) -> Dict[str, int]:
        """
        Ejecuta la sincronización completa para una fecha específica (YYYY-MM-DD).
        """
        cid = customer_id or self.client.get_customer_id()
        logger.info(f"============================================================")
        logger.info(f" Iniciando sincronización WebTitan -> PostgreSQL")
        logger.info(f" Fecha: {date_str} | Cliente ID: {cid}")
        logger.info(f"============================================================")

        stats_summary = {
            "resumen": 0,
            "sedes": 0,
            "categorias": 0,
            "dominios": 0,
            "usuarios": 0,
            "historial": 0,
        }

        # 1. Sincronizar Resumen General Diario
        log_id_resumen = log_sync_start(date_str, "resumen_diario", cid)
        try:
            summary_data = self.client.get_summary_stats(date_str, date_str, cid)
            if summary_data:
                upsert_resumen_diario(summary_data, date_str, cid)
                stats_summary["resumen"] = 1
                logger.info(
                    f"Resumen general guardado: {summary_data.get('requests', 0)} solicitudes "
                    f"({summary_data.get('allowed', 0)} permitidas, {summary_data.get('blocked', 0)} bloqueadas)"
                )
                log_sync_end(log_id_resumen, 1, "SUCCESS", "Resumen diario actualizado.")
        except Exception as e:
            logger.warning(f"No se pudo sincronizar resumen general: {e}")
            log_sync_end(log_id_resumen, 0, "WARNING", str(e))

        # 2. Sincronizar Catálogo de Sedes / Zonas (si el endpoint responde)
        log_id_sedes = log_sync_start(date_str, "sedes", cid)
        try:
            sedes = self.client.get_locations(cid)
            if sedes:
                count = upsert_sedes(sedes, cid)
                stats_summary["sedes"] = count
                log_sync_end(log_id_sedes, count, "SUCCESS", f"{count} sedes sincronizadas.")
            else:
                log_sync_end(log_id_sedes, 0, "SUCCESS", "Sin sedes explícitas por endpoint (se deducen de historial).")
        except Exception as e:
            logger.warning(f"Error sincronizando sedes por API: {e}")
            log_sync_end(log_id_sedes, 0, "WARNING", str(e))

        # 3. Sincronizar Estadísticas Agregadas (Categorías, Dominios, Usuarios)
        if sync_stats:
            # A. CATEGORÍAS (allowed, blocked, bypassed)
            log_id_cat = log_sync_start(date_str, "stats_categorias", cid)
            total_cat = 0
            try:
                for action in ["allowed", "blocked", "bypassed"]:
                    try:
                        cat_rows = self.client.get_categories_stats(
                            start_date=date_str,
                            end_date=date_str,
                            action=action,
                            customer_id=cid,
                            limit=1000,
                        )
                        if cat_rows:
                            inserted = upsert_stats_categorias(
                                cat_rows, date_str, cid, sede_id=0, zona_nombre="Global", accion=action
                            )
                            total_cat += inserted
                    except Exception as ce:
                        logger.warning(f"Categorías {action} no disponibles: {ce}")

                stats_summary["categorias"] = total_cat
                log_sync_end(log_id_cat, total_cat, "SUCCESS", f"{total_cat} registros de categorías cargados.")
                logger.info(f"Categorías estadísticas sincronizadas: {total_cat} registros.")
            except Exception as e:
                logger.error(f"Error sincronizando estadísticas de categorías: {e}", exc_info=True)
                log_sync_end(log_id_cat, total_cat, "ERROR", str(e))

            # B. DOMINIOS (allowed, blocked, bypassed)
            log_id_dom = log_sync_start(date_str, "stats_dominios", cid)
            total_dom = 0
            try:
                for action in ["allowed", "blocked", "bypassed"]:
                    try:
                        dom_rows = self.client.get_domains_stats(
                            start_date=date_str,
                            end_date=date_str,
                            action=action,
                            customer_id=cid,
                            limit=1000,
                        )
                        if dom_rows:
                            inserted = upsert_stats_dominios(
                                dom_rows, date_str, cid, sede_id=0, zona_nombre="Global", accion=action
                            )
                            total_dom += inserted
                    except Exception as de:
                        logger.warning(f"Dominios {action} no disponibles: {de}")

                stats_summary["dominios"] = total_dom
                log_sync_end(log_id_dom, total_dom, "SUCCESS", f"{total_dom} registros de dominios cargados.")
                logger.info(f"Dominios estadísticos sincronizados: {total_dom} registros.")
            except Exception as e:
                logger.error(f"Error sincronizando estadísticas de dominios: {e}", exc_info=True)
                log_sync_end(log_id_dom, total_dom, "ERROR", str(e))

            # C. USUARIOS / IPS (allowed, blocked)
            log_id_usr = log_sync_start(date_str, "stats_usuarios", cid)
            total_usr = 0
            try:
                for action in ["allowed", "blocked"]:
                    usr_rows = self.client.get_users_stats(
                        start_date=date_str,
                        end_date=date_str,
                        action=action,
                        customer_id=cid,
                        limit=1000,
                    )
                    if usr_rows:
                        total_usr += upsert_stats_usuarios(
                            usr_rows, date_str, cid, sede_id=0, accion=action
                        )
                stats_summary["usuarios"] = total_usr
                log_sync_end(log_id_usr, total_usr, "SUCCESS", f"{total_usr} registros de usuarios cargados.")
            except Exception as e:
                logger.debug(f"Estadísticas de usuarios omitidas: {e}")
                log_sync_end(log_id_usr, total_usr, "SUCCESS", "Omitido o no disponible.")

        # 4. Sincronizar Historial Detallado de Consultas DNS (Paginado)
        if sync_history:
            log_id_hist = log_sync_start(date_str, "historial", cid)
            total_hist = 0
            try:
                logger.info(f"Iniciando descarga e inserción de historial para {date_str}...")
                delete_historial_por_fecha(date_str, cid)

                offset = 0
                limit = API_PAGE_LIMIT
                max_limit = MAX_HISTORY_ROWS if MAX_HISTORY_ROWS > 0 else float("inf")
                
                while True:
                    page_res = self.client.get_history_page(
                        date_str=date_str,
                        action="all",
                        customer_id=cid,
                        offset=offset,
                        limit=limit,
                    )
                    data_page = page_res.get("data", []) if isinstance(page_res, dict) else page_res
                    if not data_page:
                        break

                    inserted_page = insert_historial_batch(data_page, date_str, cid)
                    total_hist += inserted_page
                    total_api = page_res.get("total") if isinstance(page_res, dict) else None
                    offset += len(data_page)

                    if offset % 10000 == 0 or len(data_page) < limit or offset >= max_limit:
                        logger.info(f"Progreso historial {date_str}: {offset} / {total_api or '?'} registros procesados.")

                    if offset >= max_limit or total_api is None or offset >= total_api or len(data_page) < limit:
                        break

                stats_summary["historial"] = total_hist
                log_sync_end(log_id_hist, total_hist, "SUCCESS", f"{total_hist} registros históricos guardados.")
                logger.info(f"Historial completado: {total_hist} registros guardados en PostgreSQL.")
            except Exception as e:
                logger.error(f"Error sincronizando historial detallado: {e}", exc_info=True)
                log_sync_end(log_id_hist, total_hist, "ERROR", str(e))

        logger.info(f"============================================================")
        logger.info(f" Sincronización completada para {date_str}: {stats_summary}")
        logger.info(f"============================================================")
        return stats_summary
