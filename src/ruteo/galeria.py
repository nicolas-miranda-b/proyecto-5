"""Figuras y cifras de la calidad del plan, su robustez, el horario y el control CUSUM.

Lee ``outputs/calidad.json``, ``outputs/linea_tiempo.json`` y ``outputs/combustible_control.json``
(los escribe ``build``) y deja:

* ``docs/img/metodos.png``: el manejo de cada método contra la cota inferior;
* ``docs/img/gantt.png``: el día de cada camión, sin holgura y con la holgura del plan recomendado;
* ``docs/img/robustez.png``: la probabilidad de llegar tarde por parada y las entregas tarde por día,
  con y sin holgura;
* ``docs/img/control_cusum.png``: el z robusto y el CUSUM de la unidad con ralentí;
* ``docs/img/deteccion_por_tamano.png``: qué detecta cada detector según el tamaño de la anomalía;
* una sección al final de ``outputs/reporte.md`` y los bloques del README que llevan cifras de
  estos temas (:data:`BLOQUES`): el titular, la recomendación del día normal y la del combustible,
  las tablas de calidad y los límites. Todo lo que dicen sale de ``outputs/``.

**Qué plan es el recomendado.** El optimizado con ventanas resuelto con holgura (``recomendado`` en
``calidad.json``). El optimizado sin holgura se presenta como el paso anterior.

Misma paleta y reglas que :mod:`ruteo.reporte`: gris para lo de referencia, azul para lo recomendado,
rojo solo para el estado «en riesgo» o «alerta».
"""

from __future__ import annotations

import csv
import json
from pathlib import Path, PurePosixPath
from typing import Any

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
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
    _plural,
    fmt,
)


def marcas(nombre: str) -> tuple[str, str]:
    """Las dos marcas del README entre las que ``report`` escribe el bloque ``nombre``."""
    return (
        f"<!-- {nombre}:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->",
        f"<!-- {nombre}:fin -->",
    )


MARCA_INICIO, MARCA_FIN = marcas("cifras-calidad")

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
    metodos = filas_metodos(datos)
    titular = metodos[-1]  # el recomendado si lo hay; si no, el último método
    tope = max(m["manejo_min"] for m in metodos) * 1.95
    fig, ax = plt.subplots(figsize=(10.5, 0.62 * len(metodos) + 1.9))
    _limpiar(ax, ())
    ax.set_xlim(0, tope)
    ax.set_ylim(len(metodos) - 0.4, -0.9)
    ax.set_yticks(
        range(len(metodos)),
        [
            m["nombre"].replace(" y ", "\ny ") + " (recomendado)"
            if m["clave"] == "recomendado"
            else m["nombre"]
            for m in metodos
        ],
        fontsize=9,
        color=TINTA,
    )
    ax.set_xticks([0, 100, 200, 300, 400], ["0", "100", "200", "300", "400 min"], fontsize=8)
    ax.grid(axis="x", color=RETICULA, linewidth=1)
    ax.set_axisbelow(True)
    fig.canvas.draw()
    for i, m in enumerate(metodos):
        ortools = m["clave"].startswith("cvrp") or m["clave"] == "recomendado"
        _barra_h(ax, i, m["manejo_min"], 0.56, AZUL if ortools else GRIS_BASE)
        if m["sobre_cota_pct"] is None:
            extra = f"pasa la capacidad: {m['cajas_de_mas']} cajas de más"
        else:
            extra = f"+{fmt(m['sobre_cota_pct'])} % sobre la cota"
        tardes = m["ventanas_incumplidas"]
        horario = "todas a tiempo en el plan" if not tardes else f"{tardes} fuera de horario"
        detalle = f"{fmt(m['manejo_min'])} min · {extra} · {horario} · Bs {fmt(m['costo_bs'], 0)}"
        ax.text(
            m["manejo_min"] + tope * 0.01,
            i,
            detalle,
            va="center",
            fontsize=8,
            color=TINTA,
            fontweight="bold" if m is titular else "normal",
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
    heuristicas = [
        m["sobre_cota_pct"] for m in metodos if m["clave"] in ("vecino", "ahorros", "ahorros_local")
    ]
    # El titular es del plan que cumple los horarios; el CVRP sin ventanas queda más cerca de la
    # cota, pero no es un plan que se pueda entregar.
    quien = "El plan recomendado" if titular["clave"] == "recomendado" else "OR-Tools"
    titulo = (
        f"{quien} maneja como mucho {fmt(titular['sobre_cota_pct'])} % más que el óptimo;"
        f" las heurísticas de planilla, entre {fmt(min(heuristicas), 0)} % y {fmt(max(heuristicas), 0)} % más"
    )
    fig.suptitle(titulo, x=0.01, ha="left", fontsize=11, fontweight="bold")
    fig.text(
        0.01,
        0.01,
        f"Día normal: {datos['escenario']['pedidos']} pedidos, {datos['escenario']['camiones']} camiones de"
        f" {datos['escenario']['capacidad']} cajas. Minutos de manejo por día, sin atención ni esperas;"
        " todos medidos con las ventanas de los clientes. La cota es la relajación lineal con cortes de"
        " capacidad y no mira los horarios: el plan sin ventanas queda más cerca de ella porque los"
        " incumple. Datos simulados.",
        fontsize=7,
        color=TINTA_2,
        wrap=True,
    )
    fig.subplots_adjust(left=0.25, right=0.99, top=0.88, bottom=0.14)
    return _guardar(fig, destino / "metodos.png")


# --------------------------------------------------------------------------- #
# Gantt del plan recomendado
# --------------------------------------------------------------------------- #


def atenciones_en_riesgo(horario: list[dict[str, Any]]) -> int:
    """Atenciones que empiezan a menos de :data:`MARGEN_RIESGO_MIN` minutos del cierre de su ventana."""
    return sum(p["margen_min"] < MARGEN_RIESGO_MIN for c in horario for p in c["paradas"])


def _dibujar_gantt(ax: Axes, horario: list[dict[str, Any]], desde: int, hasta: int) -> None:
    """Un renglón por camión: manejo, espera y atención; en rojo las atenciones en riesgo."""
    _limpiar(ax, ())
    ax.set_xlim(desde, hasta)
    ax.set_ylim(len(horario) - 0.4, -0.75)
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
    for i, camion in enumerate(horario):
        margen = {p["inicia_min"]: p["margen_min"] for p in camion["paradas"]}
        for tramo in camion["tramos"]:
            ancho = tramo["fin_min"] - tramo["inicio_min"]
            if tramo["tipo"] == "atencion":
                en_riesgo = margen.get(tramo["inicio_min"], 999) < MARGEN_RIESGO_MIN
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
            ax.text(minuto + 1.5, -0.56, texto, fontsize=7.5, color=TINTA_2, va="center")


def figura_gantt(salidas: Path, destino: Path) -> Path:
    """El día de cada camión, un panel por plan: arriba el optimizado sin holgura y abajo el
    recomendado (con holgura), si ``build`` lo calculó. En rojo, las atenciones que empiezan a
    menos de :data:`MARGEN_RIESGO_MIN` minutos de que cierre la ventana que pidió el cliente."""
    tiempo = _leer(salidas / "linea_tiempo.json")
    rec = tiempo.get("recomendado")
    paneles = [("Sin holgura (el paso anterior)" if rec else "El plan optimizado", tiempo["horario"])]
    if rec:
        paneles.append((f"Con {rec['holgura_min']} minutos de holgura (el recomendado)", rec["horario"]))
    camiones = [c for _, horario in paneles for c in horario]
    inicio = min(c["sale_min"] for c in camiones)
    fin = max(c["vuelve_min"] for c in camiones)
    desde, hasta = max(0, int(inicio // 60) * 60), min(480, int(fin // 60 + 1) * 60)
    filas = [len(horario) for _, horario in paneles]
    fig, ejes = plt.subplots(
        len(paneles),
        1,
        figsize=(11, 0.56 * sum(filas) + 1.25 * len(paneles) + 1.0),
        gridspec_kw={"height_ratios": [f + 0.9 for f in filas]},
        squeeze=False,
    )
    for ax, (nombre, horario) in zip(ejes[:, 0], paneles, strict=True):
        _dibujar_gantt(ax, horario, desde, hasta)
        vuelve = _hora(max(c["vuelve_min"] for c in horario))
        ax.set_title(
            f"{nombre}: {_plural(atenciones_en_riesgo(horario), 'atención', 'atenciones')} a menos de"
            f" {MARGEN_RIESGO_MIN} min del cierre; el último camión vuelve a las {vuelve}",
            fontsize=9.5,
            pad=10,
        )
    fig.legend(
        handles=[
            Patch(facecolor=AZUL, label="maneja"),
            Patch(facecolor=NARANJA, label="atiende"),
            Patch(facecolor=CRITICO, label=f"atiende a menos de {MARGEN_RIESGO_MIN} min del cierre"),
            Patch(facecolor=ESPERA, label="espera que abra el cliente"),
        ],
        loc="lower left",
        bbox_to_anchor=(0.01, 0.0),
        ncol=4,
        fontsize=8,
    )
    riesgo = atenciones_en_riesgo(tiempo["horario"])
    if rec:
        riesgo_rec = atenciones_en_riesgo(rec["horario"])
        cuantas = (
            "ninguna atención empieza"
            if riesgo_rec == 0
            else f"{_plural(riesgo_rec, 'atención empieza', 'atenciones empiezan')}"
        )
        titulo = (
            f"Con {rec['holgura_min']} minutos de holgura, {cuantas} a menos de {MARGEN_RIESGO_MIN} minutos"
            f" del cierre de su ventana; sin holgura, {riesgo}"
        )
    else:
        ultimo = max(tiempo["horario"], key=lambda c: c["vuelve_min"])
        titulo = (
            f"El último camión vuelve a las {_hora(ultimo['vuelve_min'])};"
            f" {_plural(riesgo, 'atención empieza', 'atenciones empiezan')} a menos de"
            f" {MARGEN_RIESGO_MIN} minutos de que cierre su ventana"
        )
    fig.suptitle(titulo, x=0.01, ha="left", fontsize=11, fontweight="bold")
    alto = fig.get_figheight()
    fig.subplots_adjust(left=0.15, right=0.97, top=1 - 0.75 / alto, bottom=0.7 / alto, hspace=0.42)
    return _guardar(fig, destino / "gantt.png")


# --------------------------------------------------------------------------- #
# Robustez: con y sin holgura
# --------------------------------------------------------------------------- #


def figura_robustez(salidas: Path, destino: Path) -> Path:
    """Izquierda: probabilidad de llegar tarde a cada parada según su margen en el plan. Derecha:
    entregas tarde por día con cada holgura, con su costo."""
    datos = _leer(salidas / "calidad.json")
    rob = datos["robustez"]
    planes = rob["planes"]
    recomendada = datos["recomendado"]["holgura_min"] if "recomendado" in datos else None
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
        [_nombre_holgura(p["holgura_min"], recomendada, "\n") for p in planes],
        fontsize=8.5,
    )
    fig.canvas.draw()
    for i, p in enumerate(planes):
        # Azul solo el recomendado: el color marca la decisión, no una categoría.
        _barra(der, i, p["tardias_media"], 0.5, AZUL if p["holgura_min"] == recomendada else GRIS_BASE)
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
            fontweight="bold" if p["holgura_min"] == recomendada else "normal",
        )
    der.axhline(0, color=EJE, linewidth=1)
    der.set_title("Entregas tarde por día, en promedio", fontsize=9.5)

    base = planes[0]
    mejor = next((p for p in planes if p["holgura_min"] == recomendada), planes[-1])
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
# Cifras: reporte y bloques del README
# --------------------------------------------------------------------------- #


def _si(valor: bool) -> str:
    return "sí" if valor else "no"


def fmt_en(valor: float, decimales: int = 1) -> str:
    """Número en formato inglés (punto decimal y coma de miles), para el resumen en inglés."""
    return f"{valor:,.{decimales}f}"


def _nombre_holgura(minutos: int, recomendada: int | None, separador: str = " ") -> str:
    """«sin holgura (el paso anterior)», «15 min de holgura», «30 min de holgura (el recomendado)»."""
    if minutos == 0:
        return f"sin holgura{separador}(el paso anterior)" if recomendada is not None else "sin holgura"
    nombre = f"{minutos} min{separador}de holgura"
    return f"{nombre}{separador}(el recomendado)" if minutos == recomendada else nombre


def filas_metodos(datos: dict[str, Any]) -> list[dict[str, Any]]:
    """Los métodos de ``calidad.json`` y, al final, el plan recomendado (con holgura) medido igual."""
    filas = [dict(m) for m in datos["metodos"]]
    rec = datos.get("recomendado")
    if rec is not None:
        plan = rec["plan"]
        filas.append(
            {
                "clave": "recomendado",
                "nombre": rec["nombre"],
                "mira_capacidad": True,
                "mira_ventanas": True,
                "km": plan["km"],
                "manejo_min": rec["manejo_min"],
                "cajas_de_mas": plan["cajas_de_mas"],
                "ventanas_incumplidas": plan["ventanas_incumplidas"],
                "costo_bs": rec["costo_bs"],
                "sobre_cota_pct": rec["sobre_cota_pct"],
            }
        )
    return filas


def tabla_metodos(datos: dict[str, Any]) -> list[str]:
    lineas = [
        "| Método | Mira capacidad | Mira ventanas | km | Manejo (min) | Sobre la cota | Fuera de horario"
        " | Bs/día |",
        "|---|:---:|:---:|---:|---:|---:|---:|---:|",
    ]
    filas = filas_metodos(datos)
    for m in filas:
        sobre = (
            f"pasa la capacidad ({m['cajas_de_mas']} cajas)"
            if m["sobre_cota_pct"] is None
            else f"+{fmt(m['sobre_cota_pct'])} %"
        )
        nombre = m["nombre"]
        if m["clave"] == "recomendado":
            nombre = f"**{nombre} (el recomendado)**"
        elif m["clave"] == "cvrptw" and m is filas[-1]:
            nombre = f"**{nombre}**"
        lineas.append(
            f"| {nombre} | {_si(m['mira_capacidad'])} | {_si(m['mira_ventanas'])} | {fmt(m['km'])}"
            f" | {fmt(m['manejo_min'])} | {sobre} | {m['ventanas_incumplidas']} | {fmt(m['costo_bs'], 0)} |"
        )
    lineas.append(f"| Cota inferior (relajación lineal) | | | | {fmt(datos['cota']['manejo_min'])} | | | |")
    return lineas


def tabla_robustez(datos: dict[str, Any]) -> list[str]:
    rob = datos["robustez"]
    recomendada = datos["recomendado"]["holgura_min"] if "recomendado" in datos else None
    lineas = [
        "| Plan | km | Horas en ruta | Bs/día | Objetivo de la búsqueda (min) | Entregas tarde por día"
        " | Días con alguna tarde | El peor de cada diez días |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for p in rob["planes"]:
        nombre = _nombre_holgura(p["holgura_min"], recomendada)
        nombre = nombre[0].upper() + nombre[1:]
        if p["holgura_min"] == recomendada:
            nombre = f"**{nombre}**"
        objetivo = "" if p["objetivo_min"] is None else fmt(p["objetivo_min"], 2)
        lineas.append(
            f"| {nombre} | {fmt(p['km'])} | {fmt(p['horas'])} | {fmt(p['costo_bs'], 0)} | {objetivo}"
            f" | {fmt(p['tardias_media'], 2)} | {fmt(p['p_alguna_tarde_pct'], 0)} % | {p['tardias_p90']} |"
        )
    return lineas


def tabla_control(control: dict[str, Any]) -> list[str]:
    flota, val = control["flota"], control["validacion"]
    alzas = val["alzas"]
    lineas = [
        "| Detector | Faltantes (flota) | Días de ralentí (flota) | Falsas alarmas (flota)"
        " | Alertas que eran anomalías (flota) |"
        + "".join(f" Alza de {fmt(a['magnitud_pct'], 0)} % |" for a in alzas)
        + " Falsas cada 1.000 días |",
        "|---|---:|---:|---:|---:|" + "---:|" * len(alzas) + "---:|",
    ]
    for clave, nombre in (("z", "z robusto (el publicado)"), ("z_cusum", "z robusto + CUSUM")):
        f = flota[clave]
        lineas.append(
            f"| {nombre} | {f['faltantes_detectados']} de {f['faltantes']}"
            f" | {f['ralenti_dias_marcados']} de {f['ralenti_dias']} | {f['falsas_alarmas']}"
            f" | {fmt(100 * f['precision'], 0)} % |"
            + "".join(f" {fmt(a[clave]['p_detecta_pct'], 0)} % |" for a in alzas)
            + f" {fmt(val['falsas_por_mil_dias'][clave])} |"
        )
    return lineas


def _sin_holgura(datos: dict[str, Any]) -> dict[str, Any]:
    plan: dict[str, Any] = next(p for p in datos["robustez"]["planes"] if p["holgura_min"] == 0)
    return plan


def _con_holgura(datos: dict[str, Any]) -> dict[str, Any]:
    """La fila de la tabla de robustez del plan recomendado."""
    h = datos["recomendado"]["holgura_min"]
    plan: dict[str, Any] = next(p for p in datos["robustez"]["planes"] if p["holgura_min"] == h)
    return plan


def _holgura_gratis(datos: dict[str, Any]) -> bool:
    """Si el plan con holgura dura menos que el plan sin holgura (objetivo de la búsqueda). Con una
    búsqueda exacta no podría pasar, porque el plan con holgura resuelve un problema más
    restringido: cuando pasa, la holgura no cuesta nada y la razón es que la búsqueda no es exacta."""
    sin, con = _sin_holgura(datos)["objetivo_min"], _con_holgura(datos)["objetivo_min"]
    return sin is not None and con is not None and con < sin


def _texto_holgura(datos: dict[str, Any]) -> str:
    """Qué cuesta la holgura del plan recomendado, en km, horas y objetivo, y por qué."""
    rec = datos["recomendado"]
    sin, con = _sin_holgura(datos), _con_holgura(datos)
    texto = (
        f"El plan con {rec['holgura_min']} minutos de holgura recorre {fmt(con['km'])} km contra"
        f" {fmt(sin['km'])} del plan sin holgura, y sus rutas duran {fmt(con['horas'])} h contra"
        f" {fmt(sin['horas'])}"
    )
    if sin["objetivo_min"] is not None and con["objetivo_min"] is not None:
        texto += (
            f" (objetivo de la búsqueda: {fmt(con['objetivo_min'], 2)} min contra"
            f" {fmt(sin['objetivo_min'], 2)})"
        )
    texto += "."
    if _holgura_gratis(datos):
        limite = rec["plan"]["solver"]["limite_soluciones"]
        texto += (
            f" Que dure menos dice que la búsqueda, cortada en {fmt(limite, 0)} soluciones, no es"
            " exacta: todo plan que cumple las ventanas recortadas cumple también las originales, así"
            " que con una búsqueda exacta el plan con holgura nunca duraría menos."
        )
    return texto


def _alza_de_referencia(control: dict[str, Any]) -> dict[str, Any]:
    """El alza sembrada de 5 % (o, si no se sembró ese tamaño, la segunda más chica)."""
    alzas = control["validacion"]["alzas"]
    alza: dict[str, Any] = next((a for a in alzas if a["magnitud_pct"] == 5.0), alzas[min(1, len(alzas) - 1)])
    return alza


def _costo_del_cusum(control: dict[str, Any]) -> str:
    """«11 falsas alarmas en lugar de 4 (10,3 cada 1.000 días-camión en lugar de 3,8), y la
    precisión (alertas que eran anomalías) pasa de 83 % a 67 %»."""
    z, con = control["flota"]["z"], control["flota"]["z_cusum"]
    return (
        f"{_plural(con['falsas_alarmas'], 'falsa alarma', 'falsas alarmas')} en lugar de"
        f" {z['falsas_alarmas']} ({fmt(con['falsas_por_mil_dias'])} cada 1.000 días-camión en lugar de"
        f" {fmt(z['falsas_por_mil_dias'])}), y la precisión (alertas que eran anomalías) pasa de"
        f" {fmt(100 * z['precision'], 0)} % a {fmt(100 * con['precision'], 0)} %"
    )


def bloque_readme(salidas: Path) -> str:
    """Las cifras de la calidad del plan, su robustez y el control de combustible."""
    datos = _leer(salidas / "calidad.json")
    control = _leer(salidas / "combustible_control.json")
    filas = filas_metodos(datos)
    por_clave = {m["clave"]: m for m in filas}
    lineas = [
        "**Qué tan bueno es el plan.** El mismo día normal, armado con cada método y medido igual."
        f" Ningún plan que respete la capacidad maneja menos que la cota"
        f" ({fmt(datos['cota']['manejo_min'])} min): la distancia a ella es lo más que un plan puede"
        " estar por encima del óptimo.",
        "",
        *tabla_metodos(datos),
    ]
    mejor = por_clave.get("recomendado", por_clave.get("cvrptw"))
    if mejor is not None and "insercion" in por_clave:
        ins = por_clave["insercion"]
        quien = "el plan recomendado" if mejor["clave"] == "recomendado" else "el plan de OR-Tools"
        lineas += [
            "",
            "La mejor heurística que respeta las ventanas (inserción) cuesta"
            f" Bs {fmt(ins['costo_bs'], 0)} por día; {quien}, Bs {fmt(mejor['costo_bs'], 0)}:"
            f" Bs {fmt(ins['costo_bs'] - mejor['costo_bs'], 0)} menos, frente a una línea base más dura"
            " que las zonas fijas.",
        ]
    if mejor is not None and mejor["sobre_cota_pct"] is not None:
        quien = "del plan recomendado" if mejor["clave"] == "recomendado" else "del plan con ventanas"
        cvrp = por_clave["cvrp"]
        lineas += [
            "",
            "La cota no es el óptimo: su búsqueda de cortes es heurística y no mira las ventanas, así"
            f" que el «+{fmt(mejor['sobre_cota_pct'])} %» {quien} es una distancia máxima: el plan"
            f" maneja como mucho {fmt(mejor['sobre_cota_pct'])} % más que el óptimo. El"
            f" +{fmt(cvrp['sobre_cota_pct'])} % del CVRP sin ventanas no se le puede atribuir: ese plan"
            f" incumple {_plural(cvrp['ventanas_incumplidas'], 'horario', 'horarios')}.",
        ]
    if "robustez" in datos:
        rob = datos["robustez"]
        lineas += [
            "",
            f"**Robustez.** Cada plan en {fmt(rob['dias_simulados'], 0)} días simulados con tráfico y"
            " atención variables (supuestos). Los planes con holgura se resuelven con las ventanas"
            " cerradas antes y se miden con las que pidió cada cliente:",
            "",
            *tabla_robustez(datos),
        ]
        if "recomendado" in datos:
            lineas += [
                "",
                _texto_holgura(datos)
                + " En general la holgura cuesta algo, y se mide igual. La variabilidad de los tiempos"
                " es un supuesto (§ 9 de [`docs/metodo.md`](docs/metodo.md)).",
            ]
    lineas += [
        "",
        "**Control de combustible.** El z robusto solo y sumado a un CUSUM, en la flota publicada y en"
        f" {control['validacion']['replicas']} series por tamaño con alzas sembradas de"
        f" {control['validacion']['duracion_alza_dias']} días:",
        "",
        *tabla_control(control),
        "",
        f"Lo que cuesta el CUSUM en la flota simulada: {_costo_del_cusum(control)}.",
    ]
    return "\n".join(lineas)


# --- El titular, la recomendación y los límites: lo que el README dice con cifras ----------------- #

#: Cada salida del día sin solución, en inglés, para el resumen del titular.
SALIDA_EN = {
    "alquiler": "renting trucks",
    "segunda_vuelta": "a planned second trip with the same fleet",
    "postergar": "postponing the orders that do not fit",
    "ventanas": "widening the customers' time windows",
}


def _camiones_texto(plan: int, zonas: int) -> str:
    return f"sale con {plan} camiones en lugar de {zonas}" if plan != zonas else f"sale con {plan} camiones"


def _mismo_costo(costo: int, otro: int) -> str:
    """El costo de un plan frente a otro: «cuesta lo mismo (Bs 1.222)» o «cuesta Bs 1.226 en lugar
    de Bs 1.222»."""
    if costo == otro:
        return f"cuesta lo mismo (Bs {fmt(costo, 0)})"
    return f"cuesta Bs {fmt(costo, 0)} en lugar de Bs {fmt(otro, 0)}"


def _salida_del_dia_que_no_entra(salidas: Path) -> dict[str, Any] | None:
    """La salida recomendada del día sin solución, con el día y el alquiler para comparar."""
    ruta = salidas / "escenarios.json"
    if not ruta.exists():
        return None
    datos = _leer(ruta)
    rec = datos["recuperacion"]
    elegida = next((o for o in rec["opciones"] if o["recomendada"]), None)
    if elegida is None:
        return None
    alquiler = next((o for o in rec["opciones"] if o["clave"] == "alquiler" and o["factible"]), None)
    return {
        "dia": datos["dias"][rec["escenario"]],
        "elegida": elegida,
        "alquiler": None if alquiler is None or alquiler is elegida else alquiler,
    }


def bloque_titular(salidas: Path) -> str:
    """Lo primero que se lee: la decisión con sus cifras, la tabla de los tres planes del día normal
    y el mismo resumen en inglés."""
    datos = _leer(salidas / "calidad.json")
    control = _leer(salidas / "combustible_control.json")
    rec = datos["recomendado"]
    plan, ah, sim, h = rec["plan"], rec["ahorro"], rec["simulacion"], rec["holgura_min"]
    por_clave = {m["clave"]: m for m in datos["metodos"]}
    zonas, tw = por_clave["zonas"], por_clave["cvrptw"]
    sin = _sin_holgura(datos)
    pct = 100 * ah["costo_bs"] / zonas["costo_bs"]
    dias = sim["dias_simulados"]
    alza = _alza_de_referencia(control)
    z, con = control["flota"]["z"], control["flota"]["z_cusum"]
    igual = sin["costo_bs"] == rec["costo_bs"]
    decision = (
        f"**La decisión.** Planificar el día normal ({rec['pedidos']} pedidos, simulado) con rutas"
        f" optimizadas con capacidad y horarios y **{h} minutos de holgura**: el reparto"
        f" {_camiones_texto(plan['camiones'], zonas['camiones'])}, recorre {fmt(ah['km'])} km menos"
        f" (−{fmt(ah['km_pct'])} %) y cuesta **Bs {fmt(ah['costo_bs'], 0)} menos por día"
        f" ({fmt(pct, 0)} %)** que el plan por zonas fijas, y llega tarde"
        f" {fmt(sim['tardias_media'], 2)} veces por día en {fmt(dias, 0)} días simulados con tráfico"
        f" y atención variables. El mismo modelo sin holgura cumple {tw['a_tiempo']} de"
        f" {tw['pedidos']} horarios en el papel y llega tarde {fmt(sin['tardias_media'], 2)} veces por"
        f" día{', al mismo costo' if igual else ''}."
    )
    ademas = "**Además.**"
    camiones_en = (
        f"{plan['camiones']} trucks instead of {zonas['camiones']}"
        if plan["camiones"] != zonas["camiones"]
        else f"{plan['camiones']} trucks"
    )
    ingles = (
        "> **In English.** Delivery routing in Santa Cruz de la Sierra, Bolivia, on the real road"
        " network (OpenStreetMap); orders, fleet, costs and travel-time variability are simulated or"
        f" assumed. **Recommended for a {rec['pedidos']}-order day: OR-Tools routes with capacity and"
        f" time windows, planned with {h}-minute buffers:** {camiones_en},"
        f" {fmt_en(ah['km'])} km less (−{fmt_en(ah['km_pct'])} %) and **Bs"
        f" {fmt_en(ah['costo_bs'], 0)} a day less ({fmt_en(pct, 0)} %)** than fixed zones, at most"
        f" {fmt_en(rec['sobre_cota_pct'])} % above a lower bound on driving time, and late"
        f" {fmt_en(sim['tardias_media'], 2)} times a day over {fmt_en(dias, 0)} simulated days"
        f" ({fmt_en(sin['tardias_media'], 2)} without buffers{', at the same cost' if igual else ''})."
    )
    salida = _salida_del_dia_que_no_entra(salidas)
    if salida is not None:
        elegida, alquiler, dia = salida["elegida"], salida["alquiler"], salida["dia"]
        ademas += (
            f" El día de {dia['pedidos']} pedidos, que no entra en una vuelta por camión:"
            f" **{elegida['nombre'].lower()}**, Bs {fmt(elegida['costo_bs'], 0)} por día"
        )
        ingles += (
            f" When {dia['pedidos']} orders do not fit in one trip per truck:"
            f" **{SALIDA_EN[elegida['clave']]} (Bs {fmt_en(elegida['costo_bs'], 0)} a day)**"
        )
        if alquiler is not None:
            ademas += f", contra Bs {fmt(alquiler['costo_bs'], 0)} de {alquiler['nombre'].lower()}"
            ingles += (
                f", against Bs {fmt_en(alquiler['costo_bs'], 0)} for renting"
                f" {alquiler['camiones_alquilados']} trucks"
            )
        ademas += "."
        ingles += "."
    ademas += (
        f" Combustible: un CUSUM sobre el z robusto detecta {fmt(alza['z_cusum']['p_detecta_pct'], 0)} %"
        f" de las alzas sostenidas de {fmt(alza['magnitud_pct'], 0)} % (el z solo,"
        f" {fmt(alza['z']['p_detecta_pct'], 0)} %); a cambio, en la flota simulada la precisión baja de"
        f" {fmt(100 * z['precision'], 0)} % a {fmt(100 * con['precision'], 0)} %."
    )
    ingles += (
        f" Fuel: a CUSUM on a robust z-score catches {fmt_en(alza['z_cusum']['p_detecta_pct'], 0)} %"
        f" of sustained {fmt_en(alza['magnitud_pct'], 0)} % increases (z-score alone:"
        f" {fmt_en(alza['z']['p_detecta_pct'], 0)} %), while precision drops from"
        f" {fmt_en(100 * z['precision'], 0)} % to {fmt_en(100 * con['precision'], 0)} %."
    )

    def tarde(p: dict[str, Any]) -> str:
        return f"{fmt(p['tardias_media'], 2)} (alguna en el {fmt(p['p_alguna_tarde_pct'], 0)} % de los días)"

    def fila(nombre: str, celdas: list[str], negrita: bool = False) -> str:
        todas = [nombre, *celdas]
        return "| " + " | ".join(f"**{c}**" if negrita else c for c in todas) + " |"

    tabla = [
        "| Plan del día normal | Camiones | km | Bs por día | A tiempo en el plan"
        " | Entregas tarde por día, simulado | Manejo sobre la cota |",
        "|---|---:|---:|---:|---:|---:|---:|",
        fila(
            "Hoy: zonas fijas",
            [
                str(zonas["camiones"]),
                fmt(zonas["km"]),
                fmt(zonas["costo_bs"], 0),
                f"{zonas['a_tiempo']} de {zonas['pedidos']}",
                "no se simuló",
                "pasa la capacidad"
                if zonas["sobre_cota_pct"] is None
                else f"como mucho +{fmt(zonas['sobre_cota_pct'])} %",
            ],
        ),
        fila(
            "Optimizado sin holgura (el paso anterior)",
            [
                str(tw["camiones"]),
                fmt(tw["km"]),
                fmt(tw["costo_bs"], 0),
                f"{tw['a_tiempo']} de {tw['pedidos']}",
                tarde(sin),
                f"como mucho +{fmt(tw['sobre_cota_pct'])} %",
            ],
        ),
        fila(
            f"Optimizado con {h} min de holgura (el recomendado)",
            [
                str(plan["camiones"]),
                fmt(plan["km"]),
                fmt(rec["costo_bs"], 0),
                f"{rec['a_tiempo']} de {rec['pedidos']}",
                tarde(sim),
                f"como mucho +{fmt(rec['sobre_cota_pct'])} %",
            ],
            negrita=True,
        ),
    ]
    nota = (
        "Calles reales (OpenStreetMap); pedidos, flota, costos de tripulación y variabilidad de los"
        " tiempos, simulados o supuestos. «Sobre la cota» es lo más que el plan puede manejar por encima"
        " del óptimo."
    )
    return "\n".join([decision, "", *tabla, "", f"{ademas} {nota}", "", ingles])


def bloque_dia_normal(salidas: Path) -> str:
    """La recomendación del día normal: el plan con holgura, por qué con holgura (el plan sin
    holgura como paso anterior) y qué tan bueno es contra la cota."""
    datos = _leer(salidas / "calidad.json")
    rec = datos["recomendado"]
    plan, ah, sim, h = rec["plan"], rec["ahorro"], rec["simulacion"], rec["holgura_min"]
    por_clave = {m["clave"]: m for m in datos["metodos"]}
    zonas, tw, cvrp = por_clave["zonas"], por_clave["cvrptw"], por_clave["cvrp"]
    sin = _sin_holgura(datos)
    riesgo = atenciones_en_riesgo(_leer(salidas / "linea_tiempo.json")["horario"])
    pct = 100 * ah["costo_bs"] / zonas["costo_bs"]
    sobrecarga = f"pasa la capacidad en {zonas['cajas_de_mas']} cajas y " if zonas["cajas_de_mas"] else ""
    parrafos = [
        f"**El día normal: rutas optimizadas con capacidad y horarios, planificadas con {h} minutos de"
        f" holgura.** El mismo reparto de {rec['pedidos']} pedidos"
        f" {_camiones_texto(plan['camiones'], zonas['camiones'])}, recorre {fmt(ah['km'])} km menos y"
        f" cuesta Bs {fmt(ah['costo_bs'], 0)} menos por día ({fmt(pct, 0)} %). El plan por zonas"
        f" {sobrecarga}deja {_plural(zonas['pedidos'] - zonas['a_tiempo'], 'pedido', 'pedidos')} sin"
        " entregar a tiempo.",
        f"**Por qué con holgura.** El paso anterior es el mismo modelo sin holgura. En el plan cumple"
        f" {tw['a_tiempo']} de {tw['pedidos']} horarios, pero"
        f" {_plural(riesgo, 'atención empieza', 'atenciones empiezan')} a menos de {MARGEN_RIESGO_MIN}"
        " minutos del cierre de su ventana. Con tráfico y atenciones que varían como en un día real"
        f" (supuestos; {fmt(sim['dias_simulados'], 0)} días simulados) llega tarde"
        f" {fmt(sin['tardias_media'], 2)} veces por día, y alguna entrega llega tarde en el"
        f" {fmt(sin['p_alguna_tarde_pct'], 0)} % de los días. Resuelto con las ventanas cerradas {h}"
        f" minutos antes, {_mismo_costo(rec['costo_bs'], sin['costo_bs'])}, recorre {fmt(plan['km'])} km"
        f" en lugar de {fmt(sin['km'])} y llega tarde {fmt(sim['tardias_media'], 2)} veces por día"
        f" (alguna en el {fmt(sim['p_alguna_tarde_pct'], 0)} % de los días). Ese es el plan"
        " recomendado, y el que se publica para la página en la clave `recomendado`.",
    ]
    calidad = (
        "**Qué tan bueno es.** No solo es mejor que las zonas fijas: contra una cota inferior del"
        f" manejo, el plan recomendado está como mucho {fmt(rec['sobre_cota_pct'])} % por encima del"
        f" óptimo (el plan sin holgura, {fmt(tw['sobre_cota_pct'])} %). Un CVRP que ignora los horarios"
        f" queda a {fmt(cvrp['sobre_cota_pct'])} % de la cota, pero incumple"
        f" {_plural(cvrp['ventanas_incumplidas'], 'ventana', 'ventanas')}: no es un plan que se pueda"
        " entregar."
    )
    if "insercion" in por_clave:
        calidad += (
            " Frente a la mejor heurística que respeta los horarios, el recomendado ahorra"
            f" Bs {fmt(por_clave['insercion']['costo_bs'] - rec['costo_bs'], 0)} por día."
        )
    return "\n\n".join([*parrafos, calidad])


def bloque_combustible(salidas: Path) -> str:
    """La recomendación del combustible: lo que gana el CUSUM y lo que cuesta."""
    control = _leer(salidas / "combustible_control.json")
    dias_unidad = _leer(salidas / "resumen.json")["combustible"]["dias_unidad_revisados"]
    z = control["flota"]["z"]
    alza = _alza_de_referencia(control)
    demora = z["ralenti_dias_hasta_alerta"]
    if demora is None:
        ralenti = "no marca el ralentí"
    elif demora == 1:
        ralenti = "el ralentí desde su primer día"
    else:
        ralenti = f"el ralentí al día {demora}"
    return (
        "**Combustible: revisar cada día las alertas del detector, y sumarle un CUSUM sabiendo lo que"
        f" cuesta.** El z robusto marca {z['faltantes_detectados']} de {z['faltantes']} faltantes"
        f" simulados el mismo día y {ralenti}, con"
        f" {_plural(z['falsas_alarmas'], 'falsa alarma', 'falsas alarmas')} en {fmt(dias_unidad, 0)}"
        f" días-camión. Pero un alza de {fmt(alza['magnitud_pct'], 0)} % sostenida"
        f" {control['validacion']['duracion_alza_dias']} días casi no la ve"
        f" ({fmt(alza['z']['p_detecta_pct'], 0)} % de las sembradas); con un CUSUM encima,"
        f" {fmt(alza['z_cusum']['p_detecta_pct'], 0)} %. El costo, en la misma flota simulada:"
        f" {_costo_del_cusum(control)}."
    )


def bloque_limites(salidas: Path) -> str:
    """Los límites que llevan cifras de la calidad, la robustez, el CUSUM y la línea base."""
    datos = _leer(salidas / "calidad.json")
    control = _leer(salidas / "combustible_control.json")
    rec = datos["recomendado"]
    h = rec["holgura_min"]
    por_clave = {m["clave"]: m for m in datos["metodos"]}
    tw, cvrp = por_clave["cvrptw"], por_clave["cvrp"]
    alza = _alza_de_referencia(control)
    base = datos["linea_base_con_recarga"]
    con, sin = base["con_recarga"], base["sin_recarga"]
    ahorro = next(a for a in base["ahorro"] if a["holgura_min"] == h)
    a_con, a_sin = ahorro["con_recarga"]["costo_bs"], ahorro["sin_recarga"]["costo_bs"]
    if _holgura_gratis(datos):
        holgura = (
            "**La holgura sale gratis solo porque la búsqueda no es exacta.**"
            f" {_texto_holgura(datos)} Con otro día, otra semilla u otro límite de soluciones la holgura"
            " puede costar algo; se mide igual."
        )
    else:
        holgura = f"**Lo que cuesta la holgura.** {_texto_holgura(datos)}"
    conservador = (
        " La cifra principal usa la línea base sin recarga, que cuesta menos porque deja pedidos sin"
        " entregar: el ahorro publicado es el menor de los dos."
        if a_con > a_sin
        else " La cifra principal usa la línea base sin recarga."
    )
    limites = [
        f"**Optimizado, como mucho a {fmt(rec['sobre_cota_pct'])} % del óptimo.** Es la distancia del"
        f" plan recomendado a la cota inferior del manejo (el plan sin holgura,"
        f" {fmt(tw['sobre_cota_pct'])} %). La cota no mira las ventanas y su búsqueda de cortes es"
        " heurística: el óptimo está entre la cota y el plan, así que la distancia real es como mucho"
        f" esa. El {fmt(cvrp['sobre_cota_pct'])} % es del CVRP sin ventanas, que incumple"
        f" {_plural(cvrp['ventanas_incumplidas'], 'horario', 'horarios')}: no vale para un plan que los"
        " cumple.",
        holgura,
        "**La holgura y la simulación son solo del día normal.** Los planes del día de demanda alta (la"
        " segunda vuelta y las demás salidas) se resolvieron sin holgura y no se simularon con tiempos"
        " variables.",
        "**Robustez con tiempos supuestos.** El tráfico y la atención se simulan con triangulares"
        " elegidas a mano; con el GPS de la flota se miden por tramo y por hora. El chofer de la"
        " simulación no reordena la ruta si viene atrasado. La holgura de"
        f" {h} minutos se eligió mirando estos mismos días simulados: no hay una muestra aparte que la"
        " confirme. El plan por zonas no se simuló: la comparación de tardanzas es entre planes"
        " optimizados.",
        f"**El CUSUM avisa más y acierta menos.** Ve alzas de {fmt(alza['magnitud_pct'], 0)} % que el z"
        f" casi no ve, y a cambio, en la flota simulada, da {_costo_del_cusum(control)}. No separa un"
        " desperfecto de un cambio legítimo de carga o de ruta.",
        "**Sin ventana móvil en el detector.** Cada camión se compara con toda su historia anterior sin"
        " alertas. Si su consumo cambia de nivel por una razón legítima (otra ruta, más carga, la"
        " temporada de lluvias), el detector sigue comparando con la historia vieja hasta que alguien la"
        " reinicia a mano. Una ventana móvil lo haría sola; no se implementó, porque la flota simulada"
        " no tiene cambios legítimos de nivel contra los que medir cuántos días tendría que abarcar.",
        "**La línea base no usa la misma regla los dos días.** El día normal el plan manual no vuelve a"
        f" cargar: sale con {sin['cajas_de_mas']} cajas de más y"
        f" {_plural(sin['pedidos'] - sin['entregados'], 'pedido no entra', 'pedidos no entran')} en el"
        " camión. El día de demanda alta, el chofer vuelve al depósito cuando el próximo pedido ya no"
        f" le entra. Con esa regla también el día normal, el plan manual entregaría {con['entregados']}"
        f" de {con['pedidos']} pedidos ({con['a_tiempo']} a tiempo) con {con['vueltas']} vueltas,"
        f" {fmt(con['km'])} km y Bs {fmt(con['costo_bs'], 0)}, y el ahorro del plan recomendado sería de"
        f" Bs {fmt(a_con, 0)} por día ({fmt(100 * a_con / con['costo_bs'], 0)} %) en lugar de"
        f" Bs {fmt(a_sin, 0)} ({fmt(100 * a_sin / sin['costo_bs'], 0)} %).{conservador} Es un dato de"
        " sensibilidad (`linea_base_con_recarga` en `outputs/calidad.json`): la línea base no cambia.",
    ]
    return "\n".join(f"- {limite}" for limite in limites)


def bloques_readme(salidas: Path) -> dict[str, str]:
    """Los bloques del README que escribe este módulo, por nombre de marca. Los que hablan del plan
    recomendado solo están si ``build`` lo calculó (no con ``--sin-ventanas``)."""
    bloques = {
        "cifras-calidad": bloque_readme(salidas),
        "recomendacion-combustible": bloque_combustible(salidas),
    }
    if "recomendado" in _leer(salidas / "calidad.json"):
        bloques["titular"] = bloque_titular(salidas)
        bloques["recomendacion-dia-normal"] = bloque_dia_normal(salidas)
        bloques["limites-calidad"] = bloque_limites(salidas)
    return bloques


#: Nombres de los bloques del README que puede escribir :func:`bloques_readme`.
BLOQUES = (
    "titular",
    "recomendacion-dia-normal",
    "recomendacion-combustible",
    "cifras-calidad",
    "limites-calidad",
)


def actualizar_bloque(readme: Path, nombre: str, bloque: str) -> bool:
    """Reemplaza lo que hay entre las marcas del bloque ``nombre``; si no están, no toca nada."""
    inicio, fin = marcas(nombre)
    texto = readme.read_text(encoding="utf-8")
    if inicio not in texto or fin not in texto:
        return False
    antes, resto = texto.split(inicio, 1)
    _, despues = resto.split(fin, 1)
    readme.write_text(f"{antes}{inicio}\n{bloque}\n{fin}{despues}", encoding="utf-8", newline="\n")
    return True


def actualizar_readme(readme: Path, bloque: str) -> bool:
    """Reemplaza lo que hay entre las marcas ``cifras-calidad``; si no están, no toca nada."""
    return actualizar_bloque(readme, "cifras-calidad", bloque)


def _unidades_con_ralenti(salidas: Path) -> list[str]:
    with (salidas / "combustible_diario.csv").open(encoding="utf-8", newline="") as archivo:
        return sorted({f["unidad"] for f in csv.DictReader(archivo) if f["anomalia_simulada"] == "ralentí"})


#: Título de la sección que se agrega al final de ``reporte.md``.
SECCION = "## Calidad del plan, robustez y control CUSUM"


def generar(salidas: Path, imagenes: Path, readme: Path | None = None) -> list[Path]:
    """Las figuras nuevas, su sección en ``reporte.md`` y los bloques del README (si están las
    salidas de ``build``; con ``build --sin-calidad`` no hace nada)."""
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
    bloques = bloques_readme(salidas)
    escritas = list(figuras)
    reporte = salidas / "reporte.md"
    if reporte.exists():
        if imagenes.is_relative_to(salidas.parent):
            rel = PurePosixPath("..", *imagenes.relative_to(salidas.parent).parts)
        else:
            rel = PurePosixPath(imagenes.as_posix())
        enlaces = "\n\n".join(f"![{f.stem}]({rel / f.name})" for f in figuras)
        cuerpo = bloques["cifras-calidad"]
        if "limites-calidad" in bloques:
            cuerpo += f"\n\n**Límites de estas cifras.**\n\n{bloques['limites-calidad']}"
        texto = reporte.read_text(encoding="utf-8").split(f"\n{SECCION}", 1)[0].rstrip("\n")
        reporte.write_text(f"{texto}\n\n{SECCION}\n\n{cuerpo}\n\n{enlaces}\n", encoding="utf-8", newline="\n")
        escritas.append(reporte)
    if readme is not None:
        # Se escriben todos los bloques cuyas marcas estén en el README (sin cortocircuito).
        tocados = [actualizar_bloque(readme, nombre, bloque) for nombre, bloque in bloques.items()]
        if any(tocados):
            escritas.append(readme)
    return escritas
