"""``build``: corre el ruteo y el control de combustible y escribe ``outputs/``.

Las salidas no llevan horas ni tiempos de cómputo: dos corridas con la misma semilla escriben
archivos idénticos, byte a byte.

* ``rutas_antes.geojson``, ``rutas_despues.geojson``, ``rutas_despues_ventanas.geojson``:
  rutas (líneas sobre la red), depósito y clientes, para abrir en QGIS o en GitHub;
* ``comparacion.json``: escenario, clientes, cada plan con sus rutas y los ahorros;
* ``combustible_diario.csv``: los 90 días de cada unidad, con su z y su alerta;
* ``combustible_alertas.csv``: solo los días alertados;
* ``combustible_sensibilidad.csv``: aciertos y falsas alarmas para cada umbral;
* ``escenarios.json``: los días normal, de demanda alta y sin solución, con el plan manual y el
  optimizado de cada uno (costo en Bs, entregas a tiempo, rutas), los pedidos que no entran y por
  qué, las salidas de recuperación, la recomendada y su sensibilidad a los precios;
* ``escenarios.csv``, ``recuperacion.csv`` y ``pedidos_fuera.csv``: lo mismo, en tablas;
* ``resumen.json``: las cifras principales y los supuestos.
"""

from __future__ import annotations

import csv
import itertools
import json
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruteo import __version__
from ruteo import combustible as cb
from ruteo import demanda as dm
from ruteo.config import (
    ALQUILER_CAMION_DIA_BS,
    CONSUMO_REPARTO_L100,
    COSTO_HORA_AYUDANTE_BS,
    COSTO_HORA_CHOFER_BS,
    DIAS_REPARTO_ANIO,
    FUENTE_PRECIO_DIESEL,
    PRECIO_DIESEL_BS,
    RECARGA_MIN,
    RECARGO_HORA_EXTRA,
    SEMILLA,
    VELOCIDAD_KMH,
)
from ruteo.escenario import TIPOS_VENTANA, Escenario, Matrices, calcular_matrices, simular_escenario
from ruteo.planes import LIMITE_SOLUCIONES, Plan, ahorro, evaluar, plan_antes, plan_despues
from ruteo.red import Red, resumen_red

DATOS_REALES = ["Red vial de Santa Cruz de la Sierra: © colaboradores de OpenStreetMap, licencia ODbL."]
DATOS_SIMULADOS = [
    "Depósito, clientes, cajas, ventanas horarias y flota de reparto (día normal y de demanda alta).",
    "Flota de 14 unidades: recorridos, consumos, faltantes y ralentí.",
]


@dataclass(frozen=True)
class Ruteo:
    """El escenario de reparto, sus matrices y los planes que se comparan."""

    escenario: Escenario
    matrices: Matrices
    red: dict[str, int]
    antes: Plan
    despues: Plan
    antes_ventanas: Plan
    despues_sin_ventanas: Plan
    despues_ventanas: Plan | None


@dataclass(frozen=True)
class Combustible:
    semilla: int
    flota: cb.Flota
    detecciones: list[cb.Deteccion]
    evaluacion: cb.Evaluacion
    curva: list[cb.Evaluacion]


def correr_ruteo(
    grafo: Red,
    *,
    semilla: int = SEMILLA,
    clientes: int = 64,
    camiones: int = 6,
    capacidad: int = 90,
    servicio_min: float = 7.0,
    limite_soluciones: int = LIMITE_SOLUCIONES,
    costo_fijo_min: float = 0.0,
    con_ventanas: bool = True,
) -> Ruteo:
    """Simula el día, calcula las matrices y arma los planes antes y después."""
    escenario = simular_escenario(
        grafo, semilla, clientes=clientes, camiones=camiones, capacidad=capacidad, servicio_min=servicio_min
    )
    matrices = calcular_matrices(grafo, escenario.paradas)
    antes = plan_antes(escenario, matrices)
    despues = plan_despues(
        escenario, matrices, costo_fijo_min=costo_fijo_min, limite_soluciones=limite_soluciones
    )
    # Los mismos dos planes, medidos ahora contra las ventanas horarias de los clientes.
    antes_ventanas = plan_antes(escenario, matrices, con_ventanas=True)
    despues_sin_ventanas = evaluar(
        escenario,
        matrices,
        [list(r.paradas) for r in despues.rutas],
        "después (CVRP sin ventanas, evaluado con ventanas)",
        con_ventanas=True,
        solver=despues.solver,
    )
    despues_ventanas = (
        plan_despues(
            escenario,
            matrices,
            con_ventanas=True,
            costo_fijo_min=costo_fijo_min,
            limite_soluciones=limite_soluciones,
        )
        if con_ventanas
        else None
    )
    return Ruteo(
        escenario,
        matrices,
        resumen_red(grafo),
        antes,
        despues,
        antes_ventanas,
        despues_sin_ventanas,
        despues_ventanas,
    )


def correr_combustible(semilla: int = SEMILLA + 1, umbral: float = cb.UMBRAL) -> Combustible:
    flota = cb.simular_flota(semilla)
    detecciones = cb.detectar_flota(flota, umbral)
    return Combustible(
        semilla=semilla,
        flota=flota,
        detecciones=detecciones,
        evaluacion=cb.evaluar(flota, detecciones, umbral),
        curva=cb.curva_sensibilidad(flota, cb.UMBRALES_CURVA),
    )


# --------------------------------------------------------------------------- #
# Serialización
# --------------------------------------------------------------------------- #


def plan_a_dict(plan: Plan) -> dict[str, Any]:
    """Un plan con sus rutas (sin la geometría, que va en el GeoJSON)."""
    return {
        "nombre": plan.nombre,
        "km": round(plan.km, 1),
        "horas": round(plan.horas, 1),
        "manejo_horas": round(plan.manejo_horas, 2),
        "espera_horas": round(plan.espera_horas, 2),
        "camiones": plan.camiones,
        "ruta_mas_larga_min": round(plan.ruta_mas_larga_min, 1),
        "sobrecargadas": plan.sobrecargadas,
        "cajas_de_mas": plan.cajas_de_mas,
        "ventanas_incumplidas": plan.ventanas_incumplidas if plan.con_ventanas else None,
        "solver": plan.solver or None,
        "rutas": [
            {
                "camion": r.camion,
                "paradas": list(r.paradas),
                "salida_min": round(r.salida_min, 1),
                "km": round(r.km, 1),
                "min": round(r.min, 1),
                "manejo_min": round(r.manejo_min, 1),
                "espera_min": round(r.espera_min, 1),
                "carga": r.carga,
                "sobrecarga": r.sobrecarga,
                "tardias": list(r.tardias) if plan.con_ventanas else None,
                "llegadas_min": [round(t, 1) for t in r.llegadas_min],
            }
            for r in plan.rutas
        ],
    }


def linea_de_ruta(matrices: Matrices, paradas: Sequence[int]) -> list[list[float]]:
    """Geometría de una ruta sobre la red: depósito, paradas y vuelta, sin puntos repetidos."""
    recorrido = [0, *paradas, 0]
    linea: list[list[float]] = []
    for a, b in itertools.pairwise(recorrido):
        tramo = [[lon, lat] for lon, lat in matrices.caminos[a, b]]
        linea.extend(tramo if not linea else tramo[1:])
    return linea


def geojson_plan(ruteo: Ruteo, plan: Plan) -> dict[str, Any]:
    """FeatureCollection con una línea por ruta, el depósito y cada cliente con su camión."""
    escenario = ruteo.escenario
    de_camion = {p: (r.camion, orden) for r in plan.rutas for orden, p in enumerate(r.paradas, start=1)}
    llegada = {p: t for r in plan.rutas for p, t in zip(r.paradas, r.llegadas_min, strict=True)}
    rasgos: list[dict[str, Any]] = [
        {
            "type": "Feature",
            "properties": {
                "tipo": "ruta",
                "camion": r.camion,
                "paradas": len(r.paradas),
                "km": round(r.km, 1),
                "min": round(r.min, 1),
                "carga": r.carga,
                "capacidad": r.capacidad,
                "sobrecarga": r.sobrecarga,
            },
            "geometry": {"type": "LineString", "coordinates": linea_de_ruta(ruteo.matrices, r.paradas)},
        }
        for r in plan.rutas
    ]
    rasgos.append(
        {
            "type": "Feature",
            "properties": {"tipo": "deposito"},
            "geometry": {"type": "Point", "coordinates": list(escenario.deposito)},
        }
    )
    for indice, (punto, cajas, ventana) in enumerate(
        zip(escenario.clientes, escenario.cajas, escenario.ventanas, strict=True), start=1
    ):
        camion, orden = de_camion[indice]
        rasgos.append(
            {
                "type": "Feature",
                "properties": {
                    "tipo": "cliente",
                    "cliente": indice,
                    "cajas": cajas,
                    "camion": camion,
                    "orden": orden,
                    "llegada_min": round(llegada[indice], 1),
                    "ventana_min": list(ventana),
                },
                "geometry": {"type": "Point", "coordinates": list(punto)},
            }
        )
    return {"type": "FeatureCollection", "name": plan.nombre, "features": rasgos}


def costo_diesel(km_dia: float) -> dict[str, float]:
    """Kilómetros diarios a litros y bolivianos, con los supuestos de ``config``."""
    litros = km_dia * CONSUMO_REPARTO_L100 / 100
    return {
        "km_dia": round(km_dia, 1),
        "litros_dia": round(litros, 1),
        "bs_dia": round(litros * PRECIO_DIESEL_BS),
        "bs_anio": int(round(litros * PRECIO_DIESEL_BS * DIAS_REPARTO_ANIO, -2)),
    }


def _cifras(plan: Plan) -> dict[str, Any]:
    datos = plan_a_dict(plan)
    return {k: v for k, v in datos.items() if k not in ("rutas", "nombre", "solver")}


def comparacion(ruteo: Ruteo) -> dict[str, Any]:
    e = ruteo.escenario
    tipos = Counter(
        next(t[0] for t in TIPOS_VENTANA if (t[1], min(t[2], e.jornada_min)) == v) for v in e.ventanas
    )
    con: dict[str, Any] = {
        "antes": plan_a_dict(ruteo.antes_ventanas),
        "despues_sin_ventanas": plan_a_dict(ruteo.despues_sin_ventanas),
    }
    if ruteo.despues_ventanas is not None:
        con["despues"] = plan_a_dict(ruteo.despues_ventanas)
        con["ahorro"] = ahorro(ruteo.antes_ventanas, ruteo.despues_ventanas)
    return {
        "escenario": {
            "semilla": e.semilla,
            "clientes": e.n,
            "cajas_totales": e.cajas_totales,
            "camiones": e.camiones,
            "capacidad": e.capacidad,
            "servicio_min": e.servicio_min,
            "jornada_min": e.jornada_min,
            "deposito": list(e.deposito),
            "ventanas": dict(tipos),
            "red": ruteo.red,
        },
        "clientes": [
            {"cliente": i, "lon": p[0], "lat": p[1], "cajas": c, "ventana_min": list(v)}
            for i, (p, c, v) in enumerate(zip(e.clientes, e.cajas, e.ventanas, strict=True), start=1)
        ],
        "sin_ventanas": {
            "antes": plan_a_dict(ruteo.antes),
            "despues": plan_a_dict(ruteo.despues),
            "ahorro": ahorro(ruteo.antes, ruteo.despues),
        },
        "con_ventanas": con,
    }


# --------------------------------------------------------------------------- #
# Días que no entran: demanda alta, sin solución y salidas
# --------------------------------------------------------------------------- #

#: Qué quiere decir cada causa de un pedido fuera (ver ``planes.causa_fuera``).
EXPLICACION_CAUSA = {
    "capacidad": "con los pedidos del plan no entra en la flota, se repartan como se repartan",
    "ventana": "los camiones con lugar no llegan dentro de su horario",
    "búsqueda": "entraba en la flota (a tiempo, o reacomodando las cargas); la búsqueda no lo ubicó",
}


def supuestos_costo() -> dict[str, Any]:
    return {
        "precio_diesel_bs_litro": PRECIO_DIESEL_BS,
        "consumo_reparto_l100": CONSUMO_REPARTO_L100,
        "hora_chofer_bs": COSTO_HORA_CHOFER_BS,
        "hora_ayudante_bs": COSTO_HORA_AYUDANTE_BS,
        "recargo_hora_extra": RECARGO_HORA_EXTRA,
        "alquiler_camion_dia_bs": ALQUILER_CAMION_DIA_BS,
        "recarga_min": RECARGA_MIN,
        "fin_jornada": "16:00",
    }


def ventana_texto(ventana: Sequence[int]) -> str:
    """(0, 180) → «08:00–11:00»."""
    return "–".join(f"{(8 * 60 + m) // 60:02d}:{(8 * 60 + m) % 60:02d}" for m in ventana)


def medicion_a_dict(m: dm.Medicion, *, con_rutas: bool = True) -> dict[str, Any]:
    """Un plan medido. ``costo_bs`` es la suma de sus partes ya redondeadas, para que cuadre."""
    p, c, e = m.plan, m.costo, m.entregas
    diesel, tripulacion, alquiler = round(c.diesel_bs), round(c.tripulacion_bs), round(c.alquiler_bs)
    datos: dict[str, Any] = {
        "nombre": p.nombre,
        "pedidos": e.pedidos,
        "entregados": e.entregados,
        "a_tiempo": e.a_tiempo,
        "a_tiempo_pct": round(e.a_tiempo_pct, 1),
        "tarde": e.tarde,
        "fuera": e.fuera,
        "sin_lugar": e.sin_lugar,
        "km": round(p.km, 1),
        "horas": round(p.horas, 1),
        "horas_pagadas": round(c.horas_tripulacion, 1),
        "horas_extra": round(c.horas_extra, 1),
        "camiones": p.camiones,
        "vueltas": p.vueltas,
        "camiones_alquilados": c.camiones_alquilados,
        "cajas_de_mas": p.cajas_de_mas,
        "litros": round(c.litros, 1),
        "diesel_bs": diesel,
        "tripulacion_bs": tripulacion,
        "alquiler_bs": alquiler,
        "costo_bs": diesel + tripulacion + alquiler,
        "completo": m.completo,
    }
    if con_rutas:
        datos["rutas"] = [
            {
                "camion": r.camion,
                "vuelta": r.vuelta,
                "paradas": list(r.paradas),
                "salida_min": round(r.salida_min, 1),
                "vuelve_min": round(r.vuelve_min, 1),
                "carga": r.carga,
                "km": round(r.km, 1),
                "llegadas_min": [round(t, 1) for t in r.llegadas_min],
            }
            for r in p.rutas
        ]
        datos["pedidos_fuera"] = list(p.fuera)
    return datos


def dia_a_dict(dia: dm.Dia) -> dict[str, Any]:
    e, cuenta = dia.escenario, dia.cuenta
    return {
        "nombre": dia.nombre,
        "regla": dia.regla,
        "pedidos": e.n,
        "cajas": e.cajas_totales,
        "camiones": e.camiones,
        "capacidad": e.capacidad,
        "vueltas_max": dia.vueltas_max,
        "cajas_de_mas_zonas": dia.cajas_de_mas_zonas,
        "cuenta_capacidad": {
            "cajas": cuenta.cajas,
            "capacidad_flota": cuenta.capacidad_flota,
            "faltan_cajas": cuenta.faltan_cajas,
            "pedidos_minimos_fuera": cuenta.pedidos_minimos_fuera,
        },
        "manual": medicion_a_dict(dia.manual),
        "optimizado": medicion_a_dict(dia.optimizado),
        "causas_fuera": [
            {
                "cliente": c,
                "cajas": e.cajas[c - 1],
                "ventana": ventana_texto(e.ventanas[c - 1]),
                "causa": causa,
                "explicacion": EXPLICACION_CAUSA[causa],
            }
            for c, causa in sorted(dia.causas.items())
        ],
    }


def opcion_a_dict(o: dm.Opcion, recomendada: str | None) -> dict[str, Any]:
    c, e = o.costo, o.hoy.entregas
    hoy = medicion_a_dict(o.hoy, con_rutas=False)
    manana = None if o.manana is None else medicion_a_dict(o.manana, con_rutas=False)
    return {
        "clave": o.clave,
        "nombre": o.nombre,
        "factible": o.factible,
        "cumple": o.cumple,
        "recomendada": o.clave == recomendada,
        "camiones": o.hoy.plan.camiones,
        "camiones_alquilados": c.camiones_alquilados,
        "vueltas": o.hoy.plan.vueltas,
        "entregados_hoy": e.entregados,
        "a_tiempo": e.a_tiempo,
        "a_tiempo_pct": round(e.a_tiempo_pct, 1),
        "km": round(c.km, 1),
        "horas": round(hoy["horas"] + (0 if manana is None else manana["horas"]), 1),
        "horas_pagadas": round(c.horas_tripulacion, 1),
        "horas_extra": round(c.horas_extra, 1),
        "costo_hoy_bs": hoy["costo_bs"],
        "costo_manana_bs": 0 if manana is None else manana["costo_bs"],
        "costo_bs": hoy["costo_bs"] + (0 if manana is None else manana["costo_bs"]),
        "nota": o.nota,
        "detalle": o.detalle,
        "hoy": hoy,
        "manana": manana,
    }


def escenarios(demanda: dm.Demanda) -> dict[str, Any]:
    """Todo lo de los tres días y las salidas, para ``escenarios.json``."""
    sin = demanda.dia("sin_solucion")
    opciones = [opcion_a_dict(o, demanda.recomendada) for o in demanda.opciones]
    empate = dm.alquiler_de_empate(demanda.opciones, demanda.recomendada)
    return {
        "supuestos": supuestos_costo(),
        "limite_soluciones": demanda.limite_soluciones,
        "criterio": (
            "Se recomienda la salida más barata que cumple: entrega hoy todos los pedidos, cada uno"
            " dentro de la ventana que pidió el cliente, sin pasar la capacidad y sin horas extra."
        ),
        "dias": {d.clave: dia_a_dict(d) for d in demanda.dias},
        "recuperacion": {
            "escenario": sin.clave,
            "faltan_cajas": sin.cuenta.faltan_cajas,
            "pedidos_fuera": len(sin.optimizado.plan.fuera),
            "holgura_dia_normal": demanda.holgura_dia_normal,
            "opciones": opciones,
            "recomendada": demanda.recomendada or "",
            "alquiler_de_empate_bs": None if empate is None else round(empate),
            "sensibilidad": dm.sensibilidad(demanda.opciones),
        },
    }


_COLUMNAS_MEDICION = (
    "entregados",
    "a_tiempo",
    "a_tiempo_pct",
    "tarde",
    "fuera",
    "sin_lugar",
    "km",
    "horas",
    "horas_pagadas",
    "horas_extra",
    "camiones",
    "vueltas",
    "camiones_alquilados",
    "cajas_de_mas",
    "litros",
    "diesel_bs",
    "tripulacion_bs",
    "alquiler_bs",
    "costo_bs",
    "completo",
)


def escribir_demanda(datos: dict[str, Any], salidas: Path) -> None:
    """``escenarios.json`` y sus tres tablas."""
    escribir_json(salidas / "escenarios.json", datos)
    filas = []
    for clave, dia in datos["dias"].items():
        for plan in ("manual", "optimizado"):
            m = dia[plan]
            filas.append(
                [clave, dia["regla"], plan, m["nombre"], dia["pedidos"], dia["cajas"]]
                + [int(m[k]) if isinstance(m[k], bool) else m[k] for k in _COLUMNAS_MEDICION]
            )
    _escribir_csv(
        salidas / "escenarios.csv",
        ["escenario", "regla", "plan", "nombre", "pedidos", "cajas", *_COLUMNAS_MEDICION],
        filas,
    )
    rec = datos["recuperacion"]
    columnas = [
        "clave",
        "nombre",
        "factible",
        "cumple",
        "recomendada",
        "camiones",
        "camiones_alquilados",
        "vueltas",
        "entregados_hoy",
        "a_tiempo",
        "a_tiempo_pct",
        "km",
        "horas",
        "horas_pagadas",
        "horas_extra",
        "costo_hoy_bs",
        "costo_manana_bs",
        "costo_bs",
        "nota",
    ]
    _escribir_csv(
        salidas / "recuperacion.csv",
        columnas,
        [[int(o[k]) if isinstance(o[k], bool) else o[k] for k in columnas] for o in rec["opciones"]],
    )
    sin = datos["dias"][rec["escenario"]]
    postergados = {
        p["cliente"]
        for o in rec["opciones"]
        if o["clave"] == "postergar"
        for p in o["detalle"]["postergados"]
    }
    _escribir_csv(
        salidas / "pedidos_fuera.csv",
        ["cliente", "cajas", "ventana", "causa", "explicacion", "postergado"],
        [
            [
                f["cliente"],
                f["cajas"],
                f["ventana"],
                f["causa"],
                f["explicacion"],
                int(f["cliente"] in postergados),
            ]
            for f in sin["causas_fuera"]
        ],
    )


def resumen_demanda(datos: dict[str, Any]) -> dict[str, Any]:
    """Las cifras de los tres días y de la salida recomendada, sin rutas."""
    cifras = (
        "pedidos",
        "entregados",
        "a_tiempo_pct",
        "km",
        "horas",
        "horas_extra",
        "camiones",
        "vueltas",
        "cajas_de_mas",
        "costo_bs",
    )
    rec = datos["recuperacion"]
    return {
        "dias": {
            clave: {plan: {k: dia[plan][k] for k in cifras} for plan in ("manual", "optimizado")}
            for clave, dia in datos["dias"].items()
        },
        "faltan_cajas": rec["faltan_cajas"],
        "recomendada": rec["recomendada"],
        "opciones": {o["clave"]: {"costo_bs": o["costo_bs"], "cumple": o["cumple"]} for o in rec["opciones"]},
    }


def resumen(ruteo: Ruteo, comb: Combustible, demanda: dict[str, Any] | None = None) -> dict[str, Any]:
    ev = comb.evaluacion
    ah = ahorro(ruteo.antes, ruteo.despues)
    salida_ruteo: dict[str, Any] = {
        "clientes": ruteo.escenario.n,
        "cajas": ruteo.escenario.cajas_totales,
        "red": ruteo.red,
        "antes": _cifras(ruteo.antes),
        "despues": _cifras(ruteo.despues),
        "ahorro": ah,
        "diesel_ahorrado": costo_diesel(ah["km"]),
    }
    if ruteo.despues_ventanas is not None:
        ahv = ahorro(ruteo.antes_ventanas, ruteo.despues_ventanas)
        salida_ruteo["con_ventanas"] = {
            "antes": _cifras(ruteo.antes_ventanas),
            "despues_sin_ventanas": _cifras(ruteo.despues_sin_ventanas),
            "despues": _cifras(ruteo.despues_ventanas),
            "ahorro": ahv,
            "diesel_ahorrado": costo_diesel(ahv["km"]),
        }
    if demanda is not None:
        salida_ruteo["demanda"] = resumen_demanda(demanda)
    return {
        "proyecto": "Ruteo de reparto y control de combustible",
        "version": __version__,
        "semillas": {"ruteo": ruteo.escenario.semilla, "combustible": comb.semilla},
        "datos": {"reales": DATOS_REALES, "simulados": DATOS_SIMULADOS},
        "ruteo": salida_ruteo,
        "combustible": {
            "unidades": len(comb.flota.unidades),
            "dias": comb.flota.dias,
            "umbral": ev.umbral,
            "calentamiento_dias": cb.CALENTAMIENTO,
            "dias_unidad_revisados": ev.dias_unidad,
            "faltantes": ev.faltantes,
            "faltantes_detectados": ev.faltantes_detectados,
            "ralenti_dias": ev.ralenti_dias,
            "ralenti_dias_marcados": ev.ralenti_dias_marcados,
            "ralenti_dias_hasta_alerta": ev.ralenti_dias_hasta_alerta,
            "anomalias_inyectadas": ev.inyectadas,
            "anomalias_detectadas": ev.detectadas,
            "falsas_alarmas": ev.falsas,
            "falsas_por_mil_dias": round(ev.falsas_por_mil, 1),
            "precision": round(ev.precision, 3),
            "litros_en_juego": round(ev.litros_en_juego, 1),
            "litros_detectados": round(ev.litros_detectados, 1),
            "bs_en_juego": round(ev.litros_en_juego * PRECIO_DIESEL_BS),
            "bs_detectados": round(ev.litros_detectados * PRECIO_DIESEL_BS),
        },
        "supuestos": {
            "precio_diesel_bs_litro": PRECIO_DIESEL_BS,
            "fuente_precio_diesel": FUENTE_PRECIO_DIESEL,
            "consumo_reparto_l100": CONSUMO_REPARTO_L100,
            "dias_reparto_anio": DIAS_REPARTO_ANIO,
            "velocidad_kmh": VELOCIDAD_KMH,
            "limite_soluciones": ruteo.despues.solver.get("limite_soluciones"),
            **({"costo": supuestos_costo()} if demanda is not None else {}),
        },
    }


def escribir_json(ruta: Path, datos: object, compacto: bool = False) -> None:
    if compacto:
        texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    else:
        texto = json.dumps(datos, ensure_ascii=False, indent=2)
    ruta.write_text(texto + "\n", encoding="utf-8")


def _escribir_csv(ruta: Path, columnas: Sequence[str], filas: Sequence[Sequence[object]]) -> None:
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo, lineterminator="\n")
        escritor.writerow(columnas)
        escritor.writerows(filas)


def _r(valor: float, digitos: int) -> float | str:
    """Redondeo para CSV: vacío si no hay valor (antes del calentamiento)."""
    return "" if math.isnan(valor) else round(float(valor), digitos)


def escribir_combustible(comb: Combustible, salidas: Path) -> None:
    diario, alertas = [], []
    for unidad, det in zip(comb.flota.unidades, comb.detecciones, strict=True):
        for dia in range(comb.flota.dias):
            tipo = cb.NOMBRE_TIPO[int(unidad.real[dia])]
            fila_base = [
                unidad.nombre,
                dia + 1,
                round(float(unidad.km[dia]), 1),
                round(float(unidad.l100[dia]), 2),
                round(float(unidad.litros[dia]), 1),
            ]
            diario.append(
                [
                    *fila_base,
                    round(unidad.base, 2),
                    _r(det.mediana[dia], 2),
                    _r(det.mad[dia], 3),
                    _r(det.z[dia], 2),
                    int(det.alerta[dia]),
                    tipo,
                ]
            )
            if det.alerta[dia]:
                sobre = float(unidad.km[dia] * (unidad.l100[dia] - det.mediana[dia]) / 100)
                alertas.append(
                    [
                        *fila_base,
                        round(float(det.mediana[dia]), 2),
                        round(float(det.mad[dia]), 3),
                        round(float(det.z[dia]), 2),
                        round(sobre, 1),
                        tipo if tipo != "ninguna" else "falsa alarma",
                    ]
                )
    comunes = ["unidad", "dia", "km", "l100", "litros"]
    _escribir_csv(
        salidas / "combustible_diario.csv",
        [*comunes, "base_l100", "mediana_l100", "mad_l100", "z", "alerta", "anomalia_simulada"],
        diario,
    )
    _escribir_csv(
        salidas / "combustible_alertas.csv",
        [*comunes, "mediana_l100", "mad_l100", "z", "litros_sobre_lo_normal", "anomalia_simulada"],
        alertas,
    )
    _escribir_csv(
        salidas / "combustible_sensibilidad.csv",
        [
            "umbral",
            "faltantes_detectados",
            "faltantes",
            "ralenti_dias_marcados",
            "ralenti_dias",
            "ralenti_dias_hasta_alerta",
            "anomalias_detectadas",
            "anomalias_inyectadas",
            "falsas_alarmas",
            "falsas_por_mil_dias",
            "precision",
            "litros_detectados",
        ],
        [
            [
                e.umbral,
                e.faltantes_detectados,
                e.faltantes,
                e.ralenti_dias_marcados,
                e.ralenti_dias,
                "" if e.ralenti_dias_hasta_alerta is None else e.ralenti_dias_hasta_alerta,
                e.detectadas,
                e.inyectadas,
                e.falsas,
                round(e.falsas_por_mil, 2),
                round(e.precision, 3),
                round(e.litros_detectados, 1),
            ]
            for e in comb.curva
        ],
    )


def escribir(ruteo: Ruteo, comb: Combustible, salidas: Path, demanda: dm.Demanda | None = None) -> list[Path]:
    """Escribe todas las salidas de ``build`` y devuelve sus rutas."""
    salidas.mkdir(parents=True, exist_ok=True)
    planes = {"rutas_antes.geojson": ruteo.antes, "rutas_despues.geojson": ruteo.despues}
    if ruteo.despues_ventanas is not None:
        planes["rutas_despues_ventanas.geojson"] = ruteo.despues_ventanas
    for nombre, plan in planes.items():
        escribir_json(salidas / nombre, geojson_plan(ruteo, plan), compacto=True)
    escribir_json(salidas / "comparacion.json", comparacion(ruteo))
    datos = None if demanda is None else escenarios(demanda)
    if datos is not None:
        escribir_demanda(datos, salidas)
    escribir_json(salidas / "resumen.json", resumen(ruteo, comb, datos))
    escribir_combustible(comb, salidas)
    return sorted(p for p in salidas.iterdir() if p.is_file())
