"""
app.py — Sorteo de Roles (Streamlit)
=====================================
Reglas:
  ✓ Una persona no repite el mismo rol en el mismo ciclo.
  ✓ Una persona no tiene más de un rol por ronda.
  ✓ Selección ponderada: menos aparecidos tienen más probabilidad.
  ✓ Ciclo se reinicia cuando todos pasaron por todos los roles.
  ✓ Persistencia en PostgreSQL (Neon) vía db.py.
"""

import json
import time
import random
import streamlit as st
import pandas as pd
from db import reset_historial
from sorteo_engine import (
    cargar_historial,
    guardar_historial,
    inicializar_personas,
    ejecutar_ronda,
    estadisticas_personas,
    ultimas_rondas,
    ROLES,
)

# ─── Config ────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Sorteo de Roles",
    page_icon="🎲",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── CSS ───────────────────────────────────────────────────────────────────────
st.markdown(
    """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;900&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* Fondo oscuro */
.stApp {
    background: linear-gradient(135deg, #0f0c29 0%, #1a1a2e 50%, #16213e 100%);
    color: #e2e8f0;
}

/* Sidebar */
section[data-testid="stSidebar"] {
    background: rgba(255,255,255,0.05);
    border-right: 1px solid rgba(255,255,255,0.1);
}

/* Tarjetas de roles */
.role-card {
    background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 16px;
    padding: 24px 20px;
    text-align: center;
    backdrop-filter: blur(10px);
    transition: transform 0.3s ease, box-shadow 0.3s ease;
    margin-bottom: 12px;
    animation: slideIn 0.5s ease forwards;
}

.role-card:hover {
    transform: translateY(-4px);
    box-shadow: 0 12px 40px rgba(0,0,0,0.4);
}

@keyframes slideIn {
    from { opacity: 0; transform: translateY(20px); }
    to   { opacity: 1; transform: translateY(0); }
}

.role-emoji { font-size: 2.4rem; margin-bottom: 8px; }
.role-title {
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.15em;
    text-transform: uppercase;
    color: #94a3b8;
    margin-bottom: 6px;
}
.role-name {
    font-size: 1.3rem;
    font-weight: 700;
    color: #f1f5f9;
}

/* Badge de ciclo */
.badge-ciclo {
    display: inline-block;
    background: linear-gradient(90deg, #6366f1, #8b5cf6);
    color: white;
    font-size: 0.75rem;
    font-weight: 700;
    padding: 4px 14px;
    border-radius: 999px;
    letter-spacing: 0.08em;
}

/* Botón de sorteo */
div.stButton > button {
    width: 100%;
    background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
    color: white;
    border: none;
    border-radius: 12px;
    padding: 14px 0;
    font-size: 1.1rem;
    font-weight: 700;
    letter-spacing: 0.05em;
    cursor: pointer;
    transition: all 0.3s ease;
    box-shadow: 0 4px 20px rgba(99, 102, 241, 0.4);
}
div.stButton > button:hover {
    transform: translateY(-2px);
    box-shadow: 0 8px 30px rgba(99, 102, 241, 0.6);
}

/* Reset button */
div[data-testid="stButton"].reset-btn > button {
    background: rgba(239, 68, 68, 0.15);
    color: #f87171;
    border: 1px solid rgba(239, 68, 68, 0.3);
    box-shadow: none;
}

/* Alerta ciclo reiniciado */
.ciclo-alert {
    background: linear-gradient(90deg, rgba(251,191,36,0.15), rgba(245,158,11,0.1));
    border: 1px solid rgba(251,191,36,0.4);
    border-radius: 12px;
    padding: 14px 20px;
    color: #fde68a;
    font-weight: 600;
    font-size: 0.95rem;
    margin: 12px 0;
    text-align: center;
}

/* Tabla historial */
.historial-row {
    background: rgba(255,255,255,0.04);
    border-radius: 8px;
    padding: 10px 16px;
    margin-bottom: 6px;
    font-size: 0.85rem;
    border-left: 3px solid #6366f1;
}

/* Colores por rol */
.ing  { border-left-color: #60a5fa; }
.ana  { border-left-color: #34d399; }
.qa   { border-left-color: #f87171; }
.sop  { border-left-color: #fbbf24; }

h1, h2, h3 { color: #f1f5f9 !important; }

.section-header {
    font-size: 0.7rem;
    font-weight: 700;
    letter-spacing: 0.2em;
    text-transform: uppercase;
    color: #64748b;
    margin: 20px 0 10px;
}
</style>
""",
    unsafe_allow_html=True,
)

# ─── Constantes de presentación ────────────────────────────────────────────────
ROLE_EMOJIS = {
    "Ingeniero": "⚙️",
    "Analista":  "📊",
    "QA":        "🧪",
    "Soporte":   "🎧",
}
ROLE_COLORS = {
    "Ingeniero": "#60a5fa",
    "Analista":  "#34d399",
    "QA":        "#f87171",
    "Soporte":   "#fbbf24",
}

# ─── Estado de sesión ──────────────────────────────────────────────────────────
if "historial" not in st.session_state:
    try:
        st.session_state.historial = cargar_historial()
    except RuntimeError as e:
        st.error(
            f"**Error de conexión a la base de datos.**\n\n{e}"
        )
        st.stop()
if "ultimo_sorteo" not in st.session_state:
    st.session_state.ultimo_sorteo = None
if "personas_cargadas" not in st.session_state:
    st.session_state.personas_cargadas = bool(st.session_state.historial["personas"])

historial = st.session_state.historial

# ═══════════════════════════════════════════════════════════════════════════════
# SIDEBAR
# ═══════════════════════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("## 🎲 Sorteo de Roles")
    st.markdown("---")

    # ── Cargar personas ──────────────────────────────────────────────────────
    st.markdown('<p class="section-header">📂 Cargar personas</p>', unsafe_allow_html=True)
    uploaded = st.file_uploader(
        "Archivo JSON de personas",
        type=["json"],
        help='Formato: [{"nombre": "Juan", "apellido": "Pérez"}, ...]',
    )

    if uploaded:
        try:
            personas_json = json.load(uploaded)
            if not isinstance(personas_json, list):
                st.error("❌ El archivo debe ser una lista JSON.")
            elif not all("nombre" in p and "apellido" in p for p in personas_json):
                st.error('❌ Cada persona debe tener "nombre" y "apellido".')
            else:
                historial = inicializar_personas(personas_json, historial)
                guardar_historial(historial)
                st.session_state.historial = historial
                st.session_state.personas_cargadas = True
                st.success(f"✅ {len(personas_json)} personas cargadas.")
        except json.JSONDecodeError:
            st.error("❌ JSON inválido. Revisá el formato.")

    # ── Estadísticas de estado ───────────────────────────────────────────────
    if historial["personas"]:
        st.markdown("---")
        st.markdown('<p class="section-header">📈 Estado actual</p>', unsafe_allow_html=True)
        n_personas = len(historial["personas"])
        ciclo = historial["ciclo_actual"]
        ronda = historial["ronda_actual"]

        col1, col2 = st.columns(2)
        col1.metric("Ciclo", ciclo)
        col2.metric("Ronda", ronda)
        st.metric("Personas", n_personas)

        # Barra de progreso del ciclo
        roles_completos = sum(
            1 for datos in historial["personas"].values()
            if set(datos["roles_en_ciclo"]) >= set(ROLES)
        )
        pct = roles_completos / n_personas if n_personas else 0
        st.progress(pct, text=f"{roles_completos}/{n_personas} completaron el ciclo")

    # ── Reset ────────────────────────────────────────────────────────────────
    st.markdown("---")
    st.markdown('<p class="section-header">⚠️ Zona peligrosa</p>', unsafe_allow_html=True)
    if st.button("🗑️ Reiniciar historial completo", use_container_width=True):
        try:
            reset_historial()
        except Exception as e:
            st.error(f"❌ Error al reiniciar: {e}")
        else:
            st.session_state.historial = cargar_historial()
            st.session_state.ultimo_sorteo = None
            st.session_state.personas_cargadas = False
            st.rerun()

# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════
st.markdown("# 🎲 Sorteo de Roles")
st.markdown(
    "Asignación aleatoria ponderada · sin repetición de roles por ciclo · "
    "sin doble asignación por ronda"
)
st.markdown("---")

if not st.session_state.personas_cargadas:
    # ── Estado vacío ─────────────────────────────────────────────────────────
    st.info(
        "👈 **Cargá un archivo JSON** desde el panel lateral para comenzar.\n\n"
        "Formato esperado:\n"
        "```json\n"
        '[\n  {"nombre": "Juan", "apellido": "Pérez"},\n'
        '  {"nombre": "María", "apellido": "García"}\n]\n'
        "```"
    )
else:
    historial = st.session_state.historial
    n_personas = len(historial["personas"])
    n_roles = len(ROLES)

    if n_personas < n_roles:
        st.warning(
            f"⚠️ Necesitás al menos **{n_roles} personas** para ejecutar un sorteo. "
            f"Actualmente hay **{n_personas}**."
        )
    else:
        # ── Botón sorteo ──────────────────────────────────────────────────────
        if st.button("🎯 Ejecutar sorteo", use_container_width=True):
            try:
                resultado = ejecutar_ronda(historial)
                
                # ── ANIMACIÓN DE RULETA ──────────────────────────────────────
                personas_list = list(historial["personas"].keys())
                anim_container = st.empty()
                spins = 18
                
                for i in range(spins):
                    # Dibujar tarjetas temporales
                    cols = anim_container.columns(len(ROLES))
                    for j, rol in enumerate(ROLES):
                        random_person = random.choice(personas_list)
                        color = ROLE_COLORS[rol]
                        with cols[j]:
                            st.markdown(
                                f'<div class="role-card" style="border-top: 3px solid {color}; opacity: 0.8; transform: scale(0.98);">'
                                f'<div class="role-emoji">🎲</div>'
                                f'<div class="role-title">{rol}</div>'
                                f'<div class="role-name" style="color: #94a3b8;">{random_person}</div>'
                                f"</div>",
                                unsafe_allow_html=True,
                            )
                    # Efecto de frenado progresivo
                    time.sleep(0.05 + (i * 0.015))
                
                anim_container.empty()
                # ── FIN ANIMACIÓN ────────────────────────────────────────────
                
                guardar_historial(historial)
                st.session_state.ultimo_sorteo = resultado
                st.session_state.historial = historial
                st.rerun()
            except ValueError as e:
                st.error(f"❌ {e}")
            except RuntimeError as e:
                st.error(f"❌ {e}")

        # ── Último resultado ──────────────────────────────────────────────────
        if st.session_state.ultimo_sorteo:
            sorteo = st.session_state.ultimo_sorteo

            if sorteo.get("ciclo_reiniciado"):
                st.markdown(
                    '<div class="ciclo-alert">'
                    "🔄 ¡Ciclo completado! Todos pasaron por todos los roles. "
                    f"Iniciando <strong>Ciclo {historial['ciclo_actual']}</strong>"
                    "</div>",
                    unsafe_allow_html=True,
                )

            st.markdown(
                f'<div style="margin:8px 0 16px;">'
                f'<span class="badge-ciclo">Ciclo {sorteo["ciclo"]} · Ronda {sorteo["ronda"]}</span>'
                f'<span style="color:#64748b;font-size:0.8rem;margin-left:12px;">{sorteo["timestamp"]}</span>'
                f"</div>",
                unsafe_allow_html=True,
            )

            cols = st.columns(len(ROLES))
            for i, rol in enumerate(ROLES):
                persona = sorteo["asignaciones"][rol]
                color = ROLE_COLORS[rol]
                emoji = ROLE_EMOJIS[rol]
                with cols[i]:
                    st.markdown(
                        f'<div class="role-card" style="border-top: 3px solid {color};">'
                        f'<div class="role-emoji">{emoji}</div>'
                        f'<div class="role-title">{rol}</div>'
                        f'<div class="role-name">{persona}</div>'
                        f"</div>",
                        unsafe_allow_html=True,
                    )

        st.markdown("---")

        # ── Tabs: estadísticas + historial ────────────────────────────────────
        tab_stats, tab_hist = st.tabs(["📊 Estado de personas", "📜 Historial de rondas"])

        with tab_stats:
            stats = estadisticas_personas(historial)
            if stats:
                df_stats = pd.DataFrame(stats)
                st.dataframe(
                    df_stats,
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "Apariciones (ciclo)": st.column_config.NumberColumn(
                            "Apariciones",
                            help="Veces que fue asignado en el ciclo actual",
                        ),
                    },
                )
            else:
                st.info("Sin datos aún. Ejecutá el primer sorteo.")

        with tab_hist:
            rondas = ultimas_rondas(historial, n=20)
            if rondas:
                for ronda_data in rondas:
                    asig = ronda_data["asignaciones"]
                    partes = " &nbsp;|&nbsp; ".join(
                        f'<span style="color:{ROLE_COLORS[r]};font-weight:600;">{r}</span>: {asig[r]}'
                        for r in ROLES
                        if r in asig
                    )
                    st.markdown(
                        f'<div class="historial-row">'
                        f'<strong>C{ronda_data["ciclo"]} R{ronda_data["ronda"]}</strong>'
                        f'<span style="color:#475569;font-size:0.75rem;margin-left:10px;">{ronda_data["timestamp"]}</span>'
                        f"<br>{partes}"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
            else:
                st.info("Sin rondas registradas todavía.")
