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


def test_cusum_ve_un_alza_chica_que_el_z_no_ve() -> None:
    serie = _serie(6)
    serie[45:59] *= 1.07  # 7 %: poco más que la variación diaria (4,5 %)
    det = cb.detectar(serie)
    combinada = cb.con_cusum(det)
    assert combinada.alerta[45:59].any()
    assert (combinada.alerta >= det.alerta).all()  # el combinado nunca pierde una alerta del z


def test_cusum_vuelve_a_cero_tras_la_alarma() -> None:
    z = np.array([np.nan] * 3 + [2.0] * 10)
    control = cb.cusum(z, k=0.5, h=5.0)
    assert np.isnan(control.s[:3]).all()
    primera = int(np.argmax(control.alarma))
    assert control.s[primera] > 5.0
    assert control.s[primera + 1] == 1.5  # empezó de nuevo desde 0


def test_cusum_acota_los_picos() -> None:
    # Un pico de z = 50 suma como el umbral (3,5), no como 50: no dispara el CUSUM solo.
    z = np.array([0.0, 50.0, 0.0, 0.0])
    control = cb.cusum(z)
    assert not control.alarma.any()
    assert control.s[1] == cb.UMBRAL - cb.CUSUM_K


def test_validacion_con_anomalias_sembradas() -> None:
    v = cb.validar(semilla=3, replicas=20)
    assert set(v.picos) == set(cb.MAGNITUDES_PICO)
    assert set(v.alzas) == set(cb.MAGNITUDES_ALZA)
    for z, combinado in [*v.picos.values(), *v.alzas.values()]:
        assert combinado.detectadas >= z.detectadas
        assert z.replicas == combinado.replicas == 20
    assert v.falsas[1] >= v.falsas[0]
    grande = v.alzas[max(cb.MAGNITUDES_ALZA)]
    assert grande[0].p_detecta == 1.0
    assert v == cb.validar(semilla=3, replicas=20)
