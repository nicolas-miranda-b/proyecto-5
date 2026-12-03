"""Heurísticas clásicas y cota inferior: planes válidos y una cota que nunca pasa al óptimo."""

from __future__ import annotations

import itertools
from collections.abc import Iterator, Sequence
from dataclasses import replace

import pytest

from ruteo.calidad import comparar_metodos, costos_abajo, cota_inferior
from ruteo.escenario import Escenario, Matrices, recortar
from ruteo.heuristicas import (
    ahorros,
    insercion_con_ventanas,
    manejo,
    mejora_local,
    segundos,
    vecino_con_capacidad,
)
from ruteo.planes import evaluar, plan_antes, plan_despues

LIMITE_PRUEBAS = 300


def _valido(escenario: Escenario, rutas: Sequence[Sequence[int]]) -> None:
    assert sorted(c for r in rutas for c in r) == list(range(1, escenario.n + 1))
    assert all(sum(escenario.cajas[c - 1] for c in r) <= escenario.capacidad for r in rutas)


def test_heuristicas_dan_planes_validos(escenario: Escenario, matrices: Matrices) -> None:
    costos = segundos(matrices)
    for rutas in (
        vecino_con_capacidad(escenario, costos),
        ahorros(escenario, costos),
        insercion_con_ventanas(escenario, costos),
    ):
        _valido(escenario, rutas)


def test_la_busqueda_local_no_empeora(escenario: Escenario, matrices: Matrices) -> None:
    costos = segundos(matrices)
    for inicial in (vecino_con_capacidad(escenario, costos), ahorros(escenario, costos)):
        mejorado = mejora_local(escenario, costos, inicial)
        _valido(escenario, mejorado)
        assert manejo(costos, mejorado) <= manejo(costos, inicial)


def test_la_insercion_respeta_las_ventanas(escenario: Escenario, matrices: Matrices) -> None:
    ventanas = tuple((0, 60) if i % 2 else (90, 200) for i in range(escenario.n))
    con = replace(escenario, ventanas=ventanas)
    rutas = insercion_con_ventanas(con, segundos(matrices))
    _valido(con, rutas)
    plan = evaluar(con, matrices, rutas, "inserción", con_ventanas=True)
    assert plan.ventanas_incumplidas == 0
    assert not any(r.fuera_de_jornada for r in plan.rutas)


def test_ahorros_une_rutas(escenario: Escenario, matrices: Matrices) -> None:
    # Sin unir nada habría una ruta por cliente; los ahorros deben juntar varias.
    assert len(ahorros(escenario, segundos(matrices))) < escenario.n


def _particiones(elementos: list[int]) -> Iterator[list[list[int]]]:
    if not elementos:
        yield []
        return
    primero, resto = elementos[0], elementos[1:]
    for particion in _particiones(resto):
        yield [[primero], *particion]
        for k in range(len(particion)):
            yield [*particion[:k], [primero, *particion[k]], *particion[k + 1 :]]


def _optimo(escenario: Escenario, costos: list[list[int]]) -> int:
    """El menor manejo de un plan que respeta la capacidad, probando todo (pocos clientes)."""
    mejor = None
    for particion in _particiones(list(range(1, escenario.n + 1))):
        if any(sum(escenario.cajas[c - 1] for c in r) > escenario.capacidad for r in particion):
            continue
        total = sum(
            min(manejo(costos, [list(orden)]) for orden in itertools.permutations(r)) for r in particion
        )
        mejor = total if mejor is None else min(mejor, total)
    assert mejor is not None
    return mejor


def test_la_cota_no_pasa_al_optimo_de_fuerza_bruta(escenario: Escenario, matrices: Matrices) -> None:
    sub, sub_m = recortar(escenario, matrices, [1, 2, 3, 4, 5, 6])
    sub = replace(sub, capacidad=max(sub.cajas) + 6)  # varias rutas
    optimo = _optimo(sub, costos_abajo(sub_m)) / 60
    cota = cota_inferior(sub, sub_m)
    assert cota.manejo_min <= optimo + 0.05  # la cota se publica con un decimal
    assert cota.manejo_min >= 0.8 * optimo  # y no es trivial
    assert cota.completa


def test_la_cota_vale_para_todos_los_metodos(escenario: Escenario, matrices: Matrices) -> None:
    cvrp = plan_despues(escenario, matrices, limite_soluciones=LIMITE_PRUEBAS)
    cvrptw = plan_despues(escenario, matrices, con_ventanas=True, limite_soluciones=LIMITE_PRUEBAS)
    cota = cota_inferior(escenario, matrices)
    metodos = comparar_metodos(escenario, matrices, plan_antes(escenario, matrices), cvrp, cvrptw)
    assert [m.clave for m in metodos] == [
        "zonas",
        "vecino",
        "ahorros",
        "ahorros_local",
        "insercion",
        "cvrp",
        "cvrptw",
    ]
    for metodo in metodos:
        if metodo.plan.cajas_de_mas == 0:
            assert metodo.manejo_min >= cota.manejo_min - 0.05, metodo.nombre
    # El plan de OR-Tools sin ventanas no maneja más que los ahorros.
    por_clave = {m.clave: m for m in metodos}
    assert por_clave["cvrp"].manejo_min <= por_clave["ahorros"].manejo_min + 1e-9


@pytest.mark.parametrize("rondas", [1, 3])
def test_mas_rondas_no_bajan_la_cota(escenario: Escenario, matrices: Matrices, rondas: int) -> None:
    menos = cota_inferior(escenario, matrices, rondas=rondas)
    mas = cota_inferior(escenario, matrices, rondas=rondas + 5)
    assert mas.manejo_min >= menos.manejo_min - 0.05
