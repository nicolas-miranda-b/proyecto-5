"""Escenarios chicos para que las pruebas corran rápido: una grilla de calles alrededor del centro."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ruteo.config import CENTRO
from ruteo.escenario import Escenario, Matrices, calcular_matrices, simular_escenario
from ruteo.red import Red, Via, construir_grafo


def vias_grilla(lado: int = 9, paso: float = 0.004) -> list[Via]:
    """Grilla de ``lado`` x ``lado`` calles centrada en la plaza, con clases distintas."""
    lat0 = CENTRO[0] - paso * (lado - 1) / 2
    lon0 = CENTRO[1] - paso * (lado - 1) / 2
    vias: list[Via] = []
    for i in range(lado):
        fila = [[round(lon0 + j * paso, 5), round(lat0 + i * paso, 5)] for j in range(lado)]
        columna = [[round(lon0 + i * paso, 5), round(lat0 + j * paso, 5)] for j in range(lado)]
        vias.append({"clase": "primary" if i % 3 == 0 else "tertiary", "nombre": f"fila {i}", "puntos": fila})
        vias.append({"clase": "secondary", "nombre": f"columna {i}", "puntos": columna})
    return vias


@pytest.fixture(scope="session")
def grafo() -> Red:
    return construir_grafo(vias_grilla())


@pytest.fixture(scope="session")
def escenario(grafo: Red) -> Escenario:
    return simular_escenario(grafo, semilla=7, clientes=12, camiones=4, capacidad=30, servicio_min=5.0)


@pytest.fixture(scope="session")
def matrices(grafo: Red, escenario: Escenario) -> Matrices:
    return calcular_matrices(grafo, escenario.paradas)


@pytest.fixture(scope="session")
def archivo_vias(tmp_path_factory: pytest.TempPathFactory) -> Path:
    ruta = tmp_path_factory.mktemp("datos") / "vias.json"
    ruta.write_text(json.dumps(vias_grilla()), encoding="utf-8")
    return ruta
