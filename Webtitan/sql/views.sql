-- =============================================================================
-- Vistas Analíticas para Reportes e Informes (WebTitan)
-- =============================================================================

DROP VIEW IF EXISTS v_tendencias_navegacion CASCADE;
DROP VIEW IF EXISTS v_paginas_mas_consultadas CASCADE;
DROP VIEW IF EXISTS v_top_paginas_bloqueadas CASCADE;
DROP VIEW IF EXISTS v_top_paginas_permitidas CASCADE;
DROP VIEW IF EXISTS v_resumen_categorias_por_zona CASCADE;
DROP VIEW IF EXISTS v_stats_categorias_globales CASCADE;
DROP VIEW IF EXISTS v_stats_dominios_globales CASCADE;

-- 1. Vista: Tendencias de Navegación por Zona y Categoría (Archivos / Solicitudes)
-- Replica exactamente la estructura del informe de tendencias de navegación (Ilustración 157)
CREATE VIEW v_tendencias_navegacion AS
SELECT 
    fecha,
    cliente_id,
    COALESCE(NULLIF(zona_nombre, ''), 'Sin Zona Asignada')::VARCHAR(255) AS "Zona",
    categoria::VARCHAR(255) AS "Archivos",
    COUNT(*) AS "Solicitudes",
    COUNT(*) FILTER (WHERE accion = 'allowed') AS "Solicitudes_Permitidas",
    COUNT(*) FILTER (WHERE accion = 'blocked') AS "Solicitudes_Bloqueadas"
FROM webtitan_historial
GROUP BY fecha, cliente_id, COALESCE(NULLIF(zona_nombre, ''), 'Sin Zona Asignada'), categoria
ORDER BY fecha DESC, "Zona" ASC, "Solicitudes" DESC;

-- 2. Vista: Páginas / Dominios Más Consultados por Zona y Cliente
CREATE VIEW v_paginas_mas_consultadas AS
SELECT 
    fecha,
    cliente_id,
    COALESCE(NULLIF(zona_nombre, ''), 'Global')::VARCHAR(255) AS "Zona",
    dominio::VARCHAR(500) AS "Dominio",
    COUNT(*) AS "Total_Solicitudes",
    COUNT(*) FILTER (WHERE accion = 'allowed') AS "Permitidas",
    COUNT(*) FILTER (WHERE accion = 'blocked') AS "Bloqueadas"
FROM webtitan_historial
GROUP BY fecha, cliente_id, COALESCE(NULLIF(zona_nombre, ''), 'Global'), dominio
ORDER BY fecha DESC, "Total_Solicitudes" DESC;

-- 3. Vista: Top Páginas Bloqueadas por Zona
CREATE VIEW v_top_paginas_bloqueadas AS
SELECT 
    fecha,
    cliente_id,
    COALESCE(NULLIF(zona_nombre, ''), 'Global')::VARCHAR(255) AS "Zona",
    dominio::VARCHAR(500) AS "Dominio",
    categoria::VARCHAR(255) AS "Categoria",
    COUNT(*) AS "Solicitudes_Bloqueadas"
FROM webtitan_historial
WHERE accion = 'blocked'
GROUP BY fecha, cliente_id, COALESCE(NULLIF(zona_nombre, ''), 'Global'), dominio, categoria
ORDER BY fecha DESC, "Solicitudes_Bloqueadas" DESC;

-- 4. Vista: Top Páginas Permitidas por Zona
CREATE VIEW v_top_paginas_permitidas AS
SELECT 
    fecha,
    cliente_id,
    COALESCE(NULLIF(zona_nombre, ''), 'Global')::VARCHAR(255) AS "Zona",
    dominio::VARCHAR(500) AS "Dominio",
    categoria::VARCHAR(255) AS "Categoria",
    COUNT(*) AS "Solicitudes_Permitidas"
FROM webtitan_historial
WHERE accion = 'allowed'
GROUP BY fecha, cliente_id, COALESCE(NULLIF(zona_nombre, ''), 'Global'), dominio, categoria
ORDER BY fecha DESC, "Solicitudes_Permitidas" DESC;

-- 5. Vista: Categorías Permitidas vs Bloqueadas por Zona
CREATE VIEW v_resumen_categorias_por_zona AS
SELECT 
    fecha,
    cliente_id,
    COALESCE(NULLIF(zona_nombre, ''), 'Global')::VARCHAR(255) AS "Zona",
    categoria::VARCHAR(255) AS "Categoria",
    COUNT(*) FILTER (WHERE accion = 'allowed') AS "Permitidas",
    COUNT(*) FILTER (WHERE accion = 'blocked') AS "Bloqueadas",
    COUNT(*) FILTER (WHERE accion = 'bypassed') AS "Omitidas",
    COUNT(*) AS "Total_Solicitudes"
FROM webtitan_historial
GROUP BY fecha, cliente_id, COALESCE(NULLIF(zona_nombre, ''), 'Global'), categoria
ORDER BY fecha DESC, "Total_Solicitudes" DESC;

-- 6. Vista: Resumen Global de Categorías (Desde la tabla de estadísticas de API)
CREATE VIEW v_stats_categorias_globales AS
SELECT 
    fecha,
    cliente_id,
    categoria AS "Categoria",
    accion AS "Accion",
    solicitudes AS "Solicitudes"
FROM webtitan_stats_categorias
ORDER BY fecha DESC, solicitudes DESC;

-- 7. Vista: Resumen Global de Dominios (Desde la tabla de estadísticas de API)
CREATE VIEW v_stats_dominios_globales AS
SELECT 
    fecha,
    cliente_id,
    dominio AS "Dominio",
    accion AS "Accion",
    solicitudes AS "Solicitudes"
FROM webtitan_stats_dominios
ORDER BY fecha DESC, solicitudes DESC;
