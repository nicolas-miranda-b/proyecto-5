"""Detector de consumo anómalo: picos inyectados, serie limpia, ralentí y evaluación."""

from __future__ import annotations

import numpy as np

from ruteo import combustible as cb


def _serie(semilla: int, dias: int = 90, base: float = 35.0) -> np.ndarray:
    return base * np.random.default_rng(semilla).normal(1.0, 0.045, dias)


def test_encuentra_picos_inyectados() -> None:
    serie = _serie(1)
    picos = [30, 52, 77]
    serie[picos] *= 1.30
    alerta = cb.detectar(serie).alerta
    assert alerta[picos].all()
    assert int(alerta.sum()) == len(picos)


def test_no_alerta_en_una_serie_limpia() -> None:
    assert not cb.detectar(_serie(2)).alerta.any()


def test_serie_plana_no_divide_por_cero() -> None:
    deteccion = cb.detectar(np.full(40, 33.0))
    assert not deteccion.alerta.any()
    assert np.isfinite(deteccion.z[cb.CALENTAMIENTO :]).all()


def test_no_mira_antes_del_calentamiento() -> None:
    serie = _serie(3)
    serie[5] *= 2
    deteccion = cb.detectar(serie)
    assert not deteccion.alerta[: cb.CALENTAMIENTO].any()
    assert np.isnan(deteccion.z[: cb.CALENTAMIENTO]).all()


def test_un_alza_sostenida_no_se_vuelve_normal() -> None:
    """Los días alertados no entran a la historia: el ralentí se sigue viendo días después."""
    serie = _serie(4)
    serie[50:62] *= 1.25
    alerta = cb.detectar(serie).alerta
    assert alerta[50:62].sum() >= 10
    assert not alerta[62:].any()


def test_gastar_menos_no_es_alerta() -> None:
    serie = _serie(5)
    serie[40] *= 0.6
    assert not cb.detectar(serie).alerta[40]


def test_evaluacion_cuenta_lo_inyectado() -> None:
    flota = cb.simular_flota(semilla=11)
    evaluacion = cb.evaluar(flota, cb.detectar_flota(flota))
    reales = np.stack([u.real for u in flota.unidades])[:, cb.CALENTAMIENTO :]
    assert evaluacion.faltantes == int((reales == cb.FALTANTE).sum())
    assert evaluacion.ralenti_dias == 14
    assert evaluacion.dias_unidad == (90 - cb.CALENTAMIENTO) * 14
    assert 0 <= evaluacion.litros_detectados <= evaluacion.litros_en_juego
    assert evaluacion.ralenti_dias_hasta_alerta is not None


def test_curva_de_sensibilidad_va_en_el_sentido_esperado() -> None:
    flota = cb.simular_flota(semilla=11)
    curva = cb.curva_sensibilidad(flota, [2.0, 3.5, 5.0])
    assert curva[0].falsas >= curva[1].falsas >= curva[2].falsas
    assert curva[0].detectadas >= curva[2].detectadas


def test_la_flota_es_reproducible() -> None:
    a, b = cb.simular_flota(semilla=5), cb.simular_flota(semilla=5)
    for ua, ub in zip(a.unidades, b.unidades, strict=True):
        assert np.array_equal(ua.l100, ub.l100)
        assert np.array_equal(ua.real, ub.real)
