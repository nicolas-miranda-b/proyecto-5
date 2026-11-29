"""Red vial: de las vías de OpenStreetMap a un grafo con largo y tiempo por tramo.

El archivo de vías no trae el sentido de circulación, así que el grafo es no dirigido: un
tramo se puede recorrer en los dos sentidos. Se queda solo la componente conexa mayor, para
que entre dos puntos cualesquiera siempre haya camino.
"""

from __future__ import annotations

import itertools
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

import networkx as nx
import numpy as np
from numpy.typing import NDArray

from ruteo.config import VELOCIDAD_KMH

#: Un nodo de la red: (lon, lat), como en GeoJSON.
type Nodo = tuple[float, float]

#: La red vial: grafo no dirigido con atributos ``km`` y ``min`` en cada tramo.
type Red = nx.Graph[Nodo]


class Via(TypedDict):
    """Una vía tal como viene en ``data/scz_vias.json``."""

    clase: str
    nombre: str
    puntos: list[list[float]]


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distancia de círculo máximo en km entre dos puntos (lat, lon)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(h))


def cargar_vias(ruta: Path) -> list[Via]:
    """Lee las vías (lista de ``{clase, nombre, puntos}`` con puntos ``[lon, lat]``)."""
    datos: list[Via] = json.loads(ruta.read_text(encoding="utf-8"))
    return datos


def construir_grafo(vias: Iterable[Via], velocidades: Mapping[str, float] = VELOCIDAD_KMH) -> Red:
    """Grafo no dirigido con ``km`` y ``min`` por tramo, reducido a su componente conexa mayor.

    Si dos vías comparten un mismo tramo, queda el más rápido. Las clases que no están en
    ``velocidades`` se descartan.
    """
    grafo: Red = nx.Graph()
    for via in vias:
        velocidad = velocidades.get(via["clase"])
        if velocidad is None:
            continue
        nodos: list[Nodo] = [(float(lon), float(lat)) for lon, lat in via["puntos"]]
        for a, b in itertools.pairwise(nodos):
            largo = km((a[1], a[0]), (b[1], b[0]))
            if largo <= 0:
                continue
            minutos = largo / velocidad * 60
            if grafo.has_edge(a, b) and grafo[a][b]["min"] <= minutos:
                continue
            grafo.add_edge(a, b, km=largo, min=minutos)
    if grafo.number_of_nodes() == 0:
        raise ValueError("La red vial está vacía.")
    mayor = max(nx.connected_components(grafo), key=len)
    # Se arma de nuevo en el orden de inserción original: el orden de los nodos decide los
    # empates (nodo más cercano, caminos de igual tiempo) y tiene que ser el mismo en cada corrida.
    red: Red = nx.Graph()
    red.add_nodes_from(n for n in grafo.nodes if n in mayor)
    red.add_edges_from((a, b, d) for a, b, d in grafo.edges(data=True) if a in mayor)
    return red


@dataclass(frozen=True)
class IndiceNodos:
    """Búsqueda del nodo de la red más cercano a un punto."""

    nodos: list[Nodo]
    coords: NDArray[np.float64]

    @classmethod
    def desde(cls, grafo: Red) -> IndiceNodos:
        # Orden estable: el de inserción en el grafo, que sale del orden del archivo.
        nodos: list[Nodo] = list(grafo.nodes)
        return cls(nodos, np.array(nodos, dtype=np.float64))

    def cercano(self, lat: float, lon: float) -> Nodo:
        """Nodo más cercano a (lat, lon), con la longitud corregida por la latitud."""
        escala = math.cos(math.radians(lat))
        d2 = ((self.coords[:, 0] - lon) * escala) ** 2 + (self.coords[:, 1] - lat) ** 2
        return self.nodos[int(np.argmin(d2))]


def resumen_red(grafo: Red) -> dict[str, int]:
    """Tamaño de la red: nodos y tramos."""
    return {"nodos": grafo.number_of_nodes(), "tramos": grafo.number_of_edges()}


def largo_camino(grafo: Red, camino: Sequence[Nodo]) -> float:
    """Largo en km de un camino dado como lista de nodos."""
    return float(sum(grafo[a][b]["km"] for a, b in itertools.pairwise(camino)))
