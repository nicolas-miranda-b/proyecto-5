"""Robustez del plan y horario por camión: sorteos, tardanzas, holgura, Gantt y animación."""

from __future__ import annotations

import itertools
from dataclasses import replace

import numpy as np
import pytest

from ruteo import horarios as hr
from ruteo import robustez as rb
from ruteo.escenario import Escenario, Matrices
from ruteo.planes import Plan, plan_despues
from ruteo.red import Red

LIMITE_PRUEBAS = 300


@pytest.fixture(scope="module")
def plan(escenario: Escenario, matrices: Matrices) -> Plan:
    return plan_despues(escenario, matrices, con_ventanas=True, limite_soluciones=LIMITE_PRUEBAS)


def test_triangular_en_rango_y_con_su_media() -> None:
    t = rb.Triangular(0.8, 1.0, 1.5)
    x = t.sortear(np.random.default_rng(1), 200_000)
    assert x.min() >= 0.8
    assert x.max() <= 1.5
    assert x.mean() == pytest.approx(t.media, abs=0.005)


def test_sin_variabilidad_no_hay_tardanzas(plan: Plan, escenario: Escenario, matrices: Matrices) -> None:
    # Tiempos casi fijos e iguales a los del plan: el plan cumple las ventanas, así que nadie llega tarde.
    fija = rb.Variabilidad(
        dia=rb.Triangular(1.0, 1.0, 1.0 + 1e-9),
        tramo=rb.Triangular(1.0, 1.0, 1.0 + 1e-9),
        atencion_min=rb.Triangular(
            escenario.servicio_min - 1e-9, escenario.servicio_min, escenario.servicio_min
        ),
    )
    res = rb.simular(plan, escenario, matrices, dias=50, semilla=1, variabilidad=fija)
    assert res.tardias_media == 0
    assert all(p.p_tarde == 0 for p in res.paradas)
    assert len(res.paradas) == escenario.n


def test_viajes_muy_lentos_llegan_tarde(plan: Plan, escenario: Escenario, matrices: Matrices) -> None:
    lenta = rb.Variabilidad(dia=rb.Triangular(20.0, 20.0, 20.1))
    ventanas = tuple((0, 30) for _ in range(escenario.n))
    estrecho = replace(escenario, ventanas=ventanas)
    res = rb.simular(plan, estrecho, matrices, dias=50, semilla=1, variabilidad=lenta)
    assert res.tardias_media > 0
    assert res.p_alguna_tarde == 1.0


def test_la_simulacion_es_reproducible(plan: Plan, escenario: Escenario, matrices: Matrices) -> None:
    a = rb.simular(plan, escenario, matrices, dias=300, semilla=5)
    b = rb.simular(plan, escenario, matrices, dias=300, semilla=5)
    assert np.array_equal(a.tardias_por_dia, b.tardias_por_dia)
    assert a.paradas == b.paradas
    assert sum(rb.histograma(a.tardias_por_dia)) == 300


def test_con_holgura_recorta_sin_cerrar_antes_de_abrir(escenario: Escenario) -> None:
    con = replace(escenario, ventanas=((0, 180), (120, 130), *escenario.ventanas[2:]))
    recortado = rb.con_holgura(con, 30)
    assert recortado.ventanas[0] == (0, 150)
    assert recortado.ventanas[1] == (120, 120)


def test_tramos_del_horario_son_continuos(plan: Plan, escenario: Escenario, matrices: Matrices) -> None:
    for ruta in plan.rutas:
        tramos = hr.tramos_de_ruta(ruta, escenario, matrices)
        assert tramos[0].inicio_min == ruta.salida_min
        for a, b in itertools.pairwise(tramos):
            assert b.inicio_min == pytest.approx(a.fin_min)
        assert tramos[-1].fin_min == pytest.approx(ruta.vuelve_min)
        atenciones = [t for t in tramos if t.tipo == hr.ATENCION]
        assert [t.cliente for t in atenciones] == list(ruta.paradas)
    horario = hr.horario(plan, escenario, matrices)
    assert [h["camion"] for h in horario] == [r.camion for r in plan.rutas]
    for camion in horario:
        for parada in camion["paradas"]:
            assert parada["llega_min"] <= parada["inicia_min"] + 1e-9
            assert parada["margen_min"] >= -1e-9  # el plan con ventanas no llega tarde


def test_animacion_quieta_en_el_cliente_y_en_el_deposito(
    grafo: Red, plan: Plan, escenario: Escenario, matrices: Matrices
) -> None:
    anim = hr.animacion(grafo, plan, escenario, matrices, paso_min=1)
    deposito = [round(escenario.deposito[0], 5), round(escenario.deposito[1], 5)]
    for ruta, camion in zip(plan.rutas, anim["camiones"], strict=True):
        assert len(camion["pos"]) == len(camion["estado"]) == anim["pasos"]
        for i, (pos, estado) in enumerate(zip(camion["pos"], camion["estado"], strict=True)):
            if estado == 0:
                assert pos == deposito
            if estado == 3:  # atiende: está en el nodo de un cliente de su ruta
                t = anim["inicio_min"] + i
                actual = next(
                    c
                    for c, ini in zip(ruta.paradas, ruta.llegadas_min, strict=True)
                    if ini <= t <= ini + escenario.servicio_min
                )
                lon, lat = escenario.clientes[actual - 1]
                assert pos == [round(lon, 5), round(lat, 5)]
        assert 1 in camion["estado"]  # alguna vez maneja
