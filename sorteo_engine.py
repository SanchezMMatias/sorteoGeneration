"""
sorteo_engine.py
Motor de sorteo con selección aleatoria ponderada, control de ciclos y persistencia.

Reglas del negocio:
- Una persona NO puede repetir el mismo rol dentro de un ciclo completo.
- Una persona NO puede tener más de un rol en la misma ronda.
- La probabilidad de selección disminuye según apariciones previas en el ciclo actual.
- El ciclo se reinicia cuando TODOS pasaron por TODOS los roles.

Persistencia: delegada a db.py (PostgreSQL / Neon).
"""

import random
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

# Persistencia: importar desde db.py
from db import cargar_historial, guardar_historial  # noqa: F401  (re-export para app.py)

ROLES = ["Ingeniero", "Analista", "QA", "Soporte"]



# ---------------------------------------------------------------------------
# Inicialización de personas
# ---------------------------------------------------------------------------

def inicializar_personas(personas_json: List[Dict], historial: Dict) -> Dict:
    """
    Agrega personas nuevas al historial sin borrar las existentes.
    personas_json: [{"nombre": "...", "apellido": "..."}, ...]
    """
    for p in personas_json:
        key = f"{p['nombre']} {p['apellido']}"
        if key not in historial["personas"]:
            historial["personas"][key] = {
                "apariciones": 0,
                "roles_en_ciclo": [],
            }
    return historial


# ---------------------------------------------------------------------------
# Selección ponderada
# ---------------------------------------------------------------------------

def _calcular_pesos(personas: List[str], historial: Dict) -> List[float]:
    """
    Peso inverso a apariciones en el ciclo actual.
    Quien no apareció tiene peso máximo; quien más apareció tiene peso mínimo.
    """
    apariciones = [
        historial["personas"][p]["apariciones"]
        for p in personas
    ]
    max_ap = max(apariciones) if apariciones else 0
    # Peso = (max + 1 - apariciones_propias)  → siempre positivo
    pesos = [(max_ap + 1 - ap) for ap in apariciones]
    return pesos


def seleccionar_persona(
    candidatos: List[str],
    historial: Dict,
    ya_asignados_ronda: Set[str],
) -> Optional[str]:
    """
    De los candidatos elegibles (que no tuvieron el rol en este ciclo
    y no fueron asignados en esta ronda), elige uno con selección ponderada.
    """
    elegibles = [p for p in candidatos if p not in ya_asignados_ronda]
    if not elegibles:
        return None

    pesos = _calcular_pesos(elegibles, historial)
    elegido = random.choices(elegibles, weights=pesos, k=1)[0]
    return elegido


# ---------------------------------------------------------------------------
# Lógica de ronda
# ---------------------------------------------------------------------------

def ejecutar_ronda(historial: Dict) -> Dict[str, Any]:
    """
    Ejecuta una ronda completa: asigna un rol a cada uno de los 4 roles
    eligiendo una persona distinta para cada uno.

    Retorna:
        {
            "asignaciones": {"Rol": "Persona", ...},
            "ciclo": int,
            "ronda": int,
            "ciclo_reiniciado": bool,
        }
    """
    todas_las_personas = list(historial["personas"].keys())

    if len(todas_las_personas) < len(ROLES):
        raise ValueError(
            f"Se necesitan al menos {len(ROLES)} personas para cubrir todos los roles. "
            f"Hay {len(todas_las_personas)} persona(s) cargadas."
        )

    asignaciones: Dict[str, str] = {}
    ya_asignados_ronda: Set[str] = set()

    for rol in ROLES:
        # Candidatos: personas que NO tuvieron este rol en el ciclo actual
        candidatos = [
            p for p in todas_las_personas
            if rol not in historial["personas"][p]["roles_en_ciclo"]
        ]

        elegida = seleccionar_persona(candidatos, historial, ya_asignados_ronda)

        if elegida is None:
            # Caso borde: no hay candidatos disponibles en esta ronda para este rol
            # Se amplía a todas las personas no asignadas en la ronda
            elegida = seleccionar_persona(
                todas_las_personas, historial, ya_asignados_ronda
            )

        if elegida is None:
            raise RuntimeError(
                f"No se pudo asignar el rol '{rol}'. "
                "Hay más roles que personas disponibles en la ronda."
            )

        asignaciones[rol] = elegida
        ya_asignados_ronda.add(elegida)

    # Actualizar estado
    for rol, persona in asignaciones.items():
        historial["personas"][persona]["apariciones"] += 1
        historial["personas"][persona]["roles_en_ciclo"].append(rol)

    ronda_info = {
        "ciclo": historial["ciclo_actual"],
        "ronda": historial["ronda_actual"],
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "asignaciones": asignaciones,
    }
    historial["rondas"].append(ronda_info)
    historial["ronda_actual"] += 1

    # ¿Ciclo completado? → todos pasaron por todos los roles
    ciclo_reiniciado = _verificar_y_reiniciar_ciclo(historial)

    return {
        "asignaciones": asignaciones,
        "ciclo": ronda_info["ciclo"],
        "ronda": ronda_info["ronda"],
        "ciclo_reiniciado": ciclo_reiniciado,
        "timestamp": ronda_info["timestamp"],
    }


def _verificar_y_reiniciar_ciclo(historial: Dict) -> bool:
    """
    Reinicia el ciclo si todas las personas ya tuvieron todos los roles.
    Retorna True si hubo reinicio.
    """
    todas = historial["personas"]
    reiniciar = all(
        set(datos["roles_en_ciclo"]) >= set(ROLES)
        for datos in todas.values()
    )

    if reiniciar:
        historial["ciclo_actual"] += 1
        historial["ronda_actual"] = 1
        for persona in todas:
            todas[persona]["roles_en_ciclo"] = []
            todas[persona]["apariciones"] = 0
        return True

    return False


# ---------------------------------------------------------------------------
# Helpers de consulta
# ---------------------------------------------------------------------------

def estadisticas_personas(historial: Dict) -> List[Dict]:
    """Retorna lista de dicts con estadísticas por persona para mostrar en UI."""
    rows = []
    for nombre, datos in historial["personas"].items():
        rows.append({
            "Persona": nombre,
            "Apariciones (ciclo)": datos["apariciones"],
            "Roles asignados": ", ".join(datos["roles_en_ciclo"]) or "—",
            "Roles pendientes": ", ".join(
                r for r in ROLES if r not in datos["roles_en_ciclo"]
            ) or "✅ Todos",
        })
    return sorted(rows, key=lambda x: x["Apariciones (ciclo)"])


def ultimas_rondas(historial: Dict, n: int = 10) -> List[Dict]:
    """Retorna las últimas n rondas del historial."""
    return historial["rondas"][-n:][::-1]
