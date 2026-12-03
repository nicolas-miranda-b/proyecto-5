"""Planes antes y después: visitas, capacidad, sobrecarga, ventanas y costo fijo."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from ruteo.config import CENTRO
from ruteo.escenario import Escenario, Matrices, calcular_matrices
from ruteo.planes import Plan, ahorro, evaluar, plan_antes, plan_despues, salida_mas_tarde, sector
from ruteo.red import Red

#: Límite de soluciones para las pruebas: alcanza para escenarios de una docena de clientes.
LIMITE_PRUEBAS = 300


def _visitas_una_vez(plan: Plan, escenario: Escenario) -> None:
    assert sorted(plan.visitas()) == list(range(1, escenario.n + 1))


def test_antes_visita_cada_cliente_una_vez(escenario: Escenario, matrices: Matrices) -> None:
    _visitas_una_vez(plan_antes(escenario, matrices), escenario)


def test_despues_visita_cada_cliente_una_vez_sin_pasar_la_capacidad(
    escenario: Escenario, matrices: Matrices
) -> None:
    plan = plan_despues(escenario, matrices, limite_soluciones=LIMITE_PRUEBAS)
    _visitas_una_vez(plan, escenario)
    assert all(r.carga <= escenario.capacidad for r in plan.rutas)
    assert plan.sobrecargadas == 0
    assert plan.camiones <= escenario.camiones
    assert plan.solver["corte"] == "soluciones"


def test_camiones_numerados_de_uno_a_k(escenario: Escenario, matrices: Matrices) -> None:
    plan = plan_despues(escenario, matrices, limite_soluciones=LIMITE_PRUEBAS)
    assert [r.camion for r in plan.rutas] == list(range(1, plan.camiones + 1))


@pytest.fixture(scope="module")
def un_solo_sector(grafo: Red) -> tuple[Escenario, Matrices]:
    """Ocho clientes al este del centro (mismo sector) con más cajas de las que entran en un camión."""
    este = [n for n in grafo.nodes if n[0] > CENTRO[1] + 0.003 and abs(n[1] - CENTRO[0]) < 0.0045]
    clientes = tuple(sorted(este)[:8])
    assert len(clientes) == 8
    assert len({sector(c, 3) for c in clientes}) == 1
    deposito = min(grafo.nodes, key=lambda n: (n[0] - CENTRO[1]) ** 2 + (n[1] - CENTRO[0]) ** 2)
    escenario = Escenario(
        deposito=deposito,
        clientes=clientes,
        cajas=(8,) * 8,
        ventanas=((0, 480),) * 8,
        camiones=3,
        capacidad=30,
        servicio_min=5.0,
        jornada_min=480,
        semilla=0,
    )
    return escenario, calcular_matrices(grafo, escenario.paradas)


def test_antes_marca_la_sobrecarga(un_solo_sector: tuple[Escenario, Matrices]) -> None:
    escenario, matrices = un_solo_sector
    plan = plan_antes(escenario, matrices)
    assert plan.camiones == 1  # las zonas fijas mandan todo al mismo camión
    assert plan.sobrecargadas == 1
    assert plan.cajas_de_mas == 64 - 30
    assert plan.rutas[0].sobrecarga == 34


def test_despues_reparte_la_carga_del_mismo_caso(un_solo_sector: tuple[Escenario, Matrices]) -> None:
    escenario, matrices = un_solo_sector
    plan = plan_despues(escenario, matrices, limite_soluciones=LIMITE_PRUEBAS)
    _visitas_una_vez(plan, escenario)
    assert plan.sobrecargadas == 0
    assert plan.camiones >= math.ceil(escenario.cajas_totales / escenario.capacidad)


def test_costo_fijo_usa_menos_camiones(un_solo_sector: tuple[Escenario, Matrices]) -> None:
    escenario, matrices = un_solo_sector
    holgado = replace(escenario, cajas=(5,) * 8, camiones=3)  # 40 cajas: alcanzan 2 camiones
    plan = plan_despues(holgado, matrices, costo_fijo_min=10_000, limite_soluciones=LIMITE_PRUEBAS)
    assert plan.camiones == 2
    assert plan.solver["costo_fijo_camion_min"] == 10_000


def test_ventanas_se_respetan(escenario: Escenario, matrices: Matrices) -> None:
    # Ventanas estrechas y alternadas: la mitad de los clientes solo recibe en la primera hora.
    ventanas = tuple((0, 60) if i % 2 else (90, 200) for i in range(escenario.n))
    con = replace(escenario, ventanas=ventanas)
    plan = plan_despues(con, matrices, con_ventanas=True, limite_soluciones=LIMITE_PRUEBAS)
    _visitas_una_vez(plan, con)
    assert plan.ventanas_incumplidas == 0
    for ruta in plan.rutas:
        assert not ruta.fuera_de_jornada
        for parada, inicio in zip(ruta.paradas, ruta.llegadas_min, strict=True):
            abre, cierra = ventanas[parada - 1]
            assert abre - 1e-6 <= inicio <= cierra + 1e-6
    # El plan que no mira las ventanas, medido contra ellas, sí incumple.
    ciego = plan_antes(con, matrices, con_ventanas=True)
    assert ciego.ventanas_incumplidas > 0


def test_salida_mas_tarde_evita_esperar(escenario: Escenario, matrices: Matrices) -> None:
    viaje = float(matrices.tiempo[0, 1])
    ventanas = ((60, 90), *escenario.ventanas[1:])
    con = replace(escenario, ventanas=ventanas)
    assert salida_mas_tarde(con, matrices, [1]) == pytest.approx(60 - viaje)
    plan = evaluar(con, matrices, [[1]], "una parada", con_ventanas=True)
    assert plan.rutas[0].espera_min == pytest.approx(0)
    assert plan.rutas[0].llegadas_min[0] == pytest.approx(60)


def test_salida_no_atrasa_una_parada_ya_tardia(escenario: Escenario, matrices: Matrices) -> None:
    ventanas = ((0, 0), (500, 600), *escenario.ventanas[2:])  # la 1 ya es tardía; la 2 obliga a esperar
    con = replace(escenario, ventanas=ventanas)
    assert salida_mas_tarde(con, matrices, [1, 2]) == 0.0


def test_ahorro_cuadra_con_las_cifras_publicadas(escenario: Escenario, matrices: Matrices) -> None:
    antes = plan_antes(escenario, matrices)
    despues = plan_despues(escenario, matrices, limite_soluciones=LIMITE_PRUEBAS)
    resultado = ahorro(antes, despues)
    assert resultado["km"] == round(round(antes.km, 1) - round(despues.km, 1), 1)
    assert np.isclose(resultado["km_pct"], round(100 * (1 - round(despues.km, 1) / round(antes.km, 1)), 1))


def test_el_corte_se_cuenta_por_soluciones_no_por_reloj(escenario: Escenario, matrices: Matrices) -> None:
    # Por soluciones: lo dice aunque el límite de tiempo sea muy chico para una máquina lenta.
    plan = plan_despues(escenario, matrices, limite_soluciones=50, limite_segundos=600)
    assert plan.solver["corte"] == "soluciones"
    # Por tiempo: la búsqueda guiada no termina sola, así que con un millón de soluciones corta el reloj.
    plan = plan_despues(escenario, matrices, limite_soluciones=1_000_000, limite_segundos=1)
    assert plan.solver["corte"] == "tiempo"
