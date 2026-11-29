"""Días que no entran: disyunciones, segunda vuelta, causas, costos y salidas de recuperación.

Todo sobre la grilla de prueba, con 20 pedidos (131 cajas) para 4 camiones de 30 (120 cajas por
vuelta) y límites de soluciones bajos, para que corra en segundos.
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Sequence
from dataclasses import replace

import pytest

from ruteo.config import CONSUMO_REPARTO_L100, PRECIO_DIESEL_BS, RECARGA_MIN
from ruteo.costos import PRECIOS, costo_plan, entregas
from ruteo.demanda import Dia, Opcion, correr_demanda, dia_normal, opciones_de_recuperacion, recomendar
from ruteo.escenario import Escenario, Matrices, calcular_matrices, recortar, simular_escenario
from ruteo.planes import (
    CAUSA_BUSQUEDA,
    CAUSA_CAPACIDAD,
    CAUSA_VENTANA,
    Plan,
    causa_fuera,
    cuenta_capacidad,
    empaquetar,
    evaluar,
    evaluar_vueltas,
    plan_antes,
    plan_antes_con_recarga,
    plan_despues,
    repartir,
    rutas_antes,
)
from ruteo.red import Red
from ruteo.salidas import escenarios

LIMITE = 300


@pytest.fixture(scope="module")
def alta(grafo: Red) -> tuple[Escenario, Matrices]:
    escenario = simular_escenario(grafo, semilla=7, clientes=20, camiones=4, capacidad=30, servicio_min=5.0)
    assert escenario.cajas_totales > escenario.camiones * escenario.capacidad  # no entra en una vuelta
    return escenario, calcular_matrices(grafo, escenario.paradas)


@pytest.fixture(scope="module")
def dos_vueltas(alta: tuple[Escenario, Matrices]) -> Plan:
    escenario, matrices = alta
    return plan_despues(
        escenario, matrices, con_ventanas=True, disyunciones=True, recargas=1, limite_soluciones=LIMITE
    )


@pytest.fixture(scope="module")
def una_vuelta(alta: tuple[Escenario, Matrices]) -> Plan:
    escenario, matrices = alta
    return plan_despues(escenario, matrices, con_ventanas=True, disyunciones=True, limite_soluciones=LIMITE)


def verificar(
    plan: Plan, escenario: Escenario, *, vueltas_max: int, recarga_min: float = RECARGA_MIN
) -> None:
    """Que lo que el plan entrega respete la capacidad, las ventanas, la jornada y las vueltas, y que
    cada pedido esté una sola vez: en una ruta o declarado fuera."""
    visitas = plan.visitas()
    assert len(visitas) == len(set(visitas))
    assert sorted(visitas + list(plan.fuera)) == list(range(1, escenario.n + 1))
    assert plan.camiones <= escenario.camiones
    for ruta in plan.rutas:
        assert ruta.carga == sum(escenario.cajas[p - 1] for p in ruta.paradas) <= escenario.capacidad
        assert not ruta.fuera_de_jornada
        for parada, inicio in zip(ruta.paradas, ruta.llegadas_min, strict=True):
            abre, cierra = escenario.ventanas[parada - 1]
            assert abre - 1e-6 <= inicio <= cierra + 1e-6
    for camion in {r.camion for r in plan.rutas}:
        suyas = sorted((r for r in plan.rutas if r.camion == camion), key=lambda r: r.vuelta)
        assert [r.vuelta for r in suyas] == list(range(1, len(suyas) + 1))
        assert len(suyas) <= vueltas_max
        for antes, despues in itertools.pairwise(suyas):
            assert despues.salida_min >= antes.vuelve_min + recarga_min - 1e-6


# --------------------------------------------------------------------------- #
# Demanda alta: segunda vuelta
# --------------------------------------------------------------------------- #


def test_demanda_alta_cada_entrega_una_vez_o_declarada_fuera(
    alta: tuple[Escenario, Matrices], dos_vueltas: Plan, una_vuelta: Plan
) -> None:
    escenario, _ = alta
    for plan in (dos_vueltas, una_vuelta):
        visitas = plan.visitas()
        assert len(visitas) == len(set(visitas))
        assert sorted(visitas + list(plan.fuera)) == list(range(1, escenario.n + 1))


def test_demanda_alta_respeta_capacidad_ventanas_y_jornada(
    alta: tuple[Escenario, Matrices], dos_vueltas: Plan, una_vuelta: Plan
) -> None:
    escenario, _ = alta
    verificar(dos_vueltas, escenario, vueltas_max=2)
    verificar(una_vuelta, escenario, vueltas_max=1)
    # Con dos vueltas entra todo, y alguno vuelve a cargar.
    assert dos_vueltas.fuera == ()
    assert dos_vueltas.vueltas > dos_vueltas.camiones


def test_manual_con_recarga_respeta_la_capacidad_y_sus_zonas(alta: tuple[Escenario, Matrices]) -> None:
    escenario, matrices = alta
    plan = plan_antes_con_recarga(escenario, matrices)
    assert sorted(plan.visitas()) == list(range(1, escenario.n + 1))
    assert all(r.carga <= escenario.capacidad for r in plan.rutas)
    # Cada camión reparte su zona fija, aunque vuelva a cargar.
    zonas = sorted(sorted(z) for z in rutas_antes(escenario, matrices) if z)
    por_camion = sorted(
        sorted(p for r in plan.rutas if r.camion == c for p in r.paradas) for c in range(1, 5)
    )
    assert por_camion == zonas
    assert plan.vueltas > plan.camiones
    # Una vuelta siguiente sale cuando el camión volvió y cargó.
    for camion in {r.camion for r in plan.rutas}:
        suyas = [r for r in plan.rutas if r.camion == camion]
        for antes, despues in itertools.pairwise(suyas):
            assert despues.salida_min >= antes.vuelve_min + RECARGA_MIN - 1e-6


def test_evaluar_vueltas_con_una_vuelta_es_evaluar(escenario: Escenario, matrices: Matrices) -> None:
    plan = plan_despues(escenario, matrices, con_ventanas=True, limite_soluciones=LIMITE)
    rutas = [list(r.paradas) for r in plan.rutas]
    a = evaluar(escenario, matrices, rutas, "x", con_ventanas=True)
    b = evaluar_vueltas(escenario, matrices, [[r] for r in rutas], "x")
    assert a.rutas == b.rutas


# --------------------------------------------------------------------------- #
# Disyunciones
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("con_ventanas", [False, True])
def test_disyunciones_en_un_caso_factible_dan_el_mismo_plan(
    escenario: Escenario, matrices: Matrices, con_ventanas: bool
) -> None:
    normal = plan_despues(escenario, matrices, con_ventanas=con_ventanas, limite_soluciones=LIMITE)
    con = plan_despues(
        escenario, matrices, con_ventanas=con_ventanas, disyunciones=True, limite_soluciones=LIMITE
    )
    assert con.fuera == ()
    assert con.rutas == normal.rutas
    assert con.solver["objetivo_min"] == normal.solver["objetivo_min"]


def test_sin_solucion_deja_fuera_al_menos_la_cuenta_de_capacidad(
    alta: tuple[Escenario, Matrices], una_vuelta: Plan
) -> None:
    escenario, _ = alta
    cuenta = cuenta_capacidad(escenario)
    assert cuenta.faltan_cajas == escenario.cajas_totales - 120 > 0
    assert sum(escenario.cajas[c - 1] for c in una_vuelta.fuera) >= cuenta.faltan_cajas
    assert len(una_vuelta.fuera) >= cuenta.pedidos_minimos_fuera >= 1


def test_cuenta_de_capacidad() -> None:
    base = Escenario(
        deposito=(0.0, 0.0),
        clientes=((0.0, 0.0),) * 5,
        cajas=(10, 9, 8, 3, 2),
        ventanas=((0, 480),) * 5,
        camiones=1,
        capacidad=20,
        servicio_min=5.0,
        jornada_min=480,
        semilla=0,
    )
    cuenta = cuenta_capacidad(base)
    assert (cuenta.cajas, cuenta.capacidad_flota, cuenta.faltan_cajas) == (32, 20, 12)
    assert cuenta.pedidos_minimos_fuera == 2  # 10 + 9 >= 12
    assert cuenta_capacidad(base, vueltas=2).alcanza


# --------------------------------------------------------------------------- #
# Empaquetado: el mínimo de pedidos fuera, contra la fuerza bruta
# --------------------------------------------------------------------------- #


def _max_entregables(cajas: Sequence[int], camiones: int, capacidad: int) -> int:
    """Fuerza bruta: cada pedido fuera (0) o en uno de los camiones; el mayor número que entra."""
    mejor = 0
    for destino in itertools.product(range(camiones + 1), repeat=len(cajas)):
        cargas = [0] * (camiones + 1)
        for q, k in zip(cajas, destino, strict=True):
            cargas[k] += q
        if all(c <= capacidad for c in cargas[1:]):
            mejor = max(mejor, sum(1 for k in destino if k))
    return mejor


def _sin_horario(cajas: Sequence[int], camiones: int, capacidad: int, base: Escenario) -> Escenario:
    """``base`` con otras cajas, otra flota y todos los clientes sin horario."""
    n = len(cajas)
    return replace(
        base,
        clientes=base.clientes[:n],
        cajas=tuple(cajas),
        ventanas=((0, base.jornada_min),) * n,
        camiones=camiones,
        capacidad=capacidad,
    )


def test_repartir_resuelve_lo_que_el_mas_grande_primero_no() -> None:
    # De mayor a menor, 5 + 4 y 4 + 3 + 2 dejan el último 2 sin lugar; 5 + 3 + 2 y 4 + 4 + 2 entran.
    cajas = [5, 4, 4, 3, 2, 2]
    reparto = repartir(cajas, 2, 10)
    assert reparto is not None
    assert sorted(i for camion in reparto for i in camion) == list(range(len(cajas)))
    assert all(sum(cajas[i] for i in camion) <= 10 for camion in reparto)
    # Suman 18 para 20 de capacidad, pero dos de 6 no entran juntos en un camión de 10.
    assert repartir([6, 6, 6], 2, 10) is None


def test_repartir_y_empaquetar_son_exactos(escenario: Escenario) -> None:
    sorteo = random.Random(20261129)
    for _ in range(40):
        n, camiones, capacidad = sorteo.randint(3, 7), sorteo.randint(1, 3), sorteo.randint(8, 20)
        cajas = [sorteo.randint(2, 12) for _ in range(n)]
        maximo = _max_entregables(cajas, camiones, capacidad)
        assert (repartir(cajas, camiones, capacidad) is not None) == (maximo == n)
        empaque = empaquetar(_sin_horario(cajas, camiones, capacidad, escenario))
        assert len(empaque) == camiones
        assert all(sum(cajas[c - 1] for c in camion) <= capacidad for camion in empaque)
        assert sum(len(c) for c in empaque) == maximo


@pytest.fixture(scope="module")
def cuatro_grandes(escenario: Escenario, matrices: Matrices) -> tuple[Escenario, Matrices]:
    """Cuatro pedidos de 16 cajas y dos de 3, sin horario, para 2 camiones de 30. La cuenta dice que
    basta sacar uno (70 cajas para 60), pero dos de 16 no entran juntos en un camión: van dos fuera."""
    chico = _sin_horario((16, 3, 16, 16, 3, 16), 2, 30, escenario)
    return recortar(chico, matrices, list(range(1, chico.n + 1)))


@pytest.mark.parametrize("con_ventanas", [False, True])
def test_disyunciones_dejan_fuera_el_minimo_exacto(
    cuatro_grandes: tuple[Escenario, Matrices], con_ventanas: bool
) -> None:
    escenario, matrices = cuatro_grandes
    minimo = escenario.n - _max_entregables(escenario.cajas, escenario.camiones, escenario.capacidad)
    assert minimo == 2 > cuenta_capacidad(escenario).pedidos_minimos_fuera
    plan = plan_despues(
        escenario, matrices, con_ventanas=con_ventanas, disyunciones=True, limite_soluciones=LIMITE
    )
    verificar(plan, escenario, vueltas_max=1)
    assert len(plan.fuera) == minimo
    assert plan.solver["primera_solucion"] == "empaquetado de capacidad"
    assert {causa_fuera(escenario, matrices, plan, c) for c in plan.fuera} == {CAUSA_CAPACIDAD}


def test_sin_solucion_deja_fuera_lo_minimo_todo_por_capacidad(
    alta: tuple[Escenario, Matrices], una_vuelta: Plan
) -> None:
    escenario, matrices = alta
    assert len(una_vuelta.fuera) == escenario.n - sum(len(c) for c in empaquetar(escenario))
    # Con lo mínimo fuera, cualquiera de ellos sumado al plan es un pedido más de los que entran.
    for cliente in una_vuelta.fuera:
        assert causa_fuera(escenario, matrices, una_vuelta, cliente) == CAUSA_CAPACIDAD


def test_causa_por_busqueda(escenario: Escenario, matrices: Matrices) -> None:
    # Un plan factible al que se le saca un pedido: entraba, a tiempo, donde estaba.
    plan = plan_despues(escenario, matrices, con_ventanas=True, limite_soluciones=LIMITE)
    sacado = plan.rutas[0].paradas[0]
    rutas = [[p for p in r.paradas if p != sacado] for r in plan.rutas]
    incompleto = evaluar(escenario, matrices, rutas, "uno de menos", con_ventanas=True, fuera=(sacado,))
    assert causa_fuera(escenario, matrices, incompleto, sacado) == CAUSA_BUSQUEDA


def test_causa_por_busqueda_cuando_hay_que_reacomodar(escenario: Escenario, matrices: Matrices) -> None:
    # Dos camiones de 10 con 5 + 2 cada uno: el pedido de 4 no entra en ninguno (7 + 4 > 10), pero
    # reacomodando, 5 + 5 y 2 + 2 + 4, entran todos. No es capacidad: la búsqueda no lo ubicó.
    chico = _sin_horario((5, 2, 5, 2, 4), 2, 10, escenario)
    plan = evaluar(chico, matrices, [[1, 2], [3, 4]], "sin reacomodar", fuera=(5,))
    assert all(r.carga + 4 > chico.capacidad for r in plan.rutas)
    assert causa_fuera(chico, matrices, plan, 5) == CAUSA_BUSQUEDA


def test_causa_por_ventana(escenario: Escenario, matrices: Matrices) -> None:
    # El cliente más lejano solo recibe en el primer minuto: ningún camión llega a tiempo.
    lejano = max(range(1, escenario.n + 1), key=lambda c: float(matrices.tiempo[0, c]))
    assert matrices.tiempo[0, lejano] > 1
    ventanas = tuple((0, 1) if c == lejano else v for c, v in enumerate(escenario.ventanas, start=1))
    imposible = replace(escenario, ventanas=ventanas)
    plan = plan_despues(imposible, matrices, con_ventanas=True, disyunciones=True, limite_soluciones=LIMITE)
    assert plan.fuera == (lejano,)
    assert causa_fuera(imposible, matrices, plan, lejano) == CAUSA_VENTANA


# --------------------------------------------------------------------------- #
# Costo y entregas
# --------------------------------------------------------------------------- #


def test_costo_del_plan(escenario: Escenario, matrices: Matrices) -> None:
    plan = plan_despues(escenario, matrices, con_ventanas=True, limite_soluciones=LIMITE)
    costo = costo_plan(plan, escenario.camiones)
    assert costo.diesel_bs == pytest.approx(plan.km * CONSUMO_REPARTO_L100 / 100 * PRECIO_DIESEL_BS)
    horas = sum(r.min for r in plan.rutas) / 60  # una vuelta: horas pagadas = horas en ruta
    assert costo.horas_tripulacion == pytest.approx(horas)
    assert costo.tripulacion_bs == pytest.approx(horas * PRECIOS.hora_tripulacion_bs)
    assert costo.horas_extra == 0
    assert costo.camiones_alquilados == 0
    assert costo.total_bs == pytest.approx(costo.diesel_bs + costo.tripulacion_bs)
    # Con un camión propio menos, uno se alquila.
    assert costo_plan(plan, plan.camiones - 1).alquiler_bs == PRECIOS.alquiler_camion_bs


def test_horas_extra_con_recargo(escenario: Escenario, matrices: Matrices) -> None:
    # Una vuelta que sale a las 15:50 vuelve pasadas las 16:00: eso es hora extra, al doble.
    plan = evaluar(escenario, matrices, [[1, 2, 3]], "tarde")
    ruta = replace(plan.rutas[0], salida_min=470.0)
    tarde = replace(plan, rutas=(ruta,))
    costo = costo_plan(tarde, escenario.camiones)
    extra = (ruta.vuelve_min - 480) / 60
    assert costo.horas_extra == pytest.approx(extra)
    normales = costo.horas_tripulacion - extra
    precio = PRECIOS.hora_tripulacion_bs
    assert costo.tripulacion_bs == pytest.approx(
        normales * precio + extra * precio * PRECIOS.recargo_hora_extra
    )


def test_entregas_con_sobrecarga_y_ventanas(escenario: Escenario, matrices: Matrices) -> None:
    # Todo en un camión: lo que pasa de su capacidad no se entrega.
    todos = list(range(1, escenario.n + 1))
    plan = evaluar(escenario, matrices, [todos], "uno solo", con_ventanas=True)
    resultado = entregas(plan, escenario)
    acumulado = 0
    caben = 0
    for c in todos:
        acumulado += escenario.cajas[c - 1]
        if acumulado > escenario.capacidad:
            break
        caben += 1
    assert resultado.entregados == caben
    assert resultado.sin_lugar == escenario.n - caben
    assert resultado.a_tiempo + resultado.tarde == resultado.entregados
    # Contra ventanas cerradas a la primera hora, casi nadie está a tiempo.
    cerradas = replace(escenario, ventanas=((0, 0),) * escenario.n)
    assert entregas(plan, cerradas).a_tiempo <= 1


# --------------------------------------------------------------------------- #
# Salidas de recuperación
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def opciones(alta: tuple[Escenario, Matrices], una_vuelta: Plan, dos_vueltas: Plan) -> tuple[Opcion, ...]:
    escenario, matrices = alta
    return opciones_de_recuperacion(
        escenario, matrices, una_vuelta, dos_vueltas, holgura_dia_normal=20, limite_soluciones=LIMITE
    )


def test_cada_salida_de_recuperacion_vuelve_factible_el_plan(
    alta: tuple[Escenario, Matrices], una_vuelta: Plan, opciones: tuple[Opcion, ...]
) -> None:
    escenario, matrices = alta
    claves = {o.clave: o for o in opciones}
    assert list(claves) == ["alquiler", "segunda_vuelta", "postergar", "ventanas"]

    alquiler = claves["alquiler"]
    extra = alquiler.detalle["camiones_extra"]
    assert extra >= math.ceil(cuenta_capacidad(escenario).faltan_cajas / escenario.capacidad)
    assert alquiler.factible and alquiler.cumple
    verificar(alquiler.hoy.plan, replace(escenario, camiones=escenario.camiones + extra), vueltas_max=1)
    assert alquiler.costo.camiones_alquilados == alquiler.hoy.plan.camiones - escenario.camiones

    segunda = claves["segunda_vuelta"]
    assert segunda.factible and segunda.cumple
    verificar(segunda.hoy.plan, escenario, vueltas_max=2)

    postergar = claves["postergar"]
    assert postergar.factible and not postergar.cumple  # entrega todo, pero no todo hoy
    postergados = [p["cliente"] for p in postergar.detalle["postergados"]]
    assert postergados == sorted(una_vuelta.fuera)
    verificar(postergar.hoy.plan, escenario, vueltas_max=1)
    assert postergar.manana is not None
    sub, _ = recortar(escenario, matrices, postergados)
    verificar(postergar.manana.plan, sub, vueltas_max=1)
    assert postergar.manana.plan.fuera == ()
    assert postergar.costo.total_bs == pytest.approx(
        postergar.hoy.costo.total_bs + postergar.manana.costo.total_bs
    )

    # Ensanchar ventanas no agrega cajas: con faltante de capacidad no recupera, y lo dice.
    ventanas = claves["ventanas"]
    assert not ventanas.factible and not ventanas.cumple
    assert set(ventanas.detalle["causas"].values()) == {CAUSA_CAPACIDAD}
    assert ventanas.detalle["cajas_fuera"] >= cuenta_capacidad(escenario).faltan_cajas


def test_se_recomienda_la_mas_barata_que_cumple(opciones: tuple[Opcion, ...]) -> None:
    recomendada = recomendar(opciones)
    cumplen = [o for o in opciones if o.cumple]
    assert cumplen
    assert recomendada == min(cumplen, key=lambda o: o.costo.total_bs).clave
    assert recomendar([o for o in opciones if not o.cumple and o.factible]) == "postergar"
    assert recomendar([o for o in opciones if not o.factible]) is None


def test_demanda_es_determinista(grafo: Red, escenario: Escenario, matrices: Matrices) -> None:
    manual = plan_antes(escenario, matrices, con_ventanas=True)
    optimizado = plan_despues(escenario, matrices, con_ventanas=True, limite_soluciones=LIMITE)
    normal: Dia = dia_normal(escenario, manual, optimizado)
    corridas = [
        escenarios(correr_demanda(grafo, normal, semilla=7, clientes=20, limite_soluciones=LIMITE))
        for _ in range(2)
    ]
    assert corridas[0] == corridas[1]
    assert corridas[0]["recuperacion"]["recomendada"] == "segunda_vuelta"
    assert corridas[0]["dias"]["sin_solucion"]["optimizado"]["fuera"] > 0
