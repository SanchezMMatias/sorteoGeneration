"""
db.py — Capa de persistencia PostgreSQL (Neon / cualquier Postgres)
====================================================================

Estrategia: almacena TODO el historial como un único documento JSONB
en la tabla `sorteo_historial` (id=1 siempre). Simple, sin migraciones
complejas, y perfectamente válido para este volumen de datos.

Schema:
    CREATE TABLE sorteo_historial (
        id         INTEGER PRIMARY KEY DEFAULT 1,
        data       JSONB NOT NULL,
        updated_at TIMESTAMPTZ DEFAULT NOW()
    );

Conexión: lee DATABASE_URL desde:
    1. st.secrets["DATABASE_URL"]  (Streamlit Cloud / Render con secrets)
    2. Variable de entorno DATABASE_URL
    3. Archivo .env local (via python-dotenv, solo en desarrollo)
"""

import os
import json
from typing import Any, Dict

# python-dotenv solo para desarrollo local; en producción no está instalado
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    import psycopg2
    from psycopg2.extras import Json as PgJson
    PSYCOPG2_AVAILABLE = True
except ImportError:
    PSYCOPG2_AVAILABLE = False


# ---------------------------------------------------------------------------
# Obtener DATABASE_URL
# ---------------------------------------------------------------------------

def _get_database_url() -> str:
    """
    Resuelve DATABASE_URL con prioridad:
      1. st.secrets (Streamlit Cloud / secrets manager)
      2. Variable de entorno
    """
    # Intentar desde st.secrets sin importar streamlit globalmente
    # (evita error si se usa el engine fuera de streamlit)
    try:
        import streamlit as st
        url = st.secrets.get("DATABASE_URL", "")
        if url:
            return url
    except Exception:
        pass

    url = os.environ.get("DATABASE_URL", "")
    if not url:
        raise RuntimeError(
            "DATABASE_URL no está configurada.\n"
            "  → Local: creá un archivo .env con DATABASE_URL=postgresql://...\n"
            "  → Render: agregala como variable de entorno en el dashboard.\n"
            "  → Streamlit Cloud: agregala en secrets.toml."
        )
    return url


# ---------------------------------------------------------------------------
# Conexión
# ---------------------------------------------------------------------------

def _get_conn():
    """Abre una nueva conexión a PostgreSQL. Cerrar después de usar."""
    if not PSYCOPG2_AVAILABLE:
        raise RuntimeError("psycopg2-binary no está instalado. Ejecutá: pip install psycopg2-binary")
    url = _get_database_url()
    return psycopg2.connect(url, connect_timeout=10)


# ---------------------------------------------------------------------------
# Inicialización del schema
# ---------------------------------------------------------------------------

def inicializar_db() -> None:
    """
    Crea la tabla si no existe. Seguro para llamar en cada arranque.
    """
    ddl = """
        CREATE TABLE IF NOT EXISTS sorteo_historial (
            id         INTEGER PRIMARY KEY DEFAULT 1,
            data       JSONB NOT NULL,
            updated_at TIMESTAMPTZ DEFAULT NOW()
        );
    """
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(ddl)
        conn.commit()


# ---------------------------------------------------------------------------
# Operaciones de lectura y escritura
# ---------------------------------------------------------------------------

def cargar_historial() -> Dict[str, Any]:
    """
    Lee el historial desde PostgreSQL.
    Si la tabla está vacía retorna la estructura inicial vacía.
    """
    inicializar_db()
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT data FROM sorteo_historial WHERE id = 1;")
            row = cur.fetchone()
    if row:
        return row[0]  # psycopg2 deserializa JSONB automáticamente a dict
    return _historial_vacio()


def guardar_historial(historial: Dict[str, Any]) -> None:
    """
    Persiste el historial en PostgreSQL (upsert sobre id=1).
    """
    sql = """
        INSERT INTO sorteo_historial (id, data, updated_at)
        VALUES (1, %s, NOW())
        ON CONFLICT (id) DO UPDATE
            SET data       = EXCLUDED.data,
                updated_at = NOW();
    """
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (PgJson(historial),))
        conn.commit()


def reset_historial() -> None:
    """Elimina el registro y vuelve a insertar el estado vacío."""
    with _get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sorteo_historial WHERE id = 1;")
        conn.commit()


# ---------------------------------------------------------------------------
# Estructura vacía (sin dependencia de sorteo_engine para evitar circular)
# ---------------------------------------------------------------------------

def _historial_vacio() -> Dict[str, Any]:
    return {
        "ciclo_actual": 1,
        "ronda_actual": 1,
        "personas": {},
        "rondas": [],
    }
