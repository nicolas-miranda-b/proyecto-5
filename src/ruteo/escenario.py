"""Escenario simulado de un día de reparto y sus matrices de tiempo y distancia sobre la red.

Todo lo de este módulo es simulado con semilla: el depósito (un nodo de la red en la zona del
Parque Industrial), los clientes (nodos de la red, más probables cerca del centro), las cajas de
cada pedido y las ventanas horarias. Las matrices sí salen de la red vial real: el camino más
rápido entre cada par de puntos (Dijkstra), con su largo y su geometría.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

import networkx as nx
import numpy as np
from numpy.typing import NDArray

from ruteo.config import CENTRO, PARQUE_INDUSTRIAL
from ruteo.red import IndiceNodos, Nodo, Red, km, largo_camino

#: Ventanas horarias en minutos desde la salida del depósito (08:00 = 0).
#: Cada cliente recibe una según estas proporciones (supuesto del escenario).
TIPOS_VENTANA: tuple[tuple[str, int, int, float], ...] = (
    ("mañana", 0, 180, 0.35),  # recibe de 08:00 a 11:00
    ("media mañana", 120, 300, 0.25),  # recibe de 10:00 a 13:00
    ("libre", 0, 480, 0.40),  # recibe en toda la jornada
)


@dataclass(frozen=True)
class Escenario:
    """Un día de reparto: depósito, clientes, cajas, flota y ventanas.

    Los índices de ``clientes``, ``cajas`` y ``ventanas`` van de 0 a n-1; en las matrices y en
    las rutas el depósito es el 0 y el cliente ``i`` es el ``i + 1``.
    """

    deposito: Nodo
    clientes: tuple[Nodo, ...]
    cajas: tuple[int, ...]
    ventanas: tuple[tuple[int, int], ...]
    camiones: int
    capacidad: int
    servicio_min: float
    jornada_min: int
    semilla: int

    @property
    def n(self) -> int:
        return len(self.clientes)

    @property
    def paradas(self) -> tuple[Nodo, ...]:
        """Depósito y clientes, en el orden de las matrices."""
        return (self.deposito, *self.clientes)

    @property
    def cajas_totales(self) -> int:
        return sum(self.cajas)


def simular_escenario(
    grafo: Red,
    semilla: int,
    *,
    clientes: int = 64,
    camiones: int = 6,
    capacidad: int = 90,
    servicio_min: float = 7.0,
    cajas: tuple[int, int] = (2, 12),
    jornada_min: int = 480,
    escala_centro_km: float = 4.5,
    deposito: tuple[float, float] = PARQUE_INDUSTRIAL,
    centro: tuple[float, float] = CENTRO,
) -> Escenario:
    """Simula un día de reparto sobre ``grafo``.

    Los clientes son nodos distintos de la red, elegidos sin reemplazo con peso
    ``exp(-d / escala_centro_km)``, donde ``d`` es la distancia al centro: hay más clientes donde
    hay más calles y más cerca del centro. Las cajas son enteros uniformes entre ``cajas[0]`` y
    ``cajas[1]`` (incluidos).
    """
    rng = np.random.default_rng(semilla)
    indice = IndiceNodos.desde(grafo)
    nodo_deposito = indice.cercano(*deposito)
    candidatos = [n for n in indice.nodos if n != nodo_deposito]
    if clientes > len(candidatos):
        raise ValueError(f"La red tiene {len(candidatos)} nodos libres; se pidieron {clientes} clientes.")
    pesos = np.array([math.exp(-km(centro, (lat, lon)) / escala_centro_km) for lon, lat in candidatos])
    elegidos = rng.choice(len(candidatos), size=clientes, replace=False, p=pesos / pesos.sum())
    puntos = tuple(candidatos[int(i)] for i in elegidos)
    carga = tuple(int(c) for c in rng.integers(cajas[0], cajas[1] + 1, size=clientes))
    proporciones = np.array([t[3] for t in TIPOS_VENTANA])
    tipos = rng.choice(len(TIPOS_VENTANA), size=clientes, p=proporciones / proporciones.sum())
    ventanas = tuple((TIPOS_VENTANA[int(t)][1], min(TIPOS_VENTANA[int(t)][2], jornada_min)) for t in tipos)
    return Escenario(
        deposito=nodo_deposito,
        clientes=puntos,
        cajas=carga,
        ventanas=ventanas,
        camiones=camiones,
        capacidad=capacidad,
        servicio_min=servicio_min,
        jornada_min=jornada_min,
        semilla=semilla,
    )


@dataclass(frozen=True)
class Matrices:
    """Tiempo (min) y distancia (km) del camino más rápido entre cada par de paradas.

    ``caminos[i, j]`` es la lista de nodos de la red de ese camino: su geometría.
    """

    tiempo: NDArray[np.float64]
    distancia: NDArray[np.float64]
    caminos: dict[tuple[int, int], list[Nodo]]


def calcular_matrices(grafo: Red, paradas: tuple[Nodo, ...]) -> Matrices:
    """Un Dijkstra por parada, con el tiempo como peso; la distancia es la del camino más rápido.

    Se guarda el árbol de predecesores y se reconstruye solo el camino a cada parada (no a los
    miles de nodos de la red). Ante un empate de tiempos se toma el primer predecesor hallado,
    que depende solo del orden del grafo: el resultado es el mismo en cada corrida.
    """
    n = len(paradas)
    tiempo = np.zeros((n, n))
    distancia = np.zeros((n, n))
    caminos: dict[tuple[int, int], list[Nodo]] = {}
    for i, origen in enumerate(paradas):
        predecesores, tiempos = nx.dijkstra_predecessor_and_distance(grafo, origen, weight="min")
        for j, destino in enumerate(paradas):
            camino: list[Nodo] = [destino]
            while camino[-1] != origen:
                camino.append(predecesores[camino[-1]][0])
            camino.reverse()
            tiempo[i, j] = tiempos[destino]
            distancia[i, j] = largo_camino(grafo, camino)
            caminos[i, j] = camino
    return Matrices(tiempo=tiempo, distancia=distancia, caminos=caminos)


def recortar(escenario: Escenario, matrices: Matrices, clientes: Sequence[int]) -> tuple[Escenario, Matrices]:
    """El mismo día con solo ``clientes`` (índices de 1 a n), renumerados de 1 a k en ese orden.

    Las matrices se recortan, no se recalculan: los caminos son los mismos.
    """
    indices = [0, *clientes]
    sub = replace(
        escenario,
        clientes=tuple(escenario.clientes[c - 1] for c in clientes),
        cajas=tuple(escenario.cajas[c - 1] for c in clientes),
        ventanas=tuple(escenario.ventanas[c - 1] for c in clientes),
    )
    seleccion = np.ix_(indices, indices)
    caminos = {(i, j): matrices.caminos[a, b] for i, a in enumerate(indices) for j, b in enumerate(indices)}
    return sub, Matrices(
        tiempo=matrices.tiempo[seleccion].copy(),
        distancia=matrices.distancia[seleccion].copy(),
        caminos=caminos,
    )
