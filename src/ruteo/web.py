"""``export-web``: los JSON que consume la página del proyecto, con su misma estructura.

La página (``/proyectos/ruteo``) lee ``ruteo.json`` y ``combustible.json``. Este módulo los arma a
partir de ``outputs/`` (no vuelve a resolver nada) y compara sus claves con las de otra copia, por
ejemplo la publicada, para asegurar que la página los pueda leer sin cambios.

``ruteo.json`` suma dos claves a las de la página publicada, ``escenarios`` y ``recuperacion``
(su forma está en el README, «Para la página»). Solo se agregan claves: una clave nueva no le
impide nada a la página que no la lee, así que la comparación la informa pero no la cuenta como
diferencia que rompe.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

#: Código de cada anomalía en el campo ``real`` de la página.
CODIGO_ANOMALIA = {"ninguna": 0, "faltante": 1, "ralentí": 2}

ARCHIVOS_WEB = ("ruteo.json", "combustible.json")


def _leer_json(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def _plan_web(plan: dict[str, Any], geojson: dict[str, Any]) -> dict[str, Any]:
    lineas = {
        f["properties"]["camion"]: f["geometry"]["coordinates"]
        for f in geojson["features"]
        if f["properties"]["tipo"] == "ruta"
    }
    return {
        "rutas": [
            {
                "vehiculo": r["camion"],
                "paradas": r["paradas"],
                "km": round(r["km"], 1),
                "min": round(r["min"]),
                "carga": r["carga"],
                "linea": lineas[r["camion"]],
            }
            for r in plan["rutas"]
        ],
        "km": round(plan["km"], 1),
        "horas": round(plan["horas"], 1),
        "vehiculos": plan["camiones"],
        "ruta_mas_larga_min": round(plan["ruta_mas_larga_min"]),
    }


#: Lo que se publica de cada plan en ``escenarios``.
CIFRAS_PLAN = (
    "km",
    "horas",
    "camiones",
    "vueltas",
    "costo_bs",
    "a_tiempo_pct",
    "a_tiempo",
    "entregados",
    "no_entregados",
    "cajas_de_mas",
    "horas_extra",
    "completo",
)

#: Lo que se publica de cada salida en ``recuperacion``.
CIFRAS_SALIDA = (
    "clave",
    "nombre",
    "factible",
    "cumple",
    "km",
    "horas",
    "camiones",
    "costo_bs",
    "a_tiempo_pct",
    "nota",
)


def _plan_escenario(plan: dict[str, Any]) -> dict[str, Any]:
    datos = {**plan, "no_entregados": plan["fuera"] + plan["sin_lugar"]}
    return {k: datos[k] for k in CIFRAS_PLAN}


def escenarios_web(salidas: Path) -> dict[str, Any]:
    """Las claves ``escenarios`` y ``recuperacion``, desde ``escenarios.json``; vacío si no está
    (``build --sin-demanda``)."""
    ruta = salidas / "escenarios.json"
    if not ruta.exists():
        return {}
    datos = _leer_json(ruta)
    escenarios = {
        clave: {
            "nombre": dia["nombre"],
            "regla": dia["regla"],
            "pedidos": dia["pedidos"],
            "cajas": dia["cajas"],
            "capacidad_flota": dia["cuenta_capacidad"]["capacidad_flota"],
            "faltan_cajas": dia["cuenta_capacidad"]["faltan_cajas"],
            "manual": _plan_escenario(dia["manual"]),
            "optimizado": _plan_escenario(dia["optimizado"]),
        }
        for clave, dia in datos["dias"].items()
    }
    rec = datos["recuperacion"]
    recuperacion = {
        "escenario": rec["escenario"],
        "faltan_cajas": rec["faltan_cajas"],
        "pedidos_fuera": rec["pedidos_fuera"],
        "salidas": [{k: o[k] for k in CIFRAS_SALIDA} for o in rec["opciones"]],
        "recomendada": rec["recomendada"],
    }
    return {"escenarios": escenarios, "recuperacion": recuperacion}


def ruteo_web(salidas: Path) -> dict[str, Any]:
    """``ruteo.json`` de la página: el plan por zonas contra el recomendado, y los tres días con las
    salidas de recuperación.

    El recomendado es el optimizado **con ventanas** (CVRPTW), y los dos se miden contra las
    ventanas de los clientes, como en el README. El CVRP sin ventanas no se publica: ahorra más km
    pero incumple horarios, y no es lo que se recomienda. Solo con ``build --sin-ventanas``, que no
    resuelve el CVRPTW, se publica el CVRP.
    """
    comp = _leer_json(salidas / "comparacion.json")
    con = comp["con_ventanas"]
    if "despues" in con:
        planes, geo_despues = con, "rutas_despues_ventanas.geojson"
    else:
        planes, geo_despues = comp["sin_ventanas"], "rutas_despues.geojson"
    ahorro = planes["ahorro"]
    return {
        "deposito": comp["escenario"]["deposito"],
        "clientes": [{"lon": c["lon"], "lat": c["lat"], "cajas": c["cajas"]} for c in comp["clientes"]],
        "capacidad": comp["escenario"]["capacidad"],
        "antes": _plan_web(planes["antes"], _leer_json(salidas / "rutas_antes.geojson")),
        "despues": _plan_web(planes["despues"], _leer_json(salidas / geo_despues)),
        "ahorro": {k: ahorro[k] for k in ("km", "km_pct", "horas", "horas_pct")},
        "red": comp["escenario"]["red"],
        **escenarios_web(salidas),
    }


def combustible_web(salidas: Path) -> dict[str, Any]:
    """``combustible.json`` de la página: la serie de cada unidad y el resumen del detector."""
    res = _leer_json(salidas / "resumen.json")["combustible"]
    filas: dict[str, list[dict[str, str]]] = defaultdict(list)
    with (salidas / "combustible_diario.csv").open(encoding="utf-8", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            filas[fila["unidad"]].append(fila)
    unidades = []
    for nombre, dias in filas.items():
        dias.sort(key=lambda f: int(f["dia"]))
        unidades.append(
            {
                "unidad": nombre,
                "base": round(float(dias[0]["base_l100"]), 1),
                "km": [round(float(f["km"])) for f in dias],
                "l100": [round(float(f["l100"]), 1) for f in dias],
                "litros": [round(float(f["litros"]), 1) for f in dias],
                "alerta": [int(f["alerta"]) for f in dias],
                "real": [CODIGO_ANOMALIA[f["anomalia_simulada"]] for f in dias],
            }
        )
    return {
        "dias": res["dias"],
        "unidades": unidades,
        "resumen": {
            "inyectadas": res["anomalias_inyectadas"],
            "detectadas": res["anomalias_detectadas"],
            "falsas": res["falsas_alarmas"],
            "litros": round(res["litros_en_juego"]),
            "robos": res["faltantes"],
            "robos_detectados": res["faltantes_detectados"],
            "ralenti_dias_hasta_alerta": res["ralenti_dias_hasta_alerta"],
            "dias_unidad": res["dias_unidad_revisados"],
        },
    }


def exportar(salidas: Path, destino: Path) -> dict[str, dict[str, Any]]:
    """Escribe los dos JSON de la página en ``destino`` (compactos, como los publicados)."""
    destino.mkdir(parents=True, exist_ok=True)
    datos = {"ruteo.json": ruteo_web(salidas), "combustible.json": combustible_web(salidas)}
    for nombre, contenido in datos.items():
        texto = json.dumps(contenido, ensure_ascii=False, separators=(",", ":"))
        (destino / nombre).write_text(texto, encoding="utf-8")
    return datos


# --------------------------------------------------------------------------- #
# Comparación de estructura
# --------------------------------------------------------------------------- #


def esquema(valor: Any) -> Any:
    """Estructura de un JSON: claves, listas y tipo de cada valor (sin los datos).

    Una lista se resume en el esquema común de sus elementos; si sus elementos no tienen todos
    la misma forma, queda marcada como ``"mixta"``.
    """
    if isinstance(valor, dict):
        return {clave: esquema(v) for clave, v in valor.items()}
    if isinstance(valor, list):
        return _esquema_lista(valor)
    return _tipo(valor)


def _esquema_lista(valores: list[Any]) -> list[Any]:
    if not valores:
        return []
    formas = {json.dumps(esquema(v), sort_keys=True) for v in valores}
    if len(formas) > 1:
        formas -= {json.dumps("nulo")}  # una lista con nulos y números es una lista de números
    return [json.loads(formas.pop())] if len(formas) == 1 else ["mixta"]


def _tipo(valor: object) -> str:
    if isinstance(valor, bool):
        return "booleano"
    if isinstance(valor, int | float):
        return "número"
    return "texto" if isinstance(valor, str) else "nulo"


def diferencias(esperado: Any, obtenido: Any, ruta: str = "$") -> list[str]:
    """Diferencias de estructura entre dos esquemas. Un ``nulo`` es compatible con un número
    (``ralenti_dias_hasta_alerta`` es nulo si el ralentí no se detecta)."""
    if isinstance(esperado, dict) and isinstance(obtenido, dict):
        salida = [f"{ruta}.{k}: falta" for k in esperado if k not in obtenido]
        salida += [f"{ruta}.{k}: sobra" for k in obtenido if k not in esperado]
        for clave in esperado:
            if clave in obtenido:
                salida += diferencias(esperado[clave], obtenido[clave], f"{ruta}.{clave}")
        return salida
    if isinstance(esperado, list) and isinstance(obtenido, list):
        if esperado and obtenido:
            return diferencias(esperado[0], obtenido[0], f"{ruta}[]")
        return []
    if esperado == obtenido or {esperado, obtenido} == {"nulo", "número"}:
        return []
    return [f"{ruta}: se esperaba {esperado!r} y hay {obtenido!r}"]


def rompe(cambio: str) -> bool:
    """Si una diferencia de :func:`diferencias` le impide leer el JSON a la página: una clave que
    falta o un tipo distinto rompen; una clave que sobra (nueva), no."""
    return not cambio.endswith(": sobra")


def comparar_con(datos: dict[str, dict[str, Any]], referencia: Path) -> dict[str, list[str]]:
    """Compara la estructura de lo exportado con los JSON de ``referencia`` (solo los lee)."""
    return {
        nombre: diferencias(esquema(_leer_json(referencia / nombre)), esquema(contenido))
        for nombre, contenido in datos.items()
    }
