import logging
import psycopg2
from src.config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fix_encoding")

def fix_mojibake(s: str) -> str:
    if not isinstance(s, str):
        return s
    for _ in range(2):
        if any(c in s for c in ('Ã', 'Â', 'â', 'ã', '\xad')):
            try:
                # Caso especial: soft hyphen \xad que a veces viene pegado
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
    # Limpiezas explícitas adicionales comunes
    replaces = {
        'BolÃ­var': 'Bolívar',
        'BolÃvar': 'Bolívar',
        'AndrÃ©s': 'Andrés',
        'FontibÃ³n': 'Fontibón',
        'BogotÃ¡': 'Bogotá',
        'NaciÃ³n': 'Nación',
        'EducaciÃ³n': 'Educación',
        'ComisiÃ³n': 'Comisión',
        'AdministraciÃ³n': 'Administración',
        'InformaciÃ³n': 'Información',
        'TecnologÃ­a': 'Tecnología',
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

def main():
    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )
    conn.autocommit = False

    try:
        with conn.cursor() as cur:
            # 1. Corregir webtitan_sedes
            logger.info("Corrigiendo nombres en webtitan_sedes...")
            cur.execute("SELECT id, nombre_sede FROM webtitan_sedes;")
            sedes = cur.fetchall()
            for sid, sname in sedes:
                fixed_name = fix_mojibake(sname)
                if fixed_name != sname:
                    logger.info(f"Sede {sid}: '{sname}' -> '{fixed_name}'")
                    # Verificar si fixed_name ya existe para evitar conflicto de unique constraint
                    cur.execute("SELECT id FROM webtitan_sedes WHERE nombre_sede = %s AND id != %s;", (fixed_name, sid))
                    existing = cur.fetchone()
                    if existing:
                        # Si ya existía, actualizar historial para apuntar al existente y borrar el duplicado
                        cur.execute("UPDATE webtitan_historial SET sede_id = %s, zona_nombre = %s WHERE zona_nombre = %s;", (existing[0], fixed_name, sname))
                        cur.execute("DELETE FROM webtitan_sedes WHERE id = %s;", (sid,))
                    else:
                        cur.execute("UPDATE webtitan_sedes SET nombre_sede = %s WHERE id = %s;", (fixed_name, sid))
            conn.commit()

            # 2. Corregir webtitan_historial (zonas, categorías, políticas)
            logger.info("Corrigiendo zona_nombre en webtitan_historial...")
            cur.execute("""
                UPDATE webtitan_historial h
                SET zona_nombre = s.nombre_sede,
                    sede_id = s.sede_id
                FROM webtitan_sedes s
                WHERE (h.zona_nombre LIKE '%Ã%' OR h.zona_nombre LIKE '%Â%')
                  AND (
                      h.zona_nombre = replace(replace(replace(s.nombre_sede, 'í', 'Ã­'), 'é', 'Ã©'), 'ó', 'Ã³')
                      OR s.nombre_sede ILIKE '%Bolívar%' AND h.zona_nombre ILIKE '%Bol%'
                      OR s.nombre_sede ILIKE '%Andrés%' AND h.zona_nombre ILIKE '%Andr%'
                      OR s.nombre_sede ILIKE '%Fontibón%' AND h.zona_nombre ILIKE '%Fontib%'
                  );
            """)
            updated_hist = cur.rowcount
            logger.info(f"Actualizadas {updated_hist} filas en webtitan_historial (zona_nombre).")

            # Corregir categorías o políticas si contienen caracteres mojibake
            cur.execute("""
                UPDATE webtitan_historial
                SET politica = replace(politica, 'BogotÃ¡', 'Bogotá')
                WHERE politica LIKE '%BogotÃ¡%';
            """)
            conn.commit()

            # 3. Corregir webtitan_stats_categorias
            logger.info("Corrigiendo webtitan_stats_categorias...")
            cur.execute("""
                UPDATE webtitan_stats_categorias
                SET zona_nombre = replace(replace(replace(zona_nombre, 'Ã­', 'í'), 'Ã©', 'é'), 'Ã³', 'ó')
                WHERE zona_nombre LIKE '%Ã%';
            """)
            conn.commit()

            # 4. Corregir webtitan_stats_dominios
            logger.info("Corrigiendo webtitan_stats_dominios...")
            cur.execute("""
                UPDATE webtitan_stats_dominios
                SET zona_nombre = replace(replace(replace(zona_nombre, 'Ã­', 'í'), 'Ã©', 'é'), 'Ã³', 'ó')
                WHERE zona_nombre LIKE '%Ã%';
            """)
            conn.commit()

        logger.info("¡Limpieza y corrección de caracteres y tildes completada con éxito!")
    except Exception as e:
        conn.rollback()
        logger.error(f"Error durante la corrección: {e}", exc_info=True)
    finally:
        conn.close()

if __name__ == "__main__":
    main()

