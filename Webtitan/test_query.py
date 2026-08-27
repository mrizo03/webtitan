import psycopg2
import pandas as pd
from src.config import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD

def main():
    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )

    print("\n==================================================================")
    print(" 1. VISTA: TENDENCIAS DE NAVEGACIÓN (ZONAS Y CATEGORÍAS)")
    print("==================================================================")
    df1 = pd.read_sql('SELECT fecha, "Zona", "Archivos", "Solicitudes", "Solicitudes_Permitidas", "Solicitudes_Bloqueadas" FROM v_tendencias_navegacion LIMIT 15;', conn)
    print(df1.to_string(index=False))

    print("\n==================================================================")
    print(" 2. VISTA: TOP PÁGINAS MÁS CONSULTADAS")
    print("==================================================================")
    df2 = pd.read_sql('SELECT fecha, "Zona", "Dominio", "Total_Solicitudes", "Permitidas", "Bloqueadas" FROM v_paginas_mas_consultadas LIMIT 15;', conn)
    print(df2.to_string(index=False))

    print("\n==================================================================")
    print(" 3. VISTA: TOP PÁGINAS BLOQUEADAS")
    print("==================================================================")
    df3 = pd.read_sql('SELECT fecha, "Zona", "Dominio", "Categoria", "Solicitudes_Bloqueadas" FROM v_top_paginas_bloqueadas LIMIT 10;', conn)
    print(df3.to_string(index=False))

    print("\n==================================================================")
    print(" 4. VISTA: TOP PÁGINAS PERMITIDAS")
    print("==================================================================")
    df4 = pd.read_sql('SELECT fecha, "Zona", "Dominio", "Categoria", "Solicitudes_Permitidas" FROM v_top_paginas_permitidas LIMIT 10;', conn)
    print(df4.to_string(index=False))

    print("\n==================================================================")
    print(" 5. RESUMEN DE TABLAS EN BD WEBTITAN")
    print("==================================================================")
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM webtitan_historial;")
    cnt_hist = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM webtitan_sedes;")
    cnt_sedes = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM webtitan_stats_categorias;")
    cnt_cat = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM webtitan_stats_dominios;")
    cnt_dom = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM webtitan_resumen_diario;")
    cnt_res = cur.fetchone()[0]

    print(f"Total registros en webtitan_historial:        {cnt_hist:,}")
    print(f"Total sedes/zonas en webtitan_sedes:          {cnt_sedes:,}")
    print(f"Total categorías en webtitan_stats_categorias:{cnt_cat:,}")
    print(f"Total dominios en webtitan_stats_dominios:    {cnt_dom:,}")
    print(f"Total días en webtitan_resumen_diario:        {cnt_res:,}")

    conn.close()

if __name__ == "__main__":
    main()

