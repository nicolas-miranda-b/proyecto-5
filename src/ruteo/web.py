"""``export-web``: los JSON que consume la página del proyecto, con su misma estructura.

La página (``/proyectos/ruteo``) lee ``ruteo.json`` y ``combustible.json``. Este módulo los arma a
partir de ``outputs/`` (no vuelve a resolver nada) y compara sus claves con las de otra copia, por
ejemplo la publicada, para asegurar que la página los pueda leer sin cambios.

``ruteo.json`` suma seis claves a las de la primera página (``deposito``, ``clientes``,
``capacidad``, ``antes``, ``despues``, ``ahorro`` y ``red``): ``escenarios`` y ``recuperacion`` (los
días que no entran), ``metodos``, ``robustez`` y ``dia_en_el_tiempo`` (la calidad y la robustez del
plan) y ``recomendado`` (el plan con holgura, que es el que se recomienda). ``combustible.json``
suma dos: ``cusum`` y ``validacion``. Su forma está en el README, «Para la página». Solo se agregan
claves: una clave nueva no le impide nada a la página que no la lee, así que la comparación la
informa pero no la cuenta como diferencia que rompe.

**Qué plan es cada clave.** ``despues``, ``ahorro``, ``dia_en_el_tiempo`` y las ``paradas`` de
``robustez`` son del optimizado con ventanas **sin holgura**: el paso anterior, que cumple todos los
horarios en el plan pero llega tarde cuando los tiempos varían. El plan que se recomienda, el mismo
modelo resuelto con holgura, va entero en ``recomendado``, con la forma de ``despues`` más su costo,
su ahorro, sus tardanzas simuladas y su propio ``dia_en_el_tiempo``. Las claves de antes no cambian
de valor ni de forma.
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


# --------------------------------------------------------------------------- #
# Claves nuevas: calidad del plan, robustez, el día en el tiempo y el control CUSUM
# --------------------------------------------------------------------------- #

#: Lo que se publica de cada método en ``metodos``.
CIFRAS_METODO = (
    "clave",
    "nombre",
    "mira_capacidad",
    "mira_ventanas",
    "km",
    "manejo_min",
    "camiones",
    "cajas_de_mas",
    "ventanas_incumplidas",
    "a_tiempo",
    "pedidos",
    "costo_bs",
    "sobre_cota_pct",
)

#: Lo que se publica de cada plan en ``robustez``.
CIFRAS_ROBUSTEZ = (
    "holgura_min",
    "km",
    "camiones",
    "costo_bs",
    "tardias_media",
    "p_alguna_tarde_pct",
    "tardias_p90",
    "histograma_tardias",
)


def calidad_web(salidas: Path) -> dict[str, Any]:
    """Las claves ``metodos``, ``robustez`` y ``dia_en_el_tiempo``; vacío si ``build`` no las
    calculó (``--sin-calidad``). ``dia_en_el_tiempo`` y las ``paradas`` de ``robustez`` son del plan
    sin holgura (``despues``); los del recomendado van en ``recomendado``."""
    ruta = salidas / "calidad.json"
    if not ruta.exists():
        return {}
    datos = _leer_json(ruta)
    salida: dict[str, Any] = {
        "metodos": {
            "cota_manejo_min": datos["cota"]["manejo_min"],
            "planes": [{k: m[k] for k in CIFRAS_METODO} for m in datos["metodos"]],
        }
    }
    if "robustez" in datos:
        rob = datos["robustez"]
        holguras = [p["holgura_min"] for p in rob["planes"]]
        salida["robustez"] = {
            "dias_simulados": rob["dias_simulados"],
            "holguras_min": holguras,
            "planes": [{k: p[k] for k in CIFRAS_ROBUSTEZ} for p in rob["planes"]],
            "paradas": [
                {
                    "cliente": p["cliente"],
                    "camion": p["camion"],
                    "orden": p["orden"],
                    "margen_min": p["margen_min"],
                    "p_tarde_pct": [p["p_tarde_pct"][str(h)] for h in holguras],
                }
                for p in rob["paradas"]
            ],
        }
    tiempo = salidas / "linea_tiempo.json"
    if tiempo.exists():
        linea = _leer_json(tiempo)
        salida["dia_en_el_tiempo"] = {"horario": linea["horario"], "animacion": linea["animacion"]}
    return salida


#: Lo que se publica de la simulación del plan recomendado, y del plan sin holgura para comparar.
CIFRAS_SIMULACION = ("tardias_media", "p_alguna_tarde_pct", "tardias_p90", "histograma_tardias")
CIFRAS_SIN_HOLGURA = ("km", "horas", "costo_bs", "tardias_media", "p_alguna_tarde_pct", "tardias_p90")

#: Lo que se publica del ahorro del plan recomendado frente al plan por zonas.
CIFRAS_AHORRO = ("km", "km_pct", "horas", "horas_pct", "costo_bs", "costo_pct")


def recomendado_web(salidas: Path) -> dict[str, Any]:
    """La clave ``recomendado``: el plan con holgura con la forma de ``despues`` (rutas con su
    línea, km, horas y vehículos) más su costo, su ahorro frente a ``antes``, su distancia a la
    cota, sus tardanzas simuladas (en total y por parada) y su horario y su animación. Vacío si
    ``build`` no lo calculó (``--sin-calidad`` o ``--sin-ventanas``)."""
    ruta = salidas / "calidad.json"
    if not ruta.exists():
        return {}
    datos = _leer_json(ruta)
    if "recomendado" not in datos:
        return {}
    rec = datos["recomendado"]
    sin = next(p for p in datos["robustez"]["planes"] if p["holgura_min"] == 0)
    tiempo = _leer_json(salidas / "linea_tiempo.json")["recomendado"]
    return {
        "recomendado": {
            "holgura_min": rec["holgura_min"],
            **_plan_web(rec["plan"], _leer_json(salidas / "rutas_recomendado.geojson")),
            "costo_bs": rec["costo_bs"],
            "a_tiempo": rec["a_tiempo"],
            "pedidos": rec["pedidos"],
            "manejo_min": rec["manejo_min"],
            "sobre_cota_pct": rec["sobre_cota_pct"],
            "ahorro": {k: rec["ahorro"][k] for k in CIFRAS_AHORRO},
            "dias_simulados": rec["simulacion"]["dias_simulados"],
            **{k: rec["simulacion"][k] for k in CIFRAS_SIMULACION},
            "sin_holgura": {k: sin[k] for k in CIFRAS_SIN_HOLGURA},
            "paradas": [
                {k: p[k] for k in ("cliente", "camion", "orden", "margen_min", "p_tarde_pct")}
                for p in rec["paradas"]
            ],
            "dia_en_el_tiempo": {"horario": tiempo["horario"], "animacion": tiempo["animacion"]},
        }
    }


def control_web(salidas: Path) -> dict[str, Any]:
    """Las claves ``cusum`` y ``validacion`` de ``combustible.json``."""
    ruta = salidas / "combustible_control.json"
    if not ruta.exists():
        return {}
    datos = _leer_json(ruta)
    val = datos["validacion"]

    def tasas(fila: dict[str, Any]) -> dict[str, Any]:
        return {
            "magnitud_pct": fila["magnitud_pct"],
            "z_pct": fila["z"]["p_detecta_pct"],
            "z_cusum_pct": fila["z_cusum"]["p_detecta_pct"],
            "demora_z_dias": fila["z"]["demora_media_dias"],
            "demora_z_cusum_dias": fila["z_cusum"]["demora_media_dias"],
        }

    return {
        "cusum": {
            "k": datos["k"],
            "h": datos["h"],
            "unidades": [
                # Antes del calentamiento no hay CUSUM: se publica 0 (la página no tiene nulos).
                {"unidad": u["unidad"], "s": [0 if x is None else x for x in u["s"]], "alarma": u["alarma"]}
                for u in datos["unidades"]
            ],
            "flota": datos["flota"],
        },
        "validacion": {
            "replicas": val["replicas"],
            "duracion_alza_dias": val["duracion_alza_dias"],
            "picos": [tasas(f) for f in val["picos"]],
            "alzas": [tasas(f) for f in val["alzas"]],
            "falsas_por_mil_dias": val["falsas_por_mil_dias"],
        },
    }


def ruteo_web(salidas: Path) -> dict[str, Any]:
    """``ruteo.json`` de la página: el plan por zonas contra el optimizado, el plan recomendado y
    los tres días con las salidas de recuperación.

    ``despues`` es el optimizado **con ventanas y sin holgura** (CVRPTW), y los dos se miden contra
    las ventanas de los clientes, como en el README. El plan que se recomienda es ese mismo modelo
    resuelto con holgura, y va en ``recomendado`` (:func:`recomendado_web`); ``despues`` no cambia,
    porque la página de hoy lo lee. El CVRP sin ventanas no se publica: ahorra más km pero incumple
    horarios. Solo con ``build --sin-ventanas``, que no resuelve el CVRPTW, se publica el CVRP en
    ``despues`` y no hay ``recomendado``.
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
        **calidad_web(salidas),
        **recomendado_web(salidas),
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
        **control_web(salidas),
    }


def exportar(salidas: Path, destino: Path) -> dict[str, dict[str, Any]]:
    """Escribe los dos JSON de la página en ``destino`` (compactos, como los publicados)."""
    destino.mkdir(parents=True, exist_ok=True)
    datos = {"ruteo.json": ruteo_web(salidas), "combustible.json": combustible_web(salidas)}
    for nombre, contenido in datos.items():
        texto = json.dumps(contenido, ensure_ascii=False, separators=(",", ":"))
        (destino / nombre).write_text(texto, encoding="utf-8", newline="\n")
    return datos


# --------------------------------------------------------------------------- #
# Comparación de estructura
# --------------------------------------------------------------------------- #


def esquema(valor: Any) -> Any:
    """Estructura de un JSON: claves, listas y tipo de cada valor (sin los datos).

    Una lista se resume en el esquema común de sus elementos (:func:`_fusionar`); si sus elementos
    no tienen una forma común, queda marcada como ``"mixta"``.
    """
    if isinstance(valor, dict):
        return {clave: esquema(v) for clave, v in valor.items()}
    if isinstance(valor, list):
        return _esquema_lista(valor)
    return _tipo(valor)


def _esquema_lista(valores: list[Any]) -> list[Any]:
    if not valores:
        return []
    comun = esquema(valores[0])
    for valor in valores[1:]:
        comun = _fusionar(comun, esquema(valor))
    return [comun]


def _fusionar(a: Any, b: Any) -> Any:
    """La forma común de dos esquemas. Un nulo toma la forma del otro (una lista con nulos y números
    es una lista de números; un campo que a veces es nulo, como ``sobre_cota_pct``, es un número);
    si no hay forma común, ``"mixta"``."""
    if b in (a, "nulo"):
        return a
    if a == "nulo":
        return b
    comun: Any = "mixta"
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        campos = {clave: _fusionar(a[clave], b[clave]) for clave in a}
        comun = "mixta" if "mixta" in campos.values() else campos
    elif isinstance(a, list) and isinstance(b, list):
        elemento = _fusionar(a[0], b[0]) if a and b else None
        comun = (a or b) if elemento is None else ("mixta" if elemento == "mixta" else [elemento])
    return comun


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
