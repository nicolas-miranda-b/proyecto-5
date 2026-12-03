"""El día en el tiempo: horario de cada camión y pasos para animar el reparto.

* :func:`horario`: por camión, cuándo sale, cuándo llega a cada cliente, cuánto espera a que abra,
  cuándo empieza y termina la atención y cuándo vuelve. Son los tramos de un diagrama de Gantt.
* :func:`animacion`: la posición de cada camión cada ``paso_min`` minutos, interpolada sobre la
  geometría real de la ruta (los tramos de la red y su tiempo), quieto mientras espera o atiende.

Todo sale del plan medido (:func:`ruteo.planes.evaluar`) y de los tiempos por tramo de la red; no
se vuelve a resolver nada. Solo operaciones básicas en coma flotante, en el mismo orden siempre.
"""

from __future__ import annotations

import bisect
import itertools
from dataclasses import dataclass
from typing import Any

from ruteo.escenario import Escenario, Matrices
from ruteo.planes import Plan, Ruta
from ruteo.red import Red

#: Minutos entre dos pasos de la animación.
PASO_MIN = 2

#: Tipos de tramo del horario.
MANEJO, ESPERA, ATENCION = "manejo", "espera", "atencion"


@dataclass(frozen=True)
class Tramo:
    tipo: str
    inicio_min: float
    fin_min: float
    cliente: int = 0  # en espera y atención, el cliente; en manejo, el destino (0 = depósito)


def tramos_de_ruta(ruta: Ruta, escenario: Escenario, matrices: Matrices) -> list[Tramo]:
    """Manejo, espera y atención de una ruta, en orden, desde la salida hasta la vuelta."""
    tramos: list[Tramo] = []
    reloj, actual = ruta.salida_min, 0
    for cliente, inicio in zip(ruta.paradas, ruta.llegadas_min, strict=True):
        llega = reloj + float(matrices.tiempo[actual, cliente])
        tramos.append(Tramo(MANEJO, reloj, llega, cliente))
        if inicio > llega:
            tramos.append(Tramo(ESPERA, llega, inicio, cliente))
        fin = inicio + escenario.servicio_min
        tramos.append(Tramo(ATENCION, inicio, fin, cliente))
        reloj, actual = fin, cliente
    tramos.append(Tramo(MANEJO, reloj, reloj + float(matrices.tiempo[actual, 0]), 0))
    return tramos


def horario(plan: Plan, escenario: Escenario, matrices: Matrices) -> list[dict[str, Any]]:
    """Por camión: salida, vuelta, cada parada con su ventana y los tramos del Gantt (minutos
    desde las 08:00, con un decimal)."""
    camiones: list[dict[str, Any]] = []
    for ruta in plan.rutas:
        tramos = tramos_de_ruta(ruta, escenario, matrices)
        llegadas = {t.cliente: t.fin_min for t in tramos if t.tipo == MANEJO and t.cliente}
        camiones.append(
            {
                "camion": ruta.camion,
                "vuelta": ruta.vuelta,
                "sale_min": round(ruta.salida_min, 1),
                "vuelve_min": round(tramos[-1].fin_min, 1),
                "carga": ruta.carga,
                "paradas": [
                    {
                        "cliente": cliente,
                        "cajas": escenario.cajas[cliente - 1],
                        "llega_min": round(llegadas[cliente], 1),
                        "inicia_min": round(inicio, 1),
                        "termina_min": round(inicio + escenario.servicio_min, 1),
                        "ventana_min": list(escenario.ventanas[cliente - 1]),
                        "margen_min": round(escenario.ventanas[cliente - 1][1] - inicio, 1),
                    }
                    for cliente, inicio in zip(ruta.paradas, ruta.llegadas_min, strict=True)
                ],
                "tramos": [
                    {"tipo": t.tipo, "inicio_min": round(t.inicio_min, 1), "fin_min": round(t.fin_min, 1)}
                    for t in tramos
                ],
            }
        )
    return camiones


def recorrido_con_tiempo(
    grafo: Red, ruta: Ruta, escenario: Escenario, matrices: Matrices
) -> list[tuple[float, float, float]]:
    """Puntos (minuto, lon, lat) de la ruta sobre la red, con el tiempo de cada tramo de la red.

    En cada cliente el punto se repite: una vez a la hora en que llega y otra a la hora en que se
    va, así que entre las dos el camión está quieto (espera y atención).
    """
    tramos = [t for t in tramos_de_ruta(ruta, escenario, matrices) if t.tipo == MANEJO]
    recorrido = [0, *ruta.paradas, 0]
    puntos: list[tuple[float, float, float]] = []
    for tramo, (a, b) in zip(tramos, itertools.pairwise(recorrido), strict=True):
        camino = matrices.caminos[a, b]
        reloj = tramo.inicio_min
        puntos.append((reloj, camino[0][0], camino[0][1]))
        for u, v in itertools.pairwise(camino):
            reloj += float(grafo[u][v]["min"])
            puntos.append((reloj, v[0], v[1]))
    return puntos


def _posicion(
    puntos: list[tuple[float, float, float]], tiempos: list[float], t: float
) -> tuple[float, float]:
    k = bisect.bisect_right(tiempos, t)
    if k == 0:
        return puntos[0][1], puntos[0][2]
    if k == len(puntos):
        return puntos[-1][1], puntos[-1][2]
    t0, x0, y0 = puntos[k - 1]
    t1, x1, y1 = puntos[k]
    f = 0.0 if t1 <= t0 else (t - t0) / (t1 - t0)
    return x0 + f * (x1 - x0), y0 + f * (y1 - y0)


def animacion(
    grafo: Red, plan: Plan, escenario: Escenario, matrices: Matrices, paso_min: int = PASO_MIN
) -> dict[str, Any]:
    """Posición de cada camión en cada paso, desde la primera salida hasta la última vuelta.

    ``camiones[k]["pos"][i]`` es ``[lon, lat]`` en el minuto ``inicio_min + i * paso_min``; si el
    camión todavía no salió o ya volvió, la del depósito. ``estado`` dice qué hace en ese paso:
    0 en el depósito, 1 maneja, 2 espera, 3 atiende.
    """
    codigo = {MANEJO: 1, ESPERA: 2, ATENCION: 3}
    sale = min(r.salida_min for r in plan.rutas)
    vuelve = max(r.vuelve_min for r in plan.rutas)
    inicio = int(sale // paso_min) * paso_min
    pasos = int((vuelve - inicio) // paso_min) + 2
    camiones: list[dict[str, Any]] = []
    for ruta in plan.rutas:
        puntos = recorrido_con_tiempo(grafo, ruta, escenario, matrices)
        tiempos = [p[0] for p in puntos]
        tramos = tramos_de_ruta(ruta, escenario, matrices)
        posiciones: list[list[float]] = []
        estados: list[int] = []
        for i in range(pasos):
            t = float(inicio + i * paso_min)
            if t < ruta.salida_min or t > tramos[-1].fin_min:
                posiciones.append([round(escenario.deposito[0], 5), round(escenario.deposito[1], 5)])
                estados.append(0)
                continue
            lon, lat = _posicion(puntos, tiempos, t)
            posiciones.append([round(lon, 5), round(lat, 5)])
            actual = next(x for x in tramos if x.inicio_min <= t <= x.fin_min)
            estados.append(codigo[actual.tipo])
        camiones.append({"camion": ruta.camion, "pos": posiciones, "estado": estados})
    return {"inicio_min": inicio, "paso_min": paso_min, "pasos": pasos, "camiones": camiones}
