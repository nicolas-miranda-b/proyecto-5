"""Figuras y cifras de la calidad del plan, su robustez, el horario y el control CUSUM.

Lee ``outputs/calidad.json``, ``outputs/linea_tiempo.json`` y ``outputs/combustible_control.json``
(los escribe ``build``) y deja:

* ``docs/img/metodos.png``: el manejo de cada método contra la cota inferior;
* ``docs/img/gantt.png``: el día de cada camión del plan recomendado;
* ``docs/img/robustez.png``: la probabilidad de llegar tarde por parada y las entregas tarde por día,
  con y sin holgura;
* ``docs/img/control_cusum.png``: el z robusto y el CUSUM de la unidad con ralentí;
* ``docs/img/deteccion_por_tamano.png``: qué detecta cada detector según el tamaño de la anomalía;
* una sección al final de ``outputs/reporte.md`` y el bloque ``cifras-calidad`` del README.

Misma paleta y reglas que :mod:`ruteo.reporte`: gris para lo de referencia, azul para lo recomendado,
rojo solo para el estado «en riesgo» o «alerta».
"""

from __future__ import annotations

import csv
import json
from pathlib import Path, PurePosixPath
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

from ruteo.reporte import (
    AZUL,
    CRITICO,
    EJE,
    GRIS_BASE,
    NARANJA,
    RETICULA,
    SUPERFICIE,
    TINTA,
    TINTA_2,
    _barra,
    _barra_h,
    _guardar,
    _limpiar,
    fmt,
)

MARCA_INICIO = "<!-- cifras-calidad:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->"
MARCA_FIN = "<!-- cifras-calidad:fin -->"

#: Margen (minutos entre el inicio de la atención y el cierre de la ventana) que se marca en riesgo.
MARGEN_RIESGO_MIN = 10

#: Gris claro para la espera en el Gantt: tiempo quieto, sin énfasis.
ESPERA = "#d5d5d5"


def _leer(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def _hora(minutos: float) -> str:
    m = round(minutos) + 8 * 60
    return f"{m // 60:02d}:{m % 60:02d}"


def _diferencia_bs(diferencia: float) -> str:
    """«por Bs 4 más por día», «al mismo costo» o «y Bs 4 menos por día»."""
    if diferencia > 0:
        return f"por Bs {fmt(diferencia, 0)} más por día"
    if diferencia < 0:
        return f"y Bs {fmt(-diferencia, 0)} menos por día"
    return "al mismo costo"


# --------------------------------------------------------------------------- #
# Métodos contra la cota
# --------------------------------------------------------------------------- #


def figura_metodos(salidas: Path, destino: Path) -> Path:
    """Minutos de manejo de cada método, con la cota inferior como referencia."""
    datos = _leer(salidas / "calidad.json")
    cota = datos["cota"]["manejo_min"]
    metodos = datos["metodos"]
    tope = max(m["manejo_min"] for m in metodos) * 1.95
    fig, ax = plt.subplots(figsize=(10.5, 0.62 * len(metodos) + 1.9))
    _limpiar(ax, ())
    ax.set_xlim(0, tope)
    ax.set_ylim(len(metodos) - 0.4, -0.9)
    ax.set_yticks(range(len(metodos)), [m["nombre"] for m in metodos], fontsize=9, color=TINTA)
    ax.set_xticks([0, 100, 200, 300, 400], ["0", "100", "200", "300", "400 min"], fontsize=8)
    ax.grid(axis="x", color=RETICULA, linewidth=1)
    ax.set_axisbelow(True)
    fig.canvas.draw()
    for i, m in enumerate(metodos):
        ortools = m["clave"].startswith("cvrp")
        _barra_h(ax, i, m["manejo_min"], 0.56, AZUL if ortools else GRIS_BASE)
        if m["sobre_cota_pct"] is None:
            extra = f"pasa la capacidad: {m['cajas_de_mas']} cajas de más"
        else:
            extra = f"+{fmt(m['sobre_cota_pct'])} % sobre la cota"
        tardes = m["ventanas_incumplidas"]
        detalle = (
            f"{fmt(m['manejo_min'])} min · {extra} · "
            f"{'todas a tiempo' if not tardes else f'{tardes} fuera de horario'} · Bs {fmt(m['costo_bs'], 0)}"
        )
        ax.text(
            m["manejo_min"] + tope * 0.01,
            i,
            detalle,
            va="center",
            fontsize=8,
            color=TINTA,
            fontweight="bold" if m["clave"] == "cvrptw" else "normal",
        )
    ax.axvline(cota, color=TINTA, linewidth=1.2, linestyle=(0, (4, 3)), zorder=4)
    ax.text(
        cota + tope * 0.008,
        -0.62,
        f"cota inferior: {fmt(cota)} min · ningún plan que respete la capacidad maneja menos",
        fontsize=8,
        color=TINTA,
        ha="left",
        va="center",
    )
    por_clave = {m["clave"]: m for m in metodos}
    heuristicas = [
        m["sobre_cota_pct"] for m in metodos if m["clave"] in ("vecino", "ahorros", "ahorros_local")
    ]
    titulo = (
        f"OR-Tools maneja a lo sumo {fmt(por_clave['cvrp']['sobre_cota_pct'])} % más que el óptimo;"
        f" las heurísticas de planilla, entre {fmt(min(heuristicas), 0)} % y {fmt(max(heuristicas), 0)} % más"
    )
    fig.suptitle(titulo, x=0.01, ha="left", fontsize=11, fontweight="bold")
    fig.text(
        0.01,
        0.01,
        f"Día normal: {datos['escenario']['pedidos']} pedidos, {datos['escenario']['camiones']} camiones de"
        f" {datos['escenario']['capacidad']} cajas. Minutos de manejo por día, sin atención ni esperas;"
        " todos medidos con las ventanas de los clientes. La cota es la relajación lineal con cortes de"
        " capacidad: con ventanas, el óptimo está más arriba. Datos simulados.",
        fontsize=7,
        color=TINTA_2,
        wrap=True,
    )
    fig.subplots_adjust(left=0.25, right=0.99, top=0.88, bottom=0.14)
    return _guardar(fig, destino / "metodos.png")


# --------------------------------------------------------------------------- #
# Gantt del plan recomendado
# --------------------------------------------------------------------------- #


def figura_gantt(salidas: Path, destino: Path) -> Path:
    """Un renglón por camión: manejo, espera y atención; en rojo las atenciones que empiezan a menos
    de :data:`MARGEN_RIESGO_MIN` minutos de que cierre la ventana."""
    horario = _leer(salidas / "linea_tiempo.json")["horario"]
    fig, ax = plt.subplots(figsize=(11, 0.62 * len(horario) + 1.9))
    _limpiar(ax, ())
    inicio = min(c["sale_min"] for c in horario)
    fin = max(c["vuelve_min"] for c in horario)
    desde, hasta = max(0, int(inicio // 60) * 60), min(480, int(fin // 60 + 1) * 60)
    ax.set_xlim(desde, hasta)
    ax.set_ylim(len(horario) - 0.4, -0.6)
    ax.set_xticks(range(desde, hasta + 1, 60), [_hora(m) for m in range(desde, hasta + 1, 60)], fontsize=8)
    ax.set_yticks(
        range(len(horario)),
        [f"Camión {c['camion']}  ({c['carga']} cajas)" for c in horario],
        fontsize=9,
        color=TINTA,
    )
    ax.grid(axis="x", color=RETICULA, linewidth=1)
    ax.set_axisbelow(True)
    color = {"manejo": AZUL, "espera": ESPERA}
    riesgo = 0
    for i, camion in enumerate(horario):
        margen = {p["inicia_min"]: p["margen_min"] for p in camion["paradas"]}
        for tramo in camion["tramos"]:
            ancho = tramo["fin_min"] - tramo["inicio_min"]
            if tramo["tipo"] == "atencion":
                en_riesgo = margen.get(tramo["inicio_min"], 999) < MARGEN_RIESGO_MIN
                riesgo += en_riesgo
                tono = CRITICO if en_riesgo else NARANJA
            else:
                tono = color[tramo["tipo"]]
            alto = 0.5 if tramo["tipo"] != "espera" else 0.26
            ax.add_patch(
                Rectangle(
                    (tramo["inicio_min"], i - alto / 2),
                    ancho,
                    alto,
                    facecolor=tono,
                    edgecolor=SUPERFICIE,
                    linewidth=0.6,
                    zorder=3,
                )
            )
        ax.text(camion["vuelve_min"] + 2, i, f"vuelve {_hora(camion['vuelve_min'])}", va="center", fontsize=8)
    for minuto, texto in (
        (180, "11:00 cierran las ventanas de la mañana"),
        (300, "13:00 las de media mañana"),
    ):
        if desde <= minuto <= hasta:
            ax.axvline(minuto, color=TINTA_2, linewidth=1, linestyle=(0, (3, 3)), zorder=2)
            ax.text(minuto + 1.5, -0.48, texto, fontsize=7.5, color=TINTA_2, va="center")
    ax.legend(
        handles=[
            Patch(facecolor=AZUL, label="maneja"),
            Patch(facecolor=NARANJA, label="atiende"),
            Patch(facecolor=CRITICO, label=f"atiende a menos de {MARGEN_RIESGO_MIN} min del cierre"),
            Patch(facecolor=ESPERA, label="espera que abra el cliente"),
        ],
        loc="upper left",
        bbox_to_anchor=(0, -0.08),
        ncol=4,
        fontsize=8,
    )
    ultimo = max(horario, key=lambda c: c["vuelve_min"])
    fig.suptitle(
        f"El plan recomendado: el último camión vuelve a las {_hora(ultimo['vuelve_min'])};"
        f" {riesgo} atenciones empiezan a menos de {MARGEN_RIESGO_MIN} minutos de que cierre su ventana",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.subplots_adjust(left=0.15, right=0.97, top=0.86, bottom=0.24)
    return _guardar(fig, destino / "gantt.png")


# --------------------------------------------------------------------------- #
# Robustez: con y sin holgura
# --------------------------------------------------------------------------- #


def figura_robustez(salidas: Path, destino: Path) -> Path:
    """Izquierda: probabilidad de llegar tarde a cada parada según su margen en el plan. Derecha:
    entregas tarde por día con cada holgura, con su costo."""
    rob = _leer(salidas / "calidad.json")["robustez"]
    planes = rob["planes"]
    fig, (izq, der) = plt.subplots(1, 2, figsize=(11.5, 4.4), gridspec_kw={"width_ratios": [1.15, 1]})

    _limpiar(izq, ("bottom", "left"))
    izq.grid(color=RETICULA, linewidth=1)
    izq.set_axisbelow(True)
    margen = [p["margen_min"] for p in rob["paradas"]]
    prob = [p["p_tarde_pct"]["0"] for p in rob["paradas"]]
    izq.scatter(
        [min(m, 120) for m in margen], prob, s=34, color=AZUL, edgecolors=SUPERFICIE, linewidths=1.2, zorder=3
    )
    izq.set_xlim(-3, 123)
    izq.set_ylim(-3, 100)
    izq.set_xticks([0, 30, 60, 90, 120], ["0", "30", "60", "90", "120 o más"])
    izq.set_xlabel("margen en el plan: minutos entre el inicio de la atención y el cierre de la ventana")
    izq.set_ylabel("días que llega tarde (%)")
    izq.set_title("Sin holgura: el riesgo está en las paradas con poco margen", fontsize=9.5)
    for p in sorted(rob["paradas"], key=lambda q: -q["p_tarde_pct"]["0"])[:2]:
        izq.annotate(
            f"cliente {p['cliente']} (camión {p['camion']}): {fmt(p['p_tarde_pct']['0'], 0)} %",
            (min(p["margen_min"], 120), p["p_tarde_pct"]["0"]),
            xytext=(12, -2),
            textcoords="offset points",
            fontsize=7.5,
            color=TINTA,
            va="center",
        )

    _limpiar(der, ("bottom",))
    der.set_yticks([])
    tope = max(max(p["tardias_media"] for p in planes) * 1.5, 0.5)
    der.set_ylim(0, tope)
    der.set_xlim(-0.6, len(planes) - 0.4)
    der.set_xticks(
        range(len(planes)),
        [
            "sin holgura\n(el publicado)" if p["holgura_min"] == 0 else f"{p['holgura_min']} min\nde holgura"
            for p in planes
        ],
        fontsize=8.5,
    )
    fig.canvas.draw()
    for i, p in enumerate(planes):
        _barra(der, i, p["tardias_media"], 0.5, GRIS_BASE if p["holgura_min"] == 0 else AZUL)
        der.text(
            i,
            p["tardias_media"] + tope * 0.03,
            f"{fmt(p['tardias_media'], 2)} por día\n"
            f"{fmt(p['p_alguna_tarde_pct'], 0)} % de los días con alguna\n"
            f"Bs {fmt(p['costo_bs'], 0)} · {fmt(p['km'])} km",
            ha="center",
            va="bottom",
            fontsize=8,
            color=TINTA,
        )
    der.axhline(0, color=EJE, linewidth=1)
    der.set_title("Entregas tarde por día, en promedio", fontsize=9.5)

    base, mejor = planes[0], planes[-1]
    fig.suptitle(
        f"Con {mejor['holgura_min']} minutos de holgura, las entregas tarde bajan de"
        f" {fmt(base['tardias_media'], 1)} a {fmt(mejor['tardias_media'], 2)} por día,"
        f" {_diferencia_bs(mejor['costo_bs'] - base['costo_bs'])}",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    s = rob["supuestos"]
    fig.text(
        0.01,
        0.0,
        f"{fmt(rob['dias_simulados'], 0)} días simulados por plan. Tráfico del día"
        f" ×{fmt(s['factor_dia'][0])} a ×{fmt(s['factor_dia'][2])}, cada tramo ×{fmt(s['factor_tramo'][0])}"
        f" a ×{fmt(s['factor_tramo'][2])}, atención de {fmt(s['atencion_min'][0], 0)} a"
        f" {fmt(s['atencion_min'][2], 0)} min (triangulares; supuestos). Holgura: el plan se resuelve con las"
        " ventanas cerradas antes y se mide con las originales.",
        fontsize=7,
        color=TINTA_2,
    )
    fig.subplots_adjust(left=0.07, right=0.99, top=0.84, bottom=0.2, wspace=0.12)
    return _guardar(fig, destino / "robustez.png")


# --------------------------------------------------------------------------- #
# Control de combustible: CUSUM
# --------------------------------------------------------------------------- #


def figura_cusum(salidas: Path, destino: Path, unidad: str = "U-08") -> Path:
    """La unidad con ralentí: el z robusto de cada día (arriba) y el CUSUM (abajo)."""
    control = _leer(salidas / "combustible_control.json")
    with (salidas / "combustible_diario.csv").open(encoding="utf-8", newline="") as archivo:
        filas = [f for f in csv.DictReader(archivo) if f["unidad"] == unidad]
    serie = next(u for u in control["unidades"] if u["unidad"] == unidad)
    dias = [int(f["dia"]) for f in filas]
    z = [float(f["z"]) if f["z"] else None for f in filas]
    tipo = [f["anomalia_simulada"] for f in filas]
    fig, (arriba, abajo) = plt.subplots(2, 1, figsize=(10, 5.2), sharex=True)
    ralenti = [d for d, t in zip(dias, tipo, strict=True) if t == "ralentí"]
    for ax in (arriba, abajo):
        _limpiar(ax, ("bottom",))
        ax.grid(axis="y", color=RETICULA, linewidth=1)
        ax.set_axisbelow(True)
        if ralenti:
            ax.axvspan(min(ralenti) - 0.5, max(ralenti) + 0.5, color="#f2f2f2", zorder=0)
    puntos = [(d, v) for d, v in zip(dias, z, strict=True) if v is not None]
    arriba.plot([d for d, _ in puntos], [v for _, v in puntos], color=AZUL, linewidth=1.6)
    arriba.axhline(control["tope_z"], color=CRITICO, linewidth=1, linestyle=(0, (4, 3)))
    arriba.text(1, control["tope_z"] + 0.3, f"umbral del z robusto: {fmt(control['tope_z'])}", fontsize=7.5)
    arriba.set_ylabel("z robusto")
    arriba.set_title(f"{unidad}: z robusto de cada día contra su historia sin alertas", fontsize=9.5)
    s = [(d, v) for d, v in zip(dias, serie["s"], strict=True) if v is not None]
    abajo.plot([d for d, _ in s], [v for _, v in s], color=AZUL, linewidth=1.6)
    abajo.axhline(control["h"], color=CRITICO, linewidth=1, linestyle=(0, (4, 3)))
    abajo.text(1, control["h"] + 0.3, f"umbral del CUSUM: h = {fmt(control['h'])}", fontsize=7.5)
    alarmas = [(d, v) for d, v, a in zip(dias, serie["s"], serie["alarma"], strict=True) if a]
    if alarmas:
        abajo.scatter(
            [d for d, _ in alarmas],
            [v for _, v in alarmas],
            s=42,
            color=CRITICO,
            edgecolors=SUPERFICIE,
            linewidths=1.4,
            zorder=5,
        )
    abajo.set_ylabel("CUSUM")
    abajo.set_xlabel("día")
    abajo.set_title(
        f"CUSUM: suma lo que el z pasa de {fmt(control['k'])} cada día y vuelve a 0 tras cada alarma",
        fontsize=9.5,
    )
    abajo.set_xticks([1, 15, 30, 45, 60, 75, 90])
    if ralenti:
        arriba.text(
            min(ralenti), arriba.get_ylim()[1], " ralentí simulado", fontsize=7.5, color=TINTA_2, va="top"
        )
    solo, con = control["flota"]["z"], control["flota"]["z_cusum"]
    fig.suptitle(
        f"Flota simulada, con el CUSUM: {con['ralenti_dias_marcados']} de {con['ralenti_dias']} días de"
        f" ralentí marcados (el z solo, {solo['ralenti_dias_marcados']}) y {con['falsas_alarmas']} falsas"
        f" alarmas (el z solo, {solo['falsas_alarmas']})",
        x=0.01,
        ha="left",
        fontsize=10.5,
        fontweight="bold",
    )
    fig.subplots_adjust(left=0.08, right=0.99, top=0.86, bottom=0.1, hspace=0.35)
    return _guardar(fig, destino / "control_cusum.png")


def figura_deteccion(salidas: Path, destino: Path) -> Path:
    """Probabilidad de detectar una anomalía sembrada según su tamaño: z solo y z + CUSUM."""
    val = _leer(salidas / "combustible_control.json")["validacion"]
    fig, ejes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    paneles = (
        ("picos", "Picos de un día (faltante)", "aumento del consumo ese día (%)"),
        (
            "alzas",
            f"Alzas de {val['duracion_alza_dias']} días (ralentí, desperfecto)",
            "aumento sostenido (%)",
        ),
    )
    for ax, (clave, titulo, eje_x) in zip(ejes, paneles, strict=True):
        _limpiar(ax, ("bottom", "left"))
        ax.grid(color=RETICULA, linewidth=1)
        ax.set_axisbelow(True)
        filas = val[clave]
        x = [f["magnitud_pct"] for f in filas]
        for detector, color, nombre in (
            ("z", GRIS_BASE, "z robusto solo"),
            ("z_cusum", AZUL, "z robusto + CUSUM"),
        ):
            y = [f[detector]["p_detecta_pct"] for f in filas]
            ax.plot(
                x,
                y,
                color=color,
                linewidth=2,
                marker="o",
                markersize=6,
                markeredgecolor=SUPERFICIE,
                label=nombre,
            )
        ax.set_title(titulo, fontsize=9.5)
        ax.set_xlabel(eje_x)
        ax.set_ylim(-3, 105)
        ax.set_xlim(0, max(x) * 1.08)
    ejes[0].set_ylabel("anomalías detectadas (%)")
    alzas = {f["magnitud_pct"]: f for f in val["alzas"]}
    cinco = alzas.get(5.0) or val["alzas"][1]
    falsas = val["falsas_por_mil_dias"]
    fig.suptitle(
        f"El CUSUM ve alzas de {fmt(cinco['magnitud_pct'], 0)} % que el z robusto casi no ve"
        f" ({fmt(cinco['z_cusum']['p_detecta_pct'], 0)} % contra {fmt(cinco['z']['p_detecta_pct'], 0)} %);"
        " en los picos no agrega nada",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.0,
        f"{val['replicas']} series simuladas por tamaño, con la variación diaria de la flota (±4,5 %)."
        f" Falsas alarmas en series limpias: {fmt(falsas['z'])} cada 1.000 días con el z solo,"
        f" {fmt(falsas['z_cusum'])} con el CUSUM. Umbrales fijados de antemano (z 3,5; CUSUM k 0,5 y h 5).",
        fontsize=7,
        color=TINTA_2,
    )
    leyenda = [
        Line2D([], [], color=GRIS_BASE, linewidth=2, marker="o", label="z robusto solo"),
        Line2D([], [], color=AZUL, linewidth=2, marker="o", label="z robusto + CUSUM"),
    ]
    ejes[1].legend(handles=leyenda, loc="lower right", fontsize=8)
    fig.subplots_adjust(left=0.07, right=0.99, top=0.85, bottom=0.2, wspace=0.08)
    return _guardar(fig, destino / "deteccion_por_tamano.png")


# --------------------------------------------------------------------------- #
# Cifras: reporte y bloque del README
# --------------------------------------------------------------------------- #


def _si(valor: bool) -> str:
    return "sí" if valor else "no"


def tabla_metodos(datos: dict[str, Any]) -> list[str]:
    lineas = [
        "| Método | Mira capacidad | Mira ventanas | km | Manejo (min) | Sobre la cota | Fuera de horario"
        " | Bs/día |",
        "|---|:---:|:---:|---:|---:|---:|---:|---:|",
    ]
    for m in datos["metodos"]:
        sobre = (
            f"pasa la capacidad ({m['cajas_de_mas']} cajas)"
            if m["sobre_cota_pct"] is None
            else f"+{fmt(m['sobre_cota_pct'])} %"
        )
        nombre = f"**{m['nombre']}**" if m["clave"] == "cvrptw" else m["nombre"]
        lineas.append(
            f"| {nombre} | {_si(m['mira_capacidad'])} | {_si(m['mira_ventanas'])} | {fmt(m['km'])}"
            f" | {fmt(m['manejo_min'])} | {sobre} | {m['ventanas_incumplidas']} | {fmt(m['costo_bs'], 0)} |"
        )
    lineas.append(f"| Cota inferior (relajación lineal) | | | | {fmt(datos['cota']['manejo_min'])} | | | |")
    return lineas


def tabla_robustez(rob: dict[str, Any]) -> list[str]:
    lineas = [
        "| Plan | km | Bs/día | Entregas tarde por día | Días con alguna tarde | El peor de cada diez días |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for p in rob["planes"]:
        nombre = (
            "Sin holgura (el publicado)" if p["holgura_min"] == 0 else f"{p['holgura_min']} min de holgura"
        )
        lineas.append(
            f"| {nombre} | {fmt(p['km'])} | {fmt(p['costo_bs'], 0)} | {fmt(p['tardias_media'], 2)}"
            f" | {fmt(p['p_alguna_tarde_pct'], 0)} % | {p['tardias_p90']} |"
        )
    return lineas


def tabla_control(control: dict[str, Any]) -> list[str]:
    flota, val = control["flota"], control["validacion"]
    alzas = val["alzas"]
    lineas = [
        "| Detector | Faltantes (flota) | Días de ralentí (flota) | Falsas alarmas (flota) |"
        + "".join(f" Alza de {fmt(a['magnitud_pct'], 0)} % |" for a in alzas)
        + " Falsas cada 1.000 días |",
        "|---|---:|---:|---:|" + "---:|" * len(alzas) + "---:|",
    ]
    for clave, nombre in (("z", "z robusto (el publicado)"), ("z_cusum", "z robusto + CUSUM")):
        f = flota[clave]
        lineas.append(
            f"| {nombre} | {f['faltantes_detectados']} de {f['faltantes']}"
            f" | {f['ralenti_dias_marcados']} de {f['ralenti_dias']} | {f['falsas_alarmas']} |"
            + "".join(f" {fmt(a[clave]['p_detecta_pct'], 0)} % |" for a in alzas)
            + f" {fmt(val['falsas_por_mil_dias'][clave])} |"
        )
    return lineas


def bloque_readme(salidas: Path) -> str:
    """Las cifras de la calidad del plan, su robustez y el control de combustible."""
    datos = _leer(salidas / "calidad.json")
    control = _leer(salidas / "combustible_control.json")
    por_clave = {m["clave"]: m for m in datos["metodos"]}
    lineas = [
        "**Qué tan bueno es el plan.** El mismo día normal, armado de siete maneras y medido igual. Ningún"
        f" plan que respete la capacidad maneja menos que la cota ({fmt(datos['cota']['manejo_min'])} min):"
        " la distancia a ella es lo más que un plan puede estar por encima del óptimo.",
        "",
        *tabla_metodos(datos),
    ]
    if "cvrptw" in por_clave and "insercion" in por_clave:
        tw, ins = por_clave["cvrptw"], por_clave["insercion"]
        lineas += [
            "",
            "La mejor heurística que respeta las ventanas (inserción) cuesta"
            f" Bs {fmt(ins['costo_bs'], 0)} por día; el plan de OR-Tools, Bs {fmt(tw['costo_bs'], 0)}:"
            f" Bs {fmt(ins['costo_bs'] - tw['costo_bs'], 0)} menos, frente a una línea base más dura que las"
            " zonas fijas.",
        ]
    if "robustez" in datos:
        rob = datos["robustez"]
        lineas += [
            "",
            f"**Robustez.** El mismo plan en {fmt(rob['dias_simulados'], 0)} días simulados con tráfico y"
            " atención variables (supuestos), con y sin holgura:",
            "",
            *tabla_robustez(rob),
        ]
    lineas += [
        "",
        "**Control de combustible.** El z robusto solo y sumado a un CUSUM, en la flota publicada y en"
        f" {control['validacion']['replicas']} series por tamaño con alzas sembradas de"
        f" {control['validacion']['duracion_alza_dias']} días:",
        "",
        *tabla_control(control),
    ]
    return "\n".join(lineas)


def actualizar_readme(readme: Path, bloque: str) -> bool:
    """Reemplaza lo que hay entre las marcas ``cifras-calidad``; si no están, no toca nada."""
    texto = readme.read_text(encoding="utf-8")
    if MARCA_INICIO not in texto or MARCA_FIN not in texto:
        return False
    antes, resto = texto.split(MARCA_INICIO, 1)
    _, despues = resto.split(MARCA_FIN, 1)
    readme.write_text(
        f"{antes}{MARCA_INICIO}\n{bloque}\n{MARCA_FIN}{despues}", encoding="utf-8", newline="\n"
    )
    return True


def _unidades_con_ralenti(salidas: Path) -> list[str]:
    with (salidas / "combustible_diario.csv").open(encoding="utf-8", newline="") as archivo:
        return sorted({f["unidad"] for f in csv.DictReader(archivo) if f["anomalia_simulada"] == "ralentí"})


#: Título de la sección que se agrega al final de ``reporte.md``.
SECCION = "## Calidad del plan, robustez y control CUSUM"


def generar(salidas: Path, imagenes: Path, readme: Path | None = None) -> list[Path]:
    """Las figuras nuevas, su sección en ``reporte.md`` y el bloque del README (si están las salidas
    de ``build``; con ``build --sin-calidad`` no hace nada)."""
    if not (salidas / "calidad.json").exists():
        return []
    imagenes.mkdir(parents=True, exist_ok=True)
    datos = _leer(salidas / "calidad.json")
    figuras = [figura_metodos(salidas, imagenes)]
    if (salidas / "linea_tiempo.json").exists():
        figuras.append(figura_gantt(salidas, imagenes))
    if "robustez" in datos:
        figuras.append(figura_robustez(salidas, imagenes))
    con_ralenti = _unidades_con_ralenti(salidas)
    if con_ralenti:
        figuras.append(figura_cusum(salidas, imagenes, con_ralenti[0]))
    figuras.append(figura_deteccion(salidas, imagenes))
    bloque = bloque_readme(salidas)
    escritas = list(figuras)
    reporte = salidas / "reporte.md"
    if reporte.exists():
        if imagenes.is_relative_to(salidas.parent):
            rel = PurePosixPath("..", *imagenes.relative_to(salidas.parent).parts)
        else:
            rel = PurePosixPath(imagenes.as_posix())
        enlaces = "\n\n".join(f"![{f.stem}]({rel / f.name})" for f in figuras)
        texto = reporte.read_text(encoding="utf-8").split(f"\n{SECCION}", 1)[0].rstrip("\n")
        reporte.write_text(f"{texto}\n\n{SECCION}\n\n{bloque}\n\n{enlaces}\n", encoding="utf-8", newline="\n")
        escritas.append(reporte)
    if readme is not None and actualizar_readme(readme, bloque):
        escritas.append(readme)
    return escritas
