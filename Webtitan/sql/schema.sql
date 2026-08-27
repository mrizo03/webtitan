-- =============================================================================
-- Esquema de Base de Datos para WebTitan en PostgreSQL
-- Base de datos objetivo: Webtitan
-- =============================================================================

-- 1. Tabla de Sedes / Zonas / Ubicaciones
CREATE TABLE IF NOT EXISTS webtitan_sedes (
    id SERIAL PRIMARY KEY,
    sede_id INT,
    cliente_id INT NOT NULL,
    nombre_sede VARCHAR(255) NOT NULL,
    ip_red VARCHAR(255),
    descripcion TEXT,
    actualizado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_sede_cliente_nombre UNIQUE (cliente_id, nombre_sede)
);

CREATE INDEX IF NOT EXISTS idx_webtitan_sedes_cliente ON webtitan_sedes(cliente_id);
CREATE INDEX IF NOT EXISTS idx_webtitan_sedes_nombre ON webtitan_sedes(nombre_sede);

-- 2. Tabla de Estadísticas de Categorías (Global y por Sede)
CREATE TABLE IF NOT EXISTS webtitan_stats_categorias (
    id BIGSERIAL PRIMARY KEY,
    fecha DATE NOT NULL,
    cliente_id INT NOT NULL,
    sede_id INT NOT NULL DEFAULT 0, -- 0 = Global / Consolidado
    zona_nombre VARCHAR(255) DEFAULT 'Global',
    categoria VARCHAR(255) NOT NULL,
    accion VARCHAR(50) NOT NULL, -- 'allowed', 'blocked', 'bypassed', 'all'
    solicitudes BIGINT NOT NULL DEFAULT 0,
    bloque VARCHAR(100),
    creado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_stats_categorias UNIQUE (fecha, cliente_id, sede_id, categoria, accion)
);

CREATE INDEX IF NOT EXISTS idx_stats_cat_fecha ON webtitan_stats_categorias(fecha);
CREATE INDEX IF NOT EXISTS idx_stats_cat_cliente ON webtitan_stats_categorias(cliente_id);
CREATE INDEX IF NOT EXISTS idx_stats_cat_sede ON webtitan_stats_categorias(sede_id);
CREATE INDEX IF NOT EXISTS idx_stats_cat_accion ON webtitan_stats_categorias(accion);
CREATE INDEX IF NOT EXISTS idx_stats_cat_categoria ON webtitan_stats_categorias(categoria);

-- 3. Tabla de Estadísticas de Dominios / Páginas (Global y por Sede)
CREATE TABLE IF NOT EXISTS webtitan_stats_dominios (
    id BIGSERIAL PRIMARY KEY,
    fecha DATE NOT NULL,
    cliente_id INT NOT NULL,
    sede_id INT NOT NULL DEFAULT 0, -- 0 = Global / Consolidado
    zona_nombre VARCHAR(255) DEFAULT 'Global',
    dominio VARCHAR(500) NOT NULL,
    accion VARCHAR(50) NOT NULL, -- 'allowed', 'blocked', 'bypassed', 'all'
    solicitudes BIGINT NOT NULL DEFAULT 0,
    bloque VARCHAR(100),
    creado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_stats_dominios UNIQUE (fecha, cliente_id, sede_id, dominio, accion)
);

CREATE INDEX IF NOT EXISTS idx_stats_dom_fecha ON webtitan_stats_dominios(fecha);
CREATE INDEX IF NOT EXISTS idx_stats_dom_cliente ON webtitan_stats_dominios(cliente_id);
CREATE INDEX IF NOT EXISTS idx_stats_dom_sede ON webtitan_stats_dominios(sede_id);
CREATE INDEX IF NOT EXISTS idx_stats_dom_accion ON webtitan_stats_dominios(accion);
CREATE INDEX IF NOT EXISTS idx_stats_dom_dominio ON webtitan_stats_dominios(dominio);

-- 4. Tabla de Estadísticas de Usuarios / IPs
CREATE TABLE IF NOT EXISTS webtitan_stats_usuarios (
    id BIGSERIAL PRIMARY KEY,
    fecha DATE NOT NULL,
    cliente_id INT NOT NULL,
    sede_id INT NOT NULL DEFAULT 0,
    usuario_ip VARCHAR(255) NOT NULL,
    accion VARCHAR(50) NOT NULL,
    solicitudes BIGINT NOT NULL DEFAULT 0,
    creado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_stats_usuarios UNIQUE (fecha, cliente_id, sede_id, usuario_ip, accion)
);

CREATE INDEX IF NOT EXISTS idx_stats_usr_fecha ON webtitan_stats_usuarios(fecha);
CREATE INDEX IF NOT EXISTS idx_stats_usr_cliente ON webtitan_stats_usuarios(cliente_id);

-- 5. Tabla de Resumen Diario General
CREATE TABLE IF NOT EXISTS webtitan_resumen_diario (
    id SERIAL PRIMARY KEY,
    fecha DATE NOT NULL,
    cliente_id INT NOT NULL,
    solicitudes_totales BIGINT NOT NULL DEFAULT 0,
    solicitudes_permitidas BIGINT NOT NULL DEFAULT 0,
    solicitudes_bloqueadas BIGINT NOT NULL DEFAULT 0,
    solicitudes_bypassed BIGINT NOT NULL DEFAULT 0,
    creado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_resumen_diario UNIQUE (fecha, cliente_id)
);

CREATE INDEX IF NOT EXISTS idx_resumen_fecha ON webtitan_resumen_diario(fecha);

-- 6. Tabla de Historial Detallado de Consultas DNS
CREATE TABLE IF NOT EXISTS webtitan_historial (
    id BIGSERIAL PRIMARY KEY,
    fecha DATE NOT NULL,
    timestamp_consulta TIMESTAMP WITH TIME ZONE,
    hora_texto VARCHAR(50),
    cliente_id INT NOT NULL,
    sede_id INT,
    zona_nombre VARCHAR(255),
    usuario VARCHAR(255),
    ip_cliente VARCHAR(100),
    ip_interna VARCHAR(100),
    dominio VARCHAR(500),
    categoria VARCHAR(255),
    accion VARCHAR(50), -- 'allowed', 'blocked', 'bypassed'
    politica VARCHAR(255),
    regla VARCHAR(255),
    raw_data JSONB,
    creado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_historial_fecha ON webtitan_historial(fecha);
CREATE INDEX IF NOT EXISTS idx_historial_cliente ON webtitan_historial(cliente_id);
CREATE INDEX IF NOT EXISTS idx_historial_zona ON webtitan_historial(zona_nombre);
CREATE INDEX IF NOT EXISTS idx_historial_accion ON webtitan_historial(accion);
CREATE INDEX IF NOT EXISTS idx_historial_dominio ON webtitan_historial(dominio);
CREATE INDEX IF NOT EXISTS idx_historial_categoria ON webtitan_historial(categoria);

-- 7. Tabla de Control y Auditoría de Sincronizaciones Diarias
CREATE TABLE IF NOT EXISTS webtitan_sync_log (
    id SERIAL PRIMARY KEY,
    fecha_proceso DATE NOT NULL,
    tipo_reporte VARCHAR(100) NOT NULL,
    cliente_id INT NOT NULL,
    sede_id INT DEFAULT 0,
    registros INT NOT NULL DEFAULT 0,
    estado VARCHAR(50) NOT NULL, -- 'SUCCESS', 'ERROR', 'IN_PROGRESS'
    mensaje TEXT,
    iniciado_en TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    finalizado_en TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_sync_log_fecha ON webtitan_sync_log(fecha_proceso);
CREATE INDEX IF NOT EXISTS idx_sync_log_estado ON webtitan_sync_log(estado);
