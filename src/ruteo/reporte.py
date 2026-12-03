"""``report``: figuras en ``docs/img/``, un reporte en ``outputs/reporte.md`` y el bloque de cifras
del ``README.md`` (entre las marcas :data:`MARCA_INICIO` y :data:`MARCA_FIN`).

Lee solo ``outputs/`` (lo que escribió ``build``) y la red vial para el fondo de los mapas.

Paleta: la de referencia del método de visualización (superficie blanca, tintas de texto gris
oscuro y gris medio, retícula en un gris apenas distinto del fondo). Las rutas se dibujan en
pequeños múltiplos (un panel por camión, su ruta en azul y las demás en gris) porque seis colores
a la vez en un mapa no se distinguen bien con daltonismo.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.axes import Axes
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as MplPath

from ruteo.config import (
    ALQUILER_CAMION_DIA_BS,
    CONSUMO_REPARTO_L100,
    DEMO_URL,
    DIAS_REPARTO_ANIO,
    PRECIO_DIESEL_BS,
)
from ruteo.red import cargar_vias

SUPERFICIE = "#ffffff"
TINTA = "#191919"
TINTA_2 = "#666666"
RETICULA = "#e7e7e7"
EJE = "#c2c2c2"
AZUL = "#257de0"  # serie 1
NARANJA = "#f47230"  # serie 2
GRIS_BASE = "#9c9c9c"  # el plan de hoy: referencia, sin énfasis
CRITICO = "#dc3c3d"  # estado: alerta
CONTEXTO = "#d5d5d5"  # rutas de los otros camiones en el mapa
CALLES = "#ececec"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.edgecolor": EJE,
        "axes.labelcolor": TINTA_2,
        "axes.titlecolor": TINTA,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "xtick.color": TINTA_2,
        "ytick.color": TINTA_2,
        "text.color": TINTA,
        "figure.facecolor": SUPERFICIE,
        "axes.facecolor": SUPERFICIE,
        "savefig.facecolor": SUPERFICIE,
        "legend.frameon": False,
        "svg.hashsalt": "ruteo",
    }
)


def fmt(valor: float, decimales: int = 1) -> str:
    """Número en formato español: coma decimal y punto de miles."""
    texto = f"{valor:,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def horas_min(minutos: float) -> str:
    m = round(minutos)
    return f"{m // 60} h {m % 60:02d} min"


def _leer(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def leer_calidad(salidas: Path) -> dict[str, Any] | None:
    """``calidad.json`` si ``build`` dejó en él un plan recomendado (el CVRPTW con holgura); si no
    (``--sin-calidad`` o ``--sin-ventanas``), ``None``."""
    ruta = salidas / "calidad.json"
    if not ruta.exists():
        return None
    datos: dict[str, Any] = _leer(ruta)
    return datos if "recomendado" in datos else None


def _limpiar(ax: Axes, ejes: Sequence[str] = ("bottom",)) -> None:
    for lado in ("top", "right", "left", "bottom"):
        ax.spines[lado].set_visible(lado in ejes)
    ax.tick_params(length=0)


def _guardar(fig: Figure, ruta: Path) -> Path:
    fig.savefig(ruta, dpi=150, bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)
    return ruta


# --------------------------------------------------------------------------- #
# Mapa de rutas
# --------------------------------------------------------------------------- #


def _rutas_geojson(geo: dict[str, Any]) -> list[dict[str, Any]]:
    return [f for f in geo["features"] if f["properties"]["tipo"] == "ruta"]


def figura_mapa(salidas: Path, vias_json: Path, destino: Path) -> Path:
    """Pequeños múltiplos: una fila por plan, un panel por camión. El de abajo es el recomendado
    (el optimizado con ventanas y holgura) si ``build`` lo calculó; si no, el optimizado con
    ventanas, y si tampoco se resolvió (``build --sin-ventanas``), el CVRP."""
    comp = _leer(salidas / "comparacion.json")
    con = comp["con_ventanas"]
    calidad = leer_calidad(salidas)
    if calidad is not None and (salidas / "rutas_recomendado.geojson").exists():
        rec = calidad["recomendado"]
        antes, despues = con["antes"], rec["plan"]
        titulo = f"Recomendado: optimizado con ventanas y {rec['holgura_min']} min de holgura"
        geo = "rutas_recomendado.geojson"
    elif "despues" in con:
        antes, despues = con["antes"], con["despues"]
        titulo, geo = "Después: optimizado con ventanas (CVRPTW)", "rutas_despues_ventanas.geojson"
    else:
        antes, despues = comp["sin_ventanas"]["antes"], comp["sin_ventanas"]["despues"]
        titulo, geo = "Después: optimizado (CVRP)", "rutas_despues.geojson"
    filas = [
        ("Antes: zonas fijas", antes, _leer(salidas / "rutas_antes.geojson")),
        (titulo, despues, _leer(salidas / geo)),
    ]
    capacidad = comp["escenario"]["capacidad"]
    lon_d, lat_d = comp["escenario"]["deposito"]
    clientes = {c["cliente"]: c for c in comp["clientes"]}
    lons = [c["lon"] for c in comp["clientes"]] + [lon_d]
    lats = [c["lat"] for c in comp["clientes"]] + [lat_d]
    margen = 0.012
    xlim = (min(lons) - margen, max(lons) + margen)
    ylim = (min(lats) - margen, max(lats) + margen)
    aspecto = 1 / math.cos(math.radians(sum(ylim) / 2))

    calles = [
        [(p[0], p[1]) for p in via["puntos"]]
        for via in cargar_vias(vias_json)
        if any(xlim[0] <= p[0] <= xlim[1] and ylim[0] <= p[1] <= ylim[1] for p in via["puntos"])
    ]
    columnas = max(len(plan["rutas"]) for _, plan, _ in filas)
    alto_panel = 2.35 * (ylim[1] - ylim[0]) * aspecto / (xlim[1] - xlim[0])
    fig, ejes = plt.subplots(len(filas), columnas, figsize=(2.35 * columnas, alto_panel * len(filas) + 1.1))
    for fila, (titulo, plan, geo) in enumerate(filas):
        lineas = {f["properties"]["camion"]: f["geometry"]["coordinates"] for f in _rutas_geojson(geo)}
        for col in range(columnas):
            ax = ejes[fila][col]
            ax.set_xlim(*xlim)
            ax.set_ylim(*ylim)
            ax.set_aspect(aspecto)
            ax.set_xticks([])
            ax.set_yticks([])
            for lado in ax.spines.values():
                lado.set_color(RETICULA)
            if col >= len(plan["rutas"]):
                ax.axis("off")
                ax.text(
                    0.5,
                    0.5,
                    f"{columnas - len(plan['rutas'])} camión\nse queda en el depósito",
                    ha="center",
                    va="center",
                    color=TINTA_2,
                    transform=ax.transAxes,
                )
                continue
            ruta = plan["rutas"][col]
            ax.add_collection(LineCollection(calles, colors=CALLES, linewidths=0.35, zorder=1))
            otras = [linea for camion, linea in lineas.items() if camion != ruta["camion"]]
            ax.add_collection(LineCollection(otras, colors=CONTEXTO, linewidths=0.8, zorder=2))
            xs, ys = zip(*lineas[ruta["camion"]], strict=True)
            ax.plot(
                xs, ys, color=AZUL, linewidth=1.8, solid_capstyle="round", solid_joinstyle="round", zorder=3
            )
            puntos = [clientes[p] for p in ruta["paradas"]]
            ax.scatter(
                [c["lon"] for c in puntos],
                [c["lat"] for c in puntos],
                s=[6 + 2.2 * c["cajas"] for c in puntos],
                color=AZUL,
                edgecolors=SUPERFICIE,
                linewidths=0.8,
                zorder=4,
            )
            ax.scatter(
                [lon_d],
                [lat_d],
                s=46,
                marker="s",
                color=TINTA,
                edgecolors=SUPERFICIE,
                linewidths=1.4,
                zorder=5,
            )
            pasada = ruta["carga"] > capacidad
            ax.set_title(f"Camión {ruta['camion']}", fontsize=9, loc="left", pad=24)
            ax.text(
                0,
                1.085,
                f"{len(ruta['paradas'])} paradas · {fmt(ruta['km'])} km",
                transform=ax.transAxes,
                fontsize=7,
                color=TINTA_2,
            )
            ax.text(
                0,
                1.02,
                f"{ruta['carga']}/{capacidad} cajas"
                + (f"  ▲ {ruta['carga'] - capacidad} de más" if pasada else ""),
                transform=ax.transAxes,
                fontsize=7,
                color=CRITICO if pasada else TINTA_2,
                fontweight="bold" if pasada else "normal",
            )
        ejes[fila][0].annotate(
            f"{titulo}   {fmt(plan['km'])} km · {fmt(plan['horas'])} h en ruta · {plan['camiones']} camiones",
            xy=(0, 1),
            xycoords="axes fraction",
            xytext=(0, 44),
            textcoords="offset points",
            fontsize=11,
            fontweight="bold",
            color=TINTA,
        )
    leyenda = [
        Line2D([], [], color=AZUL, linewidth=1.8, label="ruta del camión"),
        Line2D([], [], color=CONTEXTO, linewidth=1.2, label="rutas de los otros camiones"),
        Line2D(
            [],
            [],
            marker="o",
            color=AZUL,
            linestyle="",
            markersize=5,
            label="cliente (más grande, más cajas)",
        ),
        Line2D([], [], marker="s", color=TINTA, linestyle="", markersize=6, label="depósito"),
    ]
    fig.legend(handles=leyenda, loc="lower left", ncol=4, fontsize=8, bbox_to_anchor=(0.01, -0.02))
    fig.text(
        0.99,
        -0.005,
        "Calles: © colaboradores de OpenStreetMap (ODbL). Depósito, clientes y cajas: simulados.",
        ha="right",
        fontsize=7,
        color=TINTA_2,
    )
    fig.subplots_adjust(left=0.01, right=0.99, wspace=0.06, hspace=0.55)
    return _guardar(fig, destino / "mapa_rutas.png")


# --------------------------------------------------------------------------- #
# Barras antes y después
# --------------------------------------------------------------------------- #


def _barra(ax: Axes, x: float, alto: float, ancho: float, color: str, *, radio_px: float = 4.0) -> None:
    """Barra con el extremo de datos redondeado (4 px) y la base recta."""
    if alto <= 0:
        return
    origen = ax.transData.transform((0, 0))
    px_x = ax.transData.transform((1, 0))[0] - origen[0]
    px_y = ax.transData.transform((0, 1))[1] - origen[1]
    rx = min(radio_px / px_x, ancho / 2)
    ry = min(radio_px / px_y, alto)
    x0, x1 = x - ancho / 2, x + ancho / 2
    vertices = [
        (x0, 0),
        (x0, alto - ry),
        (x0, alto),
        (x0 + rx, alto),
        (x1 - rx, alto),
        (x1, alto),
        (x1, alto - ry),
        (x1, 0),
        (x0, 0),
    ]
    codigos = [
        MplPath.MOVETO,
        MplPath.LINETO,
        MplPath.CURVE3,
        MplPath.CURVE3,
        MplPath.LINETO,
        MplPath.CURVE3,
        MplPath.CURVE3,
        MplPath.LINETO,
        MplPath.CLOSEPOLY,
    ]
    ax.add_patch(PathPatch(MplPath(vertices, codigos), facecolor=color, edgecolor="none", zorder=3))


def figura_barras(salidas: Path, destino: Path) -> Path:
    """Kilómetros, horas en ruta y camiones: un panel por medida (escalas distintas, sin doble eje)."""
    comp = _leer(salidas / "comparacion.json")
    planes = [
        ("Hoy:\nzonas fijas", comp["sin_ventanas"]["antes"], GRIS_BASE),
        ("Optimizado", comp["sin_ventanas"]["despues"], AZUL),
    ]
    if "despues" in comp["con_ventanas"]:
        planes.append(("Optimizado\ncon ventanas", comp["con_ventanas"]["despues"], NARANJA))
    medidas = [
        ("Kilómetros por día", "km", 1),
        ("Horas en ruta por día", "horas", 1),
        ("Camiones que salen", "camiones", 0),
    ]
    fig, ejes = plt.subplots(1, len(medidas), figsize=(11, 3.8))
    for ax, (titulo, clave, decimales) in zip(ejes, medidas, strict=True):
        valores = [float(p[clave]) for _, p, _ in planes]
        tope = max(valores) * 1.22
        ax.set_xlim(-0.6, len(planes) - 0.4)
        ax.set_ylim(0, tope)
        ax.set_title(titulo)
        _limpiar(ax)
        ax.set_yticks([])
        ax.set_xticks(range(len(planes)), [n for n, _, _ in planes], fontsize=8)
        fig.canvas.draw()  # fija la escala antes de calcular el radio en píxeles
        for i, (valor, (_, plan, color)) in enumerate(zip(valores, planes, strict=True)):
            _barra(ax, i, valor, 0.42, color)
            etiqueta = fmt(valor, decimales)
            if clave == "camiones" and plan["sobrecargadas"]:
                etiqueta += f"\n{plan['sobrecargadas']} con sobrecarga ▲"
            ax.text(i, valor + tope * 0.025, etiqueta, ha="center", va="bottom", fontsize=9, color=TINTA)
        ax.axhline(0, color=EJE, linewidth=1, zorder=4)
    ah = comp["sin_ventanas"]["ahorro"]
    fig.suptitle(
        f"Mismas {comp['escenario']['clientes']} entregas: {fmt(ah['km'])} km menos por día "
        f"(−{fmt(ah['km_pct'])} %) y {fmt(ah['horas'])} h menos en ruta",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
        y=1.04,
    )
    fig.text(
        0.01,
        -0.06,
        "Las horas con ventanas incluyen las esperas hasta que abre cada cliente. "
        "Datos de operación simulados.",
        fontsize=7,
        color=TINTA_2,
    )
    fig.subplots_adjust(left=0.02, right=0.98, wspace=0.22)
    return _guardar(fig, destino / "comparacion_barras.png")


# --------------------------------------------------------------------------- #
# Combustible
# --------------------------------------------------------------------------- #


def _leer_diario(salidas: Path) -> dict[str, list[dict[str, str]]]:
    filas: dict[str, list[dict[str, str]]] = defaultdict(list)
    with (salidas / "combustible_diario.csv").open(encoding="utf-8", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            filas[fila["unidad"]].append(fila)
    return filas


def unidades_a_mostrar(diario: dict[str, list[dict[str, str]]]) -> list[str]:
    """La unidad con ralentí y la de faltantes donde el detector deja alguno sin marcar."""
    ralenti = [u for u, d in diario.items() if any(f["anomalia_simulada"] == "ralentí" for f in d)]
    faltantes = [u for u, d in diario.items() if any(f["anomalia_simulada"] == "faltante" for f in d)]
    con_fallo = [
        u
        for u in faltantes
        if any(f["anomalia_simulada"] == "faltante" and f["alerta"] == "0" for f in diario[u])
    ]
    elegidas = ralenti[:1] + (con_fallo[:1] or faltantes[:1])
    return elegidas or list(diario)[:1]


def figura_consumo(salidas: Path, destino: Path, unidad: str) -> Path:
    diario = _leer_diario(salidas)
    if unidad not in diario:
        raise ValueError(f"No hay una unidad {unidad!r}; hay {', '.join(diario)}.")
    filas = sorted(diario[unidad], key=lambda f: int(f["dia"]))
    dias = [int(f["dia"]) for f in filas]
    consumo = [float(f["l100"]) for f in filas]
    mediana = [float(f["mediana_l100"]) if f["mediana_l100"] else math.nan for f in filas]
    alerta = [f["alerta"] == "1" for f in filas]
    tipo = [f["anomalia_simulada"] for f in filas]

    fig, ax = plt.subplots(figsize=(10, 3.6))
    _limpiar(ax)
    ax.grid(axis="y", color=RETICULA, linewidth=1)
    ax.set_axisbelow(True)
    bajo, alto = min(consumo) - 2, max(consumo) + 3
    ax.set_ylim(bajo, alto)
    ax.set_xlim(0.5, len(dias) + 0.5)
    tramos_ralenti = [d for d, t in zip(dias, tipo, strict=True) if t == "ralentí"]
    if tramos_ralenti:
        ax.add_patch(
            Rectangle(
                (min(tramos_ralenti) - 0.5, bajo),
                len(tramos_ralenti),
                alto - bajo,
                facecolor="#f2f2f2",
                edgecolor="none",
                zorder=0,
            )
        )
        ax.text(
            min(tramos_ralenti),
            alto - 0.4,
            f"ralentí simulado (días {min(tramos_ralenti)}–{max(tramos_ralenti)})",
            fontsize=8,
            color=TINTA_2,
            va="top",
        )
    primer_revisado = next((d for d, m in zip(dias, mediana, strict=True) if not math.isnan(m)), 1)
    ax.axvline(primer_revisado - 0.5, color=EJE, linewidth=1, zorder=1)
    ax.text(primer_revisado, bajo + 0.3, "empieza la revisión", fontsize=7, color=TINTA_2)
    ax.plot(dias, mediana, color=TINTA_2, linewidth=1, zorder=2)
    ax.plot(dias, consumo, color=AZUL, linewidth=2, solid_joinstyle="round", zorder=3)
    faltantes = [(d, c) for d, c, t in zip(dias, consumo, tipo, strict=True) if t == "faltante"]
    if faltantes:
        fx, fy = zip(*faltantes, strict=True)
        ax.scatter(
            fx,
            fy,
            s=150,
            facecolors="none",
            edgecolors=TINTA,
            linewidths=1.2,
            zorder=4,
        )
    marcados = [(d, c) for d, c, a in zip(dias, consumo, alerta, strict=True) if a]
    if marcados:
        mx, my = zip(*marcados, strict=True)
        ax.scatter(mx, my, s=42, color=CRITICO, edgecolors=SUPERFICIE, linewidths=1.4, zorder=5)
    ax.set_ylabel("litros cada 100 km")
    ax.set_xlabel("día")
    ax.set_xticks([1, 15, 30, 45, 60, 75, 90])
    detectados = sum(1 for t, a in zip(tipo, alerta, strict=True) if t == "faltante" and a)
    total_f = len(faltantes)
    dias_r = sum(1 for t, a in zip(tipo, alerta, strict=True) if t == "ralentí" and a)
    falsas = sum(1 for t, a in zip(tipo, alerta, strict=True) if t == "ninguna" and a)
    partes = []
    if total_f:
        partes.append(f"{detectados} de {total_f} faltantes marcados")
    if tramos_ralenti:
        partes.append(f"{dias_r} de {len(tramos_ralenti)} días de ralentí marcados")
    partes.append(f"{falsas} falsas alarmas")
    ax.set_title(f"{unidad}: consumo diario y alertas  ·  " + ", ".join(partes), pad=24)
    leyenda = [
        Line2D([], [], color=AZUL, linewidth=2, label="consumo del día"),
        Line2D([], [], color=TINTA_2, linewidth=1, label="mediana de su historia sin alertas"),
        Line2D([], [], marker="o", color=CRITICO, linestyle="", markersize=6, label="alerta del detector"),
    ]
    if faltantes:
        leyenda.append(
            Line2D(
                [],
                [],
                marker="o",
                markerfacecolor="none",
                markeredgecolor=TINTA,
                linestyle="",
                markersize=9,
                label="faltante simulado",
            )
        )
    ax.legend(handles=leyenda, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=len(leyenda), fontsize=8)
    return _guardar(fig, destino / f"consumo_{unidad}.png")


def figura_sensibilidad(salidas: Path, destino: Path) -> Path:
    """Aciertos contra falsas alarmas para cada umbral del z robusto."""
    with (salidas / "combustible_sensibilidad.csv").open(encoding="utf-8", newline="") as archivo:
        filas = list(csv.DictReader(archivo))
    umbral = float(_leer(salidas / "resumen.json")["combustible"]["umbral"])
    x = [float(f["falsas_por_mil_dias"]) for f in filas]
    series = [
        (
            "faltantes detectados",
            [100 * int(f["faltantes_detectados"]) / int(f["faltantes"]) for f in filas],
            AZUL,
        ),
        (
            "días de ralentí marcados",
            [100 * int(f["ralenti_dias_marcados"]) / int(f["ralenti_dias"]) for f in filas],
            NARANJA,
        ),
    ]
    umbrales = [float(f["umbral"]) for f in filas]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    _limpiar(ax, ("bottom", "left"))
    ax.grid(color=RETICULA, linewidth=1)
    ax.set_axisbelow(True)
    ax.set_xlim(-2, max(x) * 1.08 + 2)
    ax.set_ylim(0, 112)
    elegido = umbrales.index(umbral) if umbral in umbrales else None
    if elegido is not None:
        ax.axvline(x[elegido], color=EJE, linewidth=1, zorder=1)
        ax.text(
            x[elegido] + 0.8,
            4,
            f"umbral elegido: {fmt(umbral, 1)}\n{fmt(x[elegido], 1)} falsas cada 1.000 días",
            fontsize=8,
            color=TINTA_2,
        )
    for nombre, y, color in series:
        ax.plot(x, y, color=color, linewidth=2, zorder=2, solid_joinstyle="round")
        ax.scatter(x, y, s=36, color=color, edgecolors=SUPERFICIE, linewidths=1.4, zorder=3)
        # Etiqueta directa en el extremo derecho: una arriba y otra abajo de la línea.
        ax.annotate(
            nombre,
            xy=(x[0], y[0]),
            xytext=(-4, 9 if color == AZUL else -16),
            textcoords="offset points",
            ha="right",
            fontsize=8,
            color=TINTA,
        )
    for i, u in enumerate(umbrales):
        if u in (2.5, 3.0, 3.5, 4.5) and (i == 0 or x[i] != x[i - 1]):
            ax.annotate(
                f"z>{fmt(u, 1)}",
                xy=(x[i], max(s[1][i] for s in series)),
                xytext=(0, 8),
                textcoords="offset points",
                ha="center",
                fontsize=7,
                color=TINTA_2,
            )
    ax.set_xlabel("falsas alarmas cada 1.000 días-camión revisados")
    ax.set_ylabel("% detectado")
    ax.set_title("Sensibilidad del umbral: cuánto se detecta y cuántas falsas alarmas cuesta", pad=10)
    ax.legend(
        handles=[
            Line2D([], [], color=c, linewidth=2, marker="o", markersize=5, label=n) for n, _, c in series
        ],
        loc="lower right",
        fontsize=8,
    )
    return _guardar(fig, destino / "sensibilidad_umbral.png")


# --------------------------------------------------------------------------- #
# Días que no entran: escenarios y salidas
# --------------------------------------------------------------------------- #

#: Nombre corto de cada día en figuras y tablas.
NOMBRE_DIA = {"normal": "Día normal", "demanda_alta": "Demanda alta", "sin_solucion": "Sin solución"}
NOMBRE_PLAN = {"manual": "Plan manual (zonas fijas)", "optimizado": "Optimizado (OR-Tools)"}


def _que_falla(plan: dict[str, Any]) -> str:
    """Lo que le pasa a los pedidos que no llegan a tiempo, en pocas palabras."""
    partes = []
    if plan["sin_lugar"]:
        partes.append(f"{plan['sin_lugar']} no entran")
    if plan["fuera"]:
        partes.append(f"{plan['fuera']} fuera")
    if plan["tarde"]:
        partes.append(f"{plan['tarde']} tarde")
    return "\n".join(partes)


def figura_escenarios(salidas: Path, destino: Path) -> Path:
    """Costo del día y entregas a tiempo de los tres días: dos paneles (escalas distintas, sin
    doble eje); el plan manual en gris y el optimizado en azul, con etiqueta directa en cada barra."""
    datos = _leer(salidas / "escenarios.json")
    dias = list(datos["dias"].items())
    medidas = [
        ("Costo del día (Bs)", "costo_bs"),
        ("Entregas a tiempo (% de los pedidos del día)", "a_tiempo_pct"),
    ]
    colores = {"manual": GRIS_BASE, "optimizado": AZUL}
    fig, ejes = plt.subplots(1, 2, figsize=(11.5, 4.6))
    ancho, separacion = 0.36, 0.2
    for ax, (titulo, clave) in zip(ejes, medidas, strict=True):
        valores = [dia[plan][clave] for _, dia in dias for plan in ("manual", "optimizado")]
        tope = 100 * 1.45 if clave == "a_tiempo_pct" else max(valores) * 1.3
        ax.set_xlim(-0.6, len(dias) - 0.4)
        ax.set_ylim(0, tope)
        ax.set_title(titulo)
        _limpiar(ax)
        ax.set_yticks([])
        ax.set_xticks(
            range(len(dias)),
            [f"{NOMBRE_DIA[c]}\n{d['pedidos']} pedidos\n{d['regla']}" for c, d in dias],
            fontsize=8,
        )
        fig.canvas.draw()  # fija la escala antes de calcular el radio en píxeles
        for i, (_, dia) in enumerate(dias):
            for j, plan in enumerate(("manual", "optimizado")):
                x = i + (j - 0.5) * (ancho + separacion / 2)
                valor = float(dia[plan][clave])
                _barra(ax, x, valor, ancho, colores[plan])
                if clave == "costo_bs":
                    etiqueta = f"Bs {fmt(valor, 0)}"
                    nota = f"{fmt(dia[plan]['km'])} km"
                else:
                    etiqueta = f"{fmt(valor, 0)} %"
                    nota = _que_falla(dia[plan])
                ax.text(x, valor + tope * 0.02, etiqueta, ha="center", va="bottom", fontsize=8.5, color=TINTA)
                if nota:
                    ax.text(
                        x, valor + tope * 0.085, nota, ha="center", va="bottom", fontsize=7, color=TINTA_2
                    )
        ax.axhline(0, color=EJE, linewidth=1, zorder=4)
    leyenda = [
        Rectangle((0, 0), 1, 1, color=colores[p], label=NOMBRE_PLAN[p]) for p in ("manual", "optimizado")
    ]
    fig.legend(handles=leyenda, loc="upper right", ncol=2, fontsize=8, bbox_to_anchor=(0.99, 1.06))
    sup = datos["supuestos"]
    camiones = dias[0][1]["camiones"]
    fig.suptitle(
        f"Un día de reparto con la misma flota de {camiones} camiones: costo y entregas a tiempo",
        x=0.01,
        ha="left",
        fontsize=11,
        fontweight="bold",
        y=1.06,
    )
    fig.text(
        0.01,
        -0.14,
        f"Costo = diésel ({fmt(sup['consumo_reparto_l100'], 0)} l/100 km a"
        f" Bs {fmt(sup['precio_diesel_bs_litro'], 2)}/l)"
        f" + chofer y ayudante (Bs {fmt(sup['hora_chofer_bs'] + sup['hora_ayudante_bs'], 0)}/h, supuesto),"
        " por el tiempo de reparto. «No entran»: no caben en un camión sobrecargado; «fuera»: el plan no los"
        " incluye.\nSin solución = el día de demanda alta con una vuelta por camión. Datos de operación"
        " simulados; calles de OpenStreetMap.",
        fontsize=7,
        color=TINTA_2,
    )
    fig.subplots_adjust(left=0.02, right=0.98, wspace=0.12)
    return _guardar(fig, destino / "escenarios.png")


def _barra_h(ax: Axes, y: float, largo: float, alto: float, color: str, *, radio_px: float = 4.0) -> None:
    """Barra horizontal con el extremo de datos redondeado (4 px) y la base recta."""
    if largo <= 0:
        return
    origen = ax.transData.transform((0, 0))
    px_x = ax.transData.transform((1, 0))[0] - origen[0]
    px_y = abs(ax.transData.transform((0, 1))[1] - origen[1])
    rx = min(radio_px / px_x, largo)
    ry = min(radio_px / px_y, alto / 2)
    y0, y1 = y - alto / 2, y + alto / 2
    vertices = [
        (0, y0),
        (largo - rx, y0),
        (largo, y0),
        (largo, y0 + ry),
        (largo, y1 - ry),
        (largo, y1),
        (largo - rx, y1),
        (0, y1),
        (0, y0),
    ]
    codigos = [
        MplPath.MOVETO,
        MplPath.LINETO,
        MplPath.CURVE3,
        MplPath.CURVE3,
        MplPath.LINETO,
        MplPath.CURVE3,
        MplPath.CURVE3,
        MplPath.LINETO,
        MplPath.CLOSEPOLY,
    ]
    ax.add_patch(PathPatch(MplPath(vertices, codigos), facecolor=color, edgecolor="none", zorder=3))


def _orden_salidas(opciones: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Primero las que cumplen, después las factibles y al final las que no recuperan; por costo."""
    return sorted(opciones, key=lambda o: (not o["cumple"], not o["factible"], o["costo_bs"]))


def figura_recuperacion(salidas: Path, destino: Path) -> Path:
    """Costo de cada salida del día sin solución, de la más barata que cumple a la que no recupera.
    La recomendada en azul y el resto en gris (énfasis, no categorías)."""
    rec = _leer(salidas / "escenarios.json")["recuperacion"]
    sin = _leer(salidas / "escenarios.json")["dias"][rec["escenario"]]
    opciones = _orden_salidas(rec["opciones"])
    tope = max(o["costo_bs"] for o in opciones) * 1.75
    fig, ax = plt.subplots(figsize=(10, 0.95 * len(opciones) + 1.4))
    _limpiar(ax, ())
    ax.set_xlim(0, tope)
    ax.set_ylim(len(opciones) - 0.4, -0.7)
    ax.set_xticks([])
    ax.set_yticks(range(len(opciones)), [o["nombre"] for o in opciones], fontsize=9, color=TINTA)
    fig.canvas.draw()
    for i, o in enumerate(opciones):
        detalle = f"{fmt(o['a_tiempo_pct'], 0)} % a tiempo · {fmt(o['km'])} km · {o['camiones']} camiones"
        if o["vueltas"] > o["camiones"]:
            detalle += f", {o['vueltas']} vueltas"
        if o["factible"]:
            color = AZUL if o["recomendada"] else GRIS_BASE
            _barra_h(ax, i, o["costo_bs"], 0.5, color)
            marca = (
                "  ← recomendada" if o["recomendada"] else ("" if o["cumple"] else "  (no entrega todo hoy)")
            )
            ax.text(
                o["costo_bs"] + tope * 0.012,
                i - 0.06,
                f"Bs {fmt(o['costo_bs'], 0)}{marca}",
                va="bottom",
                fontsize=9,
                color=TINTA,
                fontweight="bold" if o["recomendada"] else "normal",
            )
            ax.text(o["costo_bs"] + tope * 0.012, i + 0.02, detalle, va="top", fontsize=7.5, color=TINTA_2)
        else:
            fuera = o["detalle"].get("fuera", 0)
            causas = set(o["detalle"].get("causas", {}).values())
            ax.text(
                tope * 0.005,
                i - 0.06,
                f"No recupera: aun así quedan {_plural(fuera, 'pedido', 'pedidos')} fuera",
                va="bottom",
                fontsize=9,
                color=TINTA,
            )
            if causas == {"capacidad"}:
                ax.text(
                    tope * 0.005,
                    i + 0.02,
                    "abrir ventanas no agrega lugar en los camiones: faltan cajas",
                    va="top",
                    fontsize=7.5,
                    color=TINTA_2,
                )
    fig.suptitle(
        f"{NOMBRE_DIA[rec['escenario']]}: {sin['pedidos']} pedidos, {fmt(sin['cajas'], 0)} cajas y"
        f" {fmt(sin['cuenta_capacidad']['capacidad_flota'], 0)} de capacidad en una vuelta."
        " Costo de cada salida, en Bs por día",
        x=0.01,
        ha="left",
        fontsize=10,
        fontweight="bold",
    )
    fig.text(
        0.01,
        0.01,
        "Cumple = entrega hoy todos los pedidos, dentro de la ventana de cada cliente y sin horas extra."
        f" Alquiler: Bs {fmt(ALQUILER_CAMION_DIA_BS, 0)} por camión y día (supuesto). Postergar incluye"
        " las rutas del día siguiente. Datos simulados.",
        fontsize=7,
        color=TINTA_2,
    )
    fig.subplots_adjust(left=0.27, right=0.99, top=0.86, bottom=0.12)
    return _guardar(fig, destino / "recuperacion.png")


def _si_no(valor: bool) -> str:
    return "sí" if valor else "no"


def _pasan_la_regla(dia: dict[str, Any], plan: str) -> tuple[int, int]:
    """Camiones del plan que hacen más vueltas que la regla del día, y la mayor cantidad de vueltas.
    El plan manual vuelve a cargar cada vez que se le acaba la carga, sin tope: si su zona no entra
    en las vueltas de la regla, hace una más."""
    rutas = dia[plan].get("rutas", [])
    pasados = {r["camion"] for r in rutas if r["vuelta"] > dia["vueltas_max"]}
    return len(pasados), max((r["vuelta"] for r in rutas), default=0)


def _tarde_simulado(sim: dict[str, Any]) -> str:
    return f"simulado, {fmt(sim['tardias_media'], 2)} entregas tarde por día"


def tabla_escenarios(datos: dict[str, Any], calidad: dict[str, Any] | None = None) -> list[str]:
    """Tabla en Markdown de los tres días: costo, entregas a tiempo, km, horas y camiones.

    Con ``calidad`` (:func:`leer_calidad`), el día normal lleva una fila más: el plan recomendado,
    que es el optimizado resuelto con holgura. El optimizado sin holgura queda como el paso
    anterior, y los dos dicen cuánto llegan tarde en la simulación con tiempos variables.
    """
    lineas = [
        "| Día | Plan | Costo (Bs/día) | A tiempo en el plan | km | Horas en ruta | Camiones (vueltas)"
        " | Qué se rompe |",
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    rec = None if calidad is None else calidad["recomendado"]
    sin_holgura = (
        None if calidad is None else next(p for p in calidad["robustez"]["planes"] if p["holgura_min"] == 0)
    )
    for clave, dia in datos["dias"].items():
        for plan in ("manual", "optimizado"):
            m = dia[plan]
            rompe = []
            if m["cajas_de_mas"]:
                rompe.append(f"{m['cajas_de_mas']} cajas de más")
            if m["sin_lugar"]:
                rompe.append(f"{_plural(m['sin_lugar'], 'pedido', 'pedidos')} no entran en el camión")
            if m["fuera"]:
                rompe.append(f"{_plural(m['fuera'], 'pedido', 'pedidos')} fuera del plan")
            if m["tarde"]:
                rompe.append(f"{m['tarde']} fuera de su ventana")
            if m["horas_extra"]:
                rompe.append(f"{fmt(m['horas_extra'])} h extra")
            if plan == "manual" and m["vueltas"] > m["camiones"]:
                rompe.append(f"{m['vueltas'] - m['camiones']} vueltas de recarga")
                pasados, vueltas = _pasan_la_regla(dia, plan)
                if pasados:
                    rompe.append(
                        f"{_plural(pasados, 'camión necesita', 'camiones necesitan')} {vueltas} vueltas"
                    )
            nombre, que = "Manual" if plan == "manual" else "Optimizado", "; ".join(rompe) or "nada"
            con_simulacion = clave == "normal" and plan == "optimizado" and sin_holgura is not None
            if con_simulacion and sin_holgura is not None:
                nombre = "Optimizado sin holgura (el paso anterior)"
                que = f"{'; '.join(rompe) or 'nada en el plan'}; {_tarde_simulado(sin_holgura)}"
            celdas = [
                f"{NOMBRE_DIA[clave]} ({dia['pedidos']} pedidos, {dia['regla']})" if plan == "manual" else "",
                nombre,
                fmt(m["costo_bs"], 0),
                f"{m['a_tiempo']} de {m['pedidos']} ({fmt(m['a_tiempo_pct'], 0)} %)",
                fmt(m["km"]),
                fmt(m["horas"]),
                f"{m['camiones']} ({m['vueltas']})",
                que,
            ]
            lineas.append("| " + " | ".join(celdas) + " |")
            if con_simulacion and rec is not None:
                p = rec["plan"]
                celdas = [
                    "",
                    f"**Optimizado con {rec['holgura_min']} min de holgura (el recomendado)**",
                    f"**{fmt(rec['costo_bs'], 0)}**",
                    f"{rec['a_tiempo']} de {rec['pedidos']}"
                    f" ({fmt(100 * rec['a_tiempo'] / rec['pedidos'], 0)} %)",
                    fmt(p["km"]),
                    fmt(p["horas"]),
                    f"{p['camiones']} ({len(p['rutas'])})",
                    (
                        "nada en el plan"
                        if rec["a_tiempo"] == rec["pedidos"]
                        else "entregas fuera de su ventana"
                    )
                    + f"; {_tarde_simulado(rec['simulacion'])}",
                ]
                lineas.append("| " + " | ".join(celdas) + " |")
    return lineas


def tabla_salidas(datos: dict[str, Any]) -> list[str]:
    """Tabla en Markdown de las salidas del día sin solución."""
    rec = datos["recuperacion"]
    lineas = [
        "| Salida | Costo (Bs/día) | A tiempo | km | Camiones | ¿Cumple? |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for o in _orden_salidas(rec["opciones"]):
        nombre = f"**{o['nombre']}** (recomendada)" if o["recomendada"] else o["nombre"]
        costo = fmt(o["costo_bs"], 0) if o["factible"] else f"({fmt(o['costo_bs'], 0)})"
        if not o["factible"]:
            cumple = "no recupera"
        elif o["cumple"]:
            cumple = "sí"
        else:
            cumple = "no: deja pedidos para mañana"
        celdas = [
            nombre,
            f"**{costo}**" if o["recomendada"] else costo,
            f"{fmt(o['a_tiempo_pct'], 0)} %",
            fmt(o["km"]),
            str(o["camiones"]),
            cumple,
        ]
        lineas.append("| " + " | ".join(celdas) + " |")
    return lineas


def _causas_texto(dia: dict[str, Any]) -> str:
    """«todos por capacidad», o el conteo por causa."""
    conteo: dict[str, int] = {}
    for f in dia["causas_fuera"]:
        conteo[f["causa"]] = conteo.get(f["causa"], 0) + 1
    if len(conteo) == 1:
        return f"{'' if sum(conteo.values()) == 1 else 'todos '}por {next(iter(conteo))}"
    return ", ".join(f"{n} por {causa}" for causa, n in sorted(conteo.items()))


def _recomendada(datos: dict[str, Any]) -> dict[str, Any] | None:
    rec = datos["recuperacion"]
    return next((o for o in rec["opciones"] if o["clave"] == rec["recomendada"]), None)


#: Marcas del bloque del README que regenera ``report``. Lo que está entre ellas se reemplaza.
MARCA_INICIO = "<!-- cifras:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->"
MARCA_FIN = "<!-- cifras:fin -->"


def bloque_readme(salidas: Path) -> str:
    """Las cifras del README: los tres días, las salidas y la recomendada."""
    comp = _leer(salidas / "comparacion.json")
    datos = _leer(salidas / "escenarios.json")
    rec = datos["recuperacion"]
    normal = datos["dias"]["normal"]
    sin = datos["dias"][rec["escenario"]]
    elegida = _recomendada(datos)
    ah = comp["sin_ventanas"]["ahorro"]
    ahv = comp["con_ventanas"].get("ahorro")
    ahorro_bs = normal["manual"]["costo_bs"] - normal["optimizado"]["costo_bs"]
    anual = int(round(ahorro_bs * DIAS_REPARTO_ANIO, -2))
    distancia = (
        f" Recorre {fmt(ahv['km'])} km menos (−{fmt(ahv['km_pct'])} %); sin ventanas, el ahorro en"
        f" distancia sería de {fmt(ah['km'])} km (−{fmt(ah['km_pct'])} %)."
        if ahv is not None
        else f" Sin ventanas, el ahorro en distancia es de {fmt(ah['km'])} km (−{fmt(ah['km_pct'])} %)."
    )
    libres = normal["manual"]["camiones"] - normal["optimizado"]["camiones"]
    camiones = (
        f" y deja {_plural(libres, 'camión', 'camiones')} en el depósito"
        if libres > 0
        else f" con {_plural(normal['optimizado']['camiones'], 'camión', 'camiones')}"
    )
    dia_normal = (
        f"- **Día normal:** el optimizado cuesta Bs {fmt(ahorro_bs, 0)} menos por día"
        f" ({fmt(100 * ahorro_bs / normal['manual']['costo_bs'], 0)} %), entrega los"
        f" {normal['pedidos']} pedidos a tiempo{camiones}: unos Bs {fmt(anual, 0)} al año en"
        f" {DIAS_REPARTO_ANIO} días de reparto.{distancia}"
    )
    calidad = leer_calidad(salidas)
    if calidad is not None and ahv is not None:
        dia_normal = _dia_normal_recomendado(calidad, normal, ah, ahv)
    lineas = [
        f"Un día de reparto, en bolivianos por día. Flota: {normal['camiones']} camiones de"
        f" {normal['capacidad']} cajas.",
        "",
        *tabla_escenarios(datos, calidad),
        "",
        dia_normal,
        f"- **Sin solución:** {fmt(sin['cajas'], 0)} cajas y"
        f" {fmt(sin['cuenta_capacidad']['capacidad_flota'], 0)} de capacidad en una vuelta. Faltan"
        f" {sin['cuenta_capacidad']['faltan_cajas']} cajas: el optimizado deja fuera"
        f" {_plural(sin['optimizado']['fuera'], 'pedido', 'pedidos')}, {_causas_texto(sin)}.",
        "",
        *tabla_salidas(datos),
    ]
    if elegida is not None:
        lineas += [
            "",
            f"**Recomendada: {elegida['nombre'].lower()}**, Bs {fmt(elegida['costo_bs'], 0)} por día,"
            f" {fmt(elegida['a_tiempo_pct'], 0)} % a tiempo. {elegida['nota']}",
        ]
        empate = rec.get("alquiler_de_empate_bs")
        if empate is not None:
            lineas[-1] += (
                f" Alquilar convendría solo si cada camión costara menos de Bs {fmt(empate, 0)} por día"
                f" (el supuesto es Bs {fmt(datos['supuestos']['alquiler_camion_dia_bs'], 0)})."
                if empate > 0
                else " Alquilar no convendría ni con los camiones gratis."
            )
    return "\n".join(lineas)


def _dia_normal_recomendado(
    calidad: dict[str, Any], normal: dict[str, Any], ah: dict[str, Any], ahv: dict[str, Any]
) -> str:
    """El día normal contado desde el plan recomendado (con holgura): su ahorro frente a las zonas
    fijas, y al lado el del optimizado sin holgura y el del CVRP sin ventanas."""
    rec = calidad["recomendado"]
    ar, plan = rec["ahorro"], rec["plan"]
    sin_holgura = next(p for p in calidad["robustez"]["planes"] if p["holgura_min"] == 0)
    libres = normal["manual"]["camiones"] - plan["camiones"]
    camiones = (
        f" y deja {_plural(libres, 'camión', 'camiones')} en el depósito"
        if libres > 0
        else f" con {_plural(plan['camiones'], 'camión', 'camiones')}"
    )
    return (
        f"- **Día normal:** el plan recomendado (el optimizado con {rec['holgura_min']} min de holgura)"
        f" cuesta Bs {fmt(ar['costo_bs'], 0)} menos por día que el manual"
        f" ({fmt(100 * ar['costo_bs'] / normal['manual']['costo_bs'], 0)} %), entrega"
        f" {rec['a_tiempo']} de {rec['pedidos']} pedidos a tiempo en el plan{camiones}: unos"
        f" Bs {fmt(ar['costo_bs_anio'], 0)} al año en {DIAS_REPARTO_ANIO} días de reparto. Recorre"
        f" {fmt(ar['km'])} km menos (−{fmt(ar['km_pct'])} %); el optimizado sin holgura,"
        f" {fmt(ahv['km'])} km menos (−{fmt(ahv['km_pct'])} %), y un CVRP que ignora los horarios,"
        f" {fmt(ah['km'])} km menos (−{fmt(ah['km_pct'])} %). En"
        f" {fmt(rec['simulacion']['dias_simulados'], 0)} días simulados con tráfico y atención"
        f" variables (supuestos), el recomendado llega tarde"
        f" {fmt(rec['simulacion']['tardias_media'], 2)} veces por día y el optimizado sin holgura,"
        f" {fmt(sin_holgura['tardias_media'], 2)}."
    )


def actualizar_readme(readme: Path, bloque: str) -> bool:
    """Reemplaza lo que hay entre las marcas del README por ``bloque``. Si no están, no toca nada."""
    texto = readme.read_text(encoding="utf-8")
    if MARCA_INICIO not in texto or MARCA_FIN not in texto:
        return False
    antes, resto = texto.split(MARCA_INICIO, 1)
    _, despues = resto.split(MARCA_FIN, 1)
    readme.write_text(
        f"{antes}{MARCA_INICIO}\n{bloque}\n{MARCA_FIN}{despues}", encoding="utf-8", newline="\n"
    )
    return True


def seccion_demanda(salidas: Path, rel: PurePosixPath) -> list[str]:
    """La sección del reporte sobre los días que no entran."""
    datos = _leer(salidas / "escenarios.json")
    rec = datos["recuperacion"]
    sin = datos["dias"][rec["escenario"]]
    alta = datos["dias"]["demanda_alta"]
    cuenta = sin["cuenta_capacidad"]
    sup = datos["supuestos"]
    nombres = {o["clave"]: o["nombre"] for o in rec["opciones"]}
    pasados, vueltas = _pasan_la_regla(alta, "manual")
    tercera = (
        f" ({_plural(pasados, 'camión hace', 'camiones hacen')} {vueltas} vueltas, porque su zona no"
        f" entra en {alta['vueltas_max']}),"
        if pasados
        else ","
    )
    lineas = [
        "## Cuando la flota no alcanza",
        "",
        "Tres días con la misma flota. Costo = diésel + chofer y ayudante"
        f" (Bs {fmt(sup['hora_chofer_bs'], 0)} y Bs {fmt(sup['hora_ayudante_bs'], 0)} la hora, supuesto)"
        " + alquiler; horizonte: un día. «A tiempo» es atendido hoy dentro de la ventana que pidió el"
        " cliente.",
        "",
        *tabla_escenarios(datos, leer_calidad(salidas)),
        "",
        f"El plan manual de demanda alta reparte {fmt(alta['cajas'], 0)} cajas en zonas que suman"
        f" {alta['cajas_de_mas_zonas']} cajas más de las que entran en una vuelta: vuelve a cargar"
        f" {_plural(alta['manual']['vueltas'] - alta['manual']['camiones'], 'vez', 'veces')}{tercera}"
        f" entrega {_plural(alta['manual']['tarde'], 'pedido', 'pedidos')} fuera de su ventana y"
        + (
            f" hace {fmt(alta['manual']['horas_extra'])} h extra."
            if alta["manual"]["horas_extra"]
            else " no pasa de las 16:00: se rompe por los horarios, no por las horas."
        )
        + f" El optimizado entrega {alta['optimizado']['a_tiempo']} de {alta['pedidos']} a tiempo"
        f" con {alta['optimizado']['vueltas']} vueltas.",
        "",
        f"![Costo y entregas a tiempo por día]({rel / 'escenarios.png'})",
        "",
        "### Sin solución factible con la flota de hoy",
        "",
        f"Con una vuelta por camión, la flota lleva {fmt(cuenta['capacidad_flota'], 0)} cajas y el día"
        f" trae {fmt(cuenta['cajas'], 0)}: faltan {cuenta['faltan_cajas']} cajas, que son al menos"
        f" {_plural(cuenta['pedidos_minimos_fuera'], 'pedido', 'pedidos')} (sacando primero los más"
        f" grandes). El optimizado con disyunciones deja fuera"
        f" {_plural(sin['optimizado']['fuera'], 'pedido', 'pedidos')}, {_causas_texto(sin)}:",
        "",
        "| Cliente | Cajas | Ventana | Por qué |",
        "|---:|---:|---|---|",
        *[
            f"| {f['cliente']} | {f['cajas']} | {f['ventana']} | {f['causa']}: {f['explicacion']} |"
            for f in sin["causas_fuera"]
        ],
        "",
        "Salidas:",
        "",
        *tabla_salidas(datos),
        "",
        *[f"- **{o['nombre']}.** {o['nota']}" for o in rec["opciones"]],
        "",
        "Con otros precios (los planes no cambian; solo se valorizan de nuevo; entre paréntesis, la"
        " salida que no recupera):",
        "",
        "| Precios | " + " | ".join(o["nombre"] for o in rec["opciones"]) + " | Recomendada |",
        "|---|" + "---:|" * len(rec["opciones"]) + "---|",
        *[
            f"| {f['variante']} | "
            + " | ".join(
                fmt(f["costo_bs"][o["clave"]], 0)
                if o["factible"]
                else f"({fmt(f['costo_bs'][o['clave']], 0)})"
                for o in rec["opciones"]
            )
            + f" | {nombres.get(f['recomendada'], 'ninguna')} |"
            for f in rec["sensibilidad"]
        ],
        "",
        f"![Costo de cada salida]({rel / 'recuperacion.png'})",
        "",
    ]
    return lineas


# --------------------------------------------------------------------------- #
# Reporte
# --------------------------------------------------------------------------- #


def _fila_plan(nombre: str, p: dict[str, Any], *, ventanas: bool = False) -> str:
    celdas = [
        nombre,
        fmt(p["km"]),
        fmt(p["horas"]),
        str(p["camiones"]),
        horas_min(p["ruta_mas_larga_min"]),
        f"{p['sobrecargadas']} ({p['cajas_de_mas']} cajas de más)" if p["sobrecargadas"] else "0",
    ]
    if ventanas:
        celdas += [fmt(p["espera_horas"], 1), str(p["ventanas_incumplidas"])]
    return "| " + " | ".join(celdas) + " |"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def escribir_reporte(salidas: Path, imagenes: Path, figuras: Sequence[Path]) -> Path:
    comp = _leer(salidas / "comparacion.json")
    res = _leer(salidas / "resumen.json")
    e, r, c = comp["escenario"], res["ruteo"], res["combustible"]
    ah = r["ahorro"]
    # El ahorro en diésel se cuenta sobre el plan recomendado: el optimizado con ventanas y holgura
    # si ``build`` lo calculó; si no, el optimizado con ventanas, y si tampoco, el CVRP.
    calidad = leer_calidad(salidas)
    rec = None if calidad is None else calidad["recomendado"]
    if "recomendado" in r:
        recomendado, cual = (
            r["recomendado"],
            f" (con ventanas y {r['recomendado']['holgura_min']} min de holgura)",
        )
    else:
        recomendado, cual = r.get("con_ventanas", r), " (con ventanas)" if "con_ventanas" in r else ""
    diesel, km_rec = recomendado["diesel_ahorrado"], recomendado["ahorro"]["km"]
    # Enlaces de Markdown: siempre con «/», también en Windows.
    if imagenes.is_relative_to(salidas.parent):
        rel = PurePosixPath("..", *imagenes.relative_to(salidas.parent).parts)
    else:
        rel = PurePosixPath(imagenes.as_posix())
    cabecera = "| Plan | km | Horas en ruta | Camiones | Ruta más larga | Sobrecargados |"
    tramos = fmt(e["red"]["tramos"], 0)
    lineas = [
        "# Reporte: ruteo de reparto y control de combustible",
        "",
        "Generado por `python -m ruteo report` a partir de `outputs/`. Calles reales (OpenStreetMap,",
        f"ODbL, {tramos} tramos); depósito, clientes, cargas, flota y consumos simulados",
        f"(semillas {res['semillas']['ruteo']} y {res['semillas']['combustible']}). Demo: {DEMO_URL}",
        "",
        "## Ruteo de un día",
        "",
        f"{e['clientes']} entregas ({fmt(e['cajas_totales'], 0)} cajas) desde un depósito en el",
        f"Parque Industrial, {e['camiones']} camiones de {e['capacidad']} cajas y",
        f"{fmt(e['servicio_min'], 0)} minutos de atención por cliente.",
        "",
        cabecera,
        "|---|---:|---:|---:|---:|---:|",
        _fila_plan("Antes: zonas fijas", comp["sin_ventanas"]["antes"]),
        _fila_plan("Después: CVRP", comp["sin_ventanas"]["despues"]),
        "",
        f"Ahorro: **{fmt(ah['km'])} km por día (−{fmt(ah['km_pct'])} %)**, {fmt(ah['horas'])} h en ruta",
        f"(−{fmt(ah['horas_pct'])} %) y {_plural(ah['camiones'], 'camión', 'camiones')} menos.",
        "",
    ]
    diesel_texto = [
        f"En diésel, el plan recomendado{cual} recorre"
        f" {fmt(km_rec)} km menos por día. Con {fmt(CONSUMO_REPARTO_L100, 0)} l/100 km (supuesto) y el",
        f"diésel a Bs {fmt(PRECIO_DIESEL_BS, 2)} por litro, son {fmt(diesel['litros_dia'])} litros y"
        f" Bs {fmt(diesel['bs_dia'], 0)} por día:",
        f"unos Bs {fmt(diesel['bs_anio'], 0)} al año en {DIAS_REPARTO_ANIO} días de reparto.",
        "",
    ]
    if "con_ventanas" in r:
        cv = comp["con_ventanas"]
        ahv = r["con_ventanas"]["ahorro"]
        lineas += [
            "### Con ventanas horarias",
            "",
            "Los mismos clientes, ahora con horario de recepción (de 08:00 a 11:00, de 10:00 a 13:00",
            "o libre). Cada camión sale lo más tarde posible sin atrasar a nadie; si igual llega antes,",
            "espera, y si llega después del cierre, incumple.",
            "",
            cabecera + " Espera (h) | Ventanas incumplidas |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
            _fila_plan("Antes: zonas fijas", cv["antes"], ventanas=True),
            _fila_plan("CVRP sin ventanas", cv["despues_sin_ventanas"], ventanas=True),
            _fila_plan("CVRP con ventanas", cv["despues"], ventanas=True),
        ]
        if rec is not None:
            lineas.append(
                _fila_plan(
                    f"**CVRP con ventanas y {rec['holgura_min']} min de holgura (el recomendado)**",
                    rec["plan"],
                    ventanas=True,
                )
            )
        lineas += [
            "",
            f"Frente al plan de hoy, el optimizado con ventanas recorre {fmt(ahv['km'])} km menos",
            f"(−{fmt(ahv['km_pct'])} %) e incumple {cv['despues']['ventanas_incumplidas']} ventanas.",
        ]
        if rec is not None:
            lineas += [
                f"El recomendado, resuelto con las ventanas cerradas {rec['holgura_min']} minutos antes,"
                f" recorre {fmt(rec['ahorro']['km'])} km menos",
                f"(−{fmt(rec['ahorro']['km_pct'])} %) e incumple {rec['plan']['ventanas_incumplidas']}"
                " ventanas; por qué se recomienda está en la sección de robustez.",
            ]
        lineas.append("")
    lineas += diesel_texto
    calentamiento = c["calentamiento_dias"]
    demora = c["ralenti_dias_hasta_alerta"]
    lineas += [
        f"![Rutas antes y después]({rel / 'mapa_rutas.png'})",
        "",
        f"![Kilómetros, horas y camiones]({rel / 'comparacion_barras.png'})",
        "",
        "## Control de combustible",
        "",
        f"{c['unidades']} unidades durante {c['dias']} días. Detector: z robusto por unidad contra su",
        f"propia historia sin alertas, umbral {fmt(c['umbral'], 1)}; los primeros {calentamiento} días",
        "solo arman la historia.",
        "",
        "| Medida | Valor |",
        "|---|---:|",
        f"| Faltantes detectados el mismo día | {c['faltantes_detectados']} de {c['faltantes']} |",
        f"| Días hasta la primera alerta de ralentí | {demora if demora is not None else 'sin alerta'} |",
        f"| Días de ralentí marcados | {c['ralenti_dias_marcados']} de {c['ralenti_dias']} |",
        f"| Falsas alarmas | {c['falsas_alarmas']} en {fmt(c['dias_unidad_revisados'], 0)} días-camión"
        f" ({fmt(c['falsas_por_mil_dias'], 1)} cada 1.000) |",
        f"| Precisión (alertas que eran anomalías) | {fmt(100 * c['precision'], 0)} % |",
        f"| Litros de más en los días anómalos | {fmt(c['litros_en_juego'], 0)}"
        f" (Bs {fmt(c['bs_en_juego'], 0)}) |",
        f"| De esos, en días alertados | {fmt(c['litros_detectados'], 0)}"
        f" (Bs {fmt(c['bs_detectados'], 0)}) |",
        "",
    ]
    for figura in figuras:
        if figura.name.startswith("consumo_"):
            lineas += [f"![Consumo de {figura.stem[8:]}]({rel / figura.name})", ""]
    lineas += [f"![Sensibilidad del umbral]({rel / 'sensibilidad_umbral.png'})", ""]
    if (salidas / "escenarios.json").exists():
        lineas += seccion_demanda(salidas, rel)
    destino = salidas / "reporte.md"
    destino.write_text("\n".join(lineas), encoding="utf-8", newline="\n")
    return destino


def generar(
    salidas: Path, imagenes: Path, vias_json: Path, unidad: str | None = None, readme: Path | None = None
) -> list[Path]:
    """Dibuja todas las figuras, escribe el reporte y, si se da ``readme``, regenera su bloque de
    cifras; devuelve las rutas escritas."""
    imagenes.mkdir(parents=True, exist_ok=True)
    unidades = [unidad] if unidad else unidades_a_mostrar(_leer_diario(salidas))
    figuras = [
        figura_mapa(salidas, vias_json, imagenes),
        figura_barras(salidas, imagenes),
        *(figura_consumo(salidas, imagenes, u) for u in unidades),
        figura_sensibilidad(salidas, imagenes),
    ]
    demanda = (salidas / "escenarios.json").exists()
    if demanda:
        figuras += [figura_escenarios(salidas, imagenes), figura_recuperacion(salidas, imagenes)]
    escritas = [*figuras, escribir_reporte(salidas, imagenes, figuras)]
    if readme is not None and demanda and actualizar_readme(readme, bloque_readme(salidas)):
        escritas.append(readme)
    return escritas
