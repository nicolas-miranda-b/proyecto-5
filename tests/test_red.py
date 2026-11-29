"""Red vial: distancias, grafo, componente conexa y matrices."""

from __future__ import annotations

import networkx as nx
import numpy as np
import pytest

from ruteo.config import VELOCIDAD_KMH, VIAS
from ruteo.escenario import Escenario, Matrices
from ruteo.red import IndiceNodos, Red, Via, cargar_vias, construir_grafo, km, largo_camino


def test_km_un_grado_de_latitud() -> None:
    assert km((0.0, 0.0), (1.0, 0.0)) == pytest.approx(111.2, abs=0.1)


def test_grafo_tiene_largo_y_tiempo_segun_la_clase() -> None:
    vias: list[Via] = [{"clase": "trunk", "nombre": "", "puntos": [[-63.18, -17.78], [-63.17, -17.78]]}]
    grafo = construir_grafo(vias)
    (a, b, datos), *_ = grafo.edges(data=True)
    assert datos["min"] == pytest.approx(datos["km"] / VELOCIDAD_KMH["trunk"] * 60)
    assert datos["km"] == pytest.approx(km((a[1], a[0]), (b[1], b[0])))


def test_tramo_repetido_se_queda_con_el_mas_rapido() -> None:
    puntos = [[-63.18, -17.78], [-63.17, -17.78]]
    grafo = construir_grafo(
        [
            {"clase": "tertiary", "nombre": "", "puntos": puntos},
            {"clase": "trunk", "nombre": "", "puntos": puntos},
        ]
    )
    (_, _, datos), *_ = grafo.edges(data=True)
    assert datos["min"] == pytest.approx(datos["km"] / VELOCIDAD_KMH["trunk"] * 60)


def test_solo_queda_la_componente_conexa_mayor() -> None:
    vias: list[Via] = [
        {"clase": "primary", "nombre": "", "puntos": [[-63.18, -17.78], [-63.17, -17.78], [-63.16, -17.78]]},
        {"clase": "primary", "nombre": "suelta", "puntos": [[-63.0, -17.5], [-63.01, -17.5]]},
        {"clase": "footway", "nombre": "no es para camiones", "puntos": [[-63.18, -17.78], [-63.18, -17.77]]},
    ]
    grafo = construir_grafo(vias)
    assert grafo.number_of_nodes() == 3
    assert nx.is_connected(grafo)


def test_nodo_cercano(grafo: Red) -> None:
    indice = IndiceNodos.desde(grafo)
    nodo = indice.cercano(-17.7833, -63.1821)
    assert km((nodo[1], nodo[0]), (-17.7833, -63.1821)) < 0.3


def test_matrices_son_coherentes(escenario: Escenario, matrices: Matrices, grafo: Red) -> None:
    n = escenario.n + 1
    assert matrices.tiempo.shape == matrices.distancia.shape == (n, n)
    assert np.allclose(np.diag(matrices.tiempo), 0)
    # Red no dirigida: ir y volver cuesta lo mismo.
    assert np.allclose(matrices.tiempo, matrices.tiempo.T)
    for (i, j), camino in matrices.caminos.items():
        assert camino[0] == escenario.paradas[i]
        assert camino[-1] == escenario.paradas[j]
        assert largo_camino(grafo, camino) == pytest.approx(matrices.distancia[i, j])


def test_red_real_de_santa_cruz() -> None:
    """El archivo de OpenStreetMap del repositorio da la red que se publica."""
    grafo = construir_grafo(cargar_vias(VIAS))
    assert nx.is_connected(grafo)
    assert grafo.number_of_nodes() == 23442
    assert grafo.number_of_edges() == 24529
