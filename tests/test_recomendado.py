"""El plan recomendado (el CVRPTW con holgura) y la sensibilidad de la línea base con recarga."""

from __future__ import annotations

import pytest

from ruteo import robustez as rb
from ruteo.costos import entregas
from ruteo.planes import _recorrer
from ruteo.red import Red
from ruteo.salidas import Calidad, Ruteo, calidad_a_dict, correr_calidad, correr_ruteo

LIMITE_PRUEBAS = 300


@pytest.fixture(scope="module")
def ruteo(grafo: Red) -> Ruteo:
    return correr_ruteo(
        grafo,
        semilla=7,
        clientes=12,
        camiones=4,
        capacidad=30,
        servicio_min=5.0,
        limite_soluciones=LIMITE_PRUEBAS,
    )


@pytest.fixture(scope="module")
def calidad(grafo: Red, ruteo: Ruteo) -> Calidad:
    return correr_calidad(grafo, ruteo, limite_soluciones=LIMITE_PRUEBAS, dias_robustez=100)


def test_el_recomendado_es_el_plan_con_la_holgura_elegida(calidad: Calidad, ruteo: Ruteo) -> None:
    rec = calidad.recomendado
    assert rec is not None
    assert rec.holgura_min == rb.HOLGURA_RECOMENDADA_MIN
    assert rb.HOLGURA_RECOMENDADA_MIN in rb.HOLGURAS_MIN
    assert rec.plan is calidad.holguras[rec.holgura_min]
    assert rec.plan is not ruteo.despues_ventanas
    assert sorted(rec.plan.visitas()) == list(range(1, ruteo.escenario.n + 1))


def test_el_recomendado_se_mide_igual_con_las_ventanas_del_cliente(calidad: Calidad, ruteo: Ruteo) -> None:
    # El plan se resolvió con las ventanas recortadas. Recorrido con las que pidió cada cliente y
    # las mismas horas de salida da las mismas llegadas y esperas, nadie llega tarde, y a cada
    # cierre le queda de margen la holgura (o la ventana entera, si es más corta que la holgura).
    rec = calidad.recomendado
    assert rec is not None
    e, m = ruteo.escenario, ruteo.matrices
    for ruta in rec.plan.rutas:
        manejo, espera, km, llegadas, tardias = _recorrer(e, m, ruta.paradas, ruta.salida_min, True)
        assert tardias == []
        assert llegadas == pytest.approx(list(ruta.llegadas_min))
        assert (manejo, espera, km) == pytest.approx((ruta.manejo_min, ruta.espera_min, ruta.km))
        for cliente, inicio in zip(ruta.paradas, ruta.llegadas_min, strict=True):
            abre, cierra = e.ventanas[cliente - 1]
            assert cierra - inicio >= min(rec.holgura_min, cierra - abre) - 1e-6
    assert entregas(rec.plan, e).a_tiempo == e.n
    # El horario publicado lleva la ventana y el margen de verdad, no los recortados.
    for camion in rec.horario:
        for parada in camion["paradas"]:
            abre, cierra = e.ventanas[parada["cliente"] - 1]
            assert parada["ventana_min"] == [abre, cierra]
            assert parada["margen_min"] == pytest.approx(cierra - parada["inicia_min"], abs=0.05)


def test_las_cifras_del_recomendado_cuadran_con_la_tabla_de_robustez(calidad: Calidad, ruteo: Ruteo) -> None:
    datos = calidad_a_dict(calidad, ruteo)
    rec = datos["recomendado"]
    fila = next(p for p in datos["robustez"]["planes"] if p["holgura_min"] == rec["holgura_min"])
    assert rec["plan"]["km"] == fila["km"]
    assert rec["costo_bs"] == fila["costo_bs"]
    assert rec["simulacion"]["tardias_media"] == fila["tardias_media"]
    assert rec["simulacion"]["histograma_tardias"] == fila["histograma_tardias"]
    assert rec["plan"]["ventanas_incumplidas"] == 0
    assert rec["a_tiempo"] == rec["pedidos"] == ruteo.escenario.n
    # La distancia a la cota, como la de cualquier método que respeta la capacidad.
    cota = datos["cota"]["manejo_min"]
    assert rec["manejo_min"] >= cota
    assert rec["sobre_cota_pct"] == round(100 * (rec["manejo_min"] / cota - 1), 1)
    # El ahorro es contra el plan por zonas medido con ventanas: el de la tabla de métodos.
    zonas = next(m for m in datos["metodos"] if m["clave"] == "zonas")
    assert rec["ahorro"]["costo_bs"] == zonas["costo_bs"] - rec["costo_bs"]
    assert rec["ahorro"]["km"] == round(zonas["km"] - rec["plan"]["km"], 1)
    assert [p["cliente"] for p in rec["paradas"]] == [c for r in rec["plan"]["rutas"] for c in r["paradas"]]
    # Los métodos que se publican para la página no cambian: el recomendado va aparte.
    assert [m["clave"] for m in datos["metodos"]][-1] == "cvrptw"


def test_la_linea_base_con_recarga_es_un_dato_de_sensibilidad(calidad: Calidad, ruteo: Ruteo) -> None:
    datos = calidad_a_dict(calidad, ruteo)
    base = datos["linea_base_con_recarga"]
    con, sin = base["con_recarga"], base["sin_recarga"]
    # Con recarga, el plan por zonas entrega todo sin pasar la capacidad; puede hacer más vueltas.
    assert con["entregados"] == con["pedidos"] == ruteo.escenario.n
    assert con["cajas_de_mas"] == 0
    assert con["vueltas"] >= con["camiones"]
    # Sin recarga es la línea base publicada, la de la tabla de métodos: no cambia.
    zonas = next(m for m in datos["metodos"] if m["clave"] == "zonas")
    assert (sin["km"], sin["costo_bs"], sin["cajas_de_mas"]) == (
        zonas["km"],
        zonas["costo_bs"],
        zonas["cajas_de_mas"],
    )
    # El ahorro de cada plan optimizado frente a las dos líneas base difiere en lo que difieren ellas.
    assert [a["holgura_min"] for a in base["ahorro"]] == [0, rb.HOLGURA_RECOMENDADA_MIN]
    for ahorro in base["ahorro"]:
        diferencia = ahorro["con_recarga"]["costo_bs"] - ahorro["sin_recarga"]["costo_bs"]
        assert diferencia == con["costo_bs"] - sin["costo_bs"]
    recomendado = base["ahorro"][-1]
    assert recomendado["sin_recarga"]["costo_bs"] == datos["recomendado"]["ahorro"]["costo_bs"]
