"""Control de combustible: flota simulada, anomalías inyectadas y un detector robusto por unidad.

**Simulación** (todo simulado con semilla). Cada unidad tiene un rendimiento base en l/100 km y
un recorrido diario con ruido. Sobre esa serie se inyectan dos tipos de anomalía:

* *faltante* (robo o extracción de combustible): picos sueltos de 10 % a 45 % más de consumo en
  un día, en cuatro unidades;
* *ralentí*: dos semanas de consumo 17 % más alto sostenido en una unidad (motor encendido
  detenido, desvíos), más difícil de ver que un pico.

**Detector.** Cada día, cada unidad se compara con su propia historia previa sin alertas: con la
mediana ``m`` y la desviación absoluta mediana ``MAD`` de esos días se calcula el z robusto
(Iglewicz y Hoaglin) ``z = 0,6745 (x - m) / MAD``, y se alerta si ``z > umbral``. Es de una cola:
gastar menos de lo normal no es una alerta. Los días alertados no entran a la historia, para que
una anomalía no se vuelva «normal». Los primeros ``calentamiento`` días solo arman la historia.

**Umbral.** 3,5, el valor que proponen Iglewicz y Hoaglin (1993) para el z modificado; se fija
de antemano y no se ajusta mirando las anomalías inyectadas. La curva de sensibilidad
(:func:`curva_sensibilidad`) muestra qué se gana y qué se pierde al moverlo.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

#: Umbral del z robusto (Iglewicz y Hoaglin, 1993).
UMBRAL = 3.5

#: Días de historia antes de empezar a revisar.
CALENTAMIENTO = 14

#: Piso de la MAD como fracción de la mediana: evita dividir por cero en una serie plana.
PISO_MAD = 0.005

#: Constante que hace a la MAD comparable con la desviación estándar bajo normalidad.
_K = 0.6745

NORMAL, FALTANTE, RALENTI = 0, 1, 2
NOMBRE_TIPO = {NORMAL: "ninguna", FALTANTE: "faltante", RALENTI: "ralentí"}


@dataclass(frozen=True)
class Unidad:
    """Un camión de la flota y sus 90 días.

    ``l100_normal`` es el consumo que habría tenido sin anomalías; ``real`` marca el tipo de
    anomalía inyectada cada día (0 ninguna, 1 faltante, 2 ralentí).
    """

    nombre: str
    base: float
    km: NDArray[np.float64]
    l100_normal: NDArray[np.float64]
    l100: NDArray[np.float64]
    real: NDArray[np.int_]

    @property
    def litros(self) -> NDArray[np.float64]:
        return self.km * self.l100 / 100

    @property
    def litros_de_mas(self) -> NDArray[np.float64]:
        """Litros por encima de lo que habría consumido sin la anomalía (exacto: es simulado)."""
        return self.km * (self.l100 - self.l100_normal) / 100


@dataclass(frozen=True)
class Flota:
    dias: int
    unidades: tuple[Unidad, ...]


def simular_flota(
    semilla: int,
    *,
    unidades: int = 14,
    dias: int = 90,
    con_faltantes: Sequence[int] = (2, 5, 9, 11),
    con_ralenti: int | None = 7,
    ralenti: tuple[int, int] = (48, 62),
) -> Flota:
    """Simula la flota. Los índices de ``con_faltantes`` y ``con_ralenti`` empiezan en 0."""
    rng = np.random.default_rng(semilla)
    flota: list[Unidad] = []
    for indice in range(unidades):
        base = float(rng.uniform(30, 38))  # l/100 km: camión mediano cargado
        recorrido = np.clip(rng.normal(215, 45, dias), 90, 340)
        normal = base * rng.normal(1.0, 0.045, dias)
        consumo = normal.copy()
        real = np.zeros(dias, dtype=np.int_)
        if indice in con_faltantes:
            cuantos = int(rng.integers(2, 4))
            for dia in rng.choice(np.arange(20, dias), size=cuantos, replace=False):
                consumo[dia] *= float(rng.uniform(1.10, 1.45))
                real[dia] = FALTANTE
        if indice == con_ralenti:
            consumo[ralenti[0] : ralenti[1]] *= 1.17
            real[ralenti[0] : ralenti[1]] = RALENTI
        flota.append(
            Unidad(
                nombre=f"U-{indice + 1:02d}",
                base=base,
                km=recorrido,
                l100_normal=normal,
                l100=consumo,
                real=real,
            )
        )
    return Flota(dias=dias, unidades=tuple(flota))


@dataclass(frozen=True)
class Deteccion:
    """Resultado del detector sobre una serie. Antes del calentamiento, ``z`` es NaN."""

    alerta: NDArray[np.bool_]
    z: NDArray[np.float64]
    mediana: NDArray[np.float64]
    mad: NDArray[np.float64]


def detectar(
    serie: NDArray[np.float64], umbral: float = UMBRAL, calentamiento: int = CALENTAMIENTO
) -> Deteccion:
    """Z robusto de cada día contra la historia previa sin alertas de la misma serie."""
    dias = len(serie)
    alerta = np.zeros(dias, dtype=np.bool_)
    z = np.full(dias, np.nan)
    mediana = np.full(dias, np.nan)
    mad = np.full(dias, np.nan)
    for dia in range(calentamiento, dias):
        historia = serie[:dia][~alerta[:dia]]
        m = float(np.median(historia))
        d = max(float(np.median(np.abs(historia - m))), PISO_MAD * abs(m), 1e-9)
        mediana[dia], mad[dia] = m, d
        z[dia] = _K * (serie[dia] - m) / d
        alerta[dia] = z[dia] > umbral
    return Deteccion(alerta=alerta, z=z, mediana=mediana, mad=mad)


@dataclass(frozen=True)
class Evaluacion:
    """Cómo le fue al detector contra las anomalías inyectadas."""

    umbral: float
    dias_unidad: int
    inyectadas: int
    detectadas: int
    falsas: int
    faltantes: int
    faltantes_detectados: int
    ralenti_dias: int
    ralenti_dias_marcados: int
    ralenti_dias_hasta_alerta: int | None
    litros_en_juego: float
    litros_detectados: float

    @property
    def falsas_por_mil(self) -> float:
        return 1000 * self.falsas / self.dias_unidad if self.dias_unidad else 0.0

    @property
    def precision(self) -> float:
        """De los días alertados, cuántos eran anomalías."""
        marcados = self.detectadas + self.falsas
        return self.detectadas / marcados if marcados else 0.0


def evaluar(
    flota: Flota,
    detecciones: Sequence[Deteccion],
    umbral: float = UMBRAL,
    calentamiento: int = CALENTAMIENTO,
) -> Evaluacion:
    """Compara las alertas con lo inyectado. Solo cuentan los días revisados (tras el calentamiento)."""
    inyectadas = detectadas = falsas = faltantes = faltantes_ok = 0
    ralenti_dias = ralenti_ok = 0
    demora: int | None = None
    litros = litros_ok = 0.0
    for unidad, det in zip(flota.unidades, detecciones, strict=True):
        revisado = np.arange(flota.dias) >= calentamiento
        real, alerta = unidad.real, det.alerta & revisado
        anomalo = (real > 0) & revisado
        inyectadas += int(anomalo.sum())
        detectadas += int((anomalo & alerta).sum())
        falsas += int((~anomalo & alerta & revisado).sum())
        faltantes += int(((real == FALTANTE) & revisado).sum())
        faltantes_ok += int(((real == FALTANTE) & alerta).sum())
        es_ralenti = (real == RALENTI) & revisado
        if es_ralenti.any():
            ralenti_dias += int(es_ralenti.sum())
            ralenti_ok += int((es_ralenti & alerta).sum())
            aciertos = np.flatnonzero(es_ralenti & alerta)
            if len(aciertos):
                demora = int(aciertos[0] - np.argmax(es_ralenti)) + 1
        litros += float(unidad.litros_de_mas[anomalo].sum())
        litros_ok += float(unidad.litros_de_mas[anomalo & alerta].sum())
    return Evaluacion(
        umbral=umbral,
        dias_unidad=(flota.dias - calentamiento) * len(flota.unidades),
        inyectadas=inyectadas,
        detectadas=detectadas,
        falsas=falsas,
        faltantes=faltantes,
        faltantes_detectados=faltantes_ok,
        ralenti_dias=ralenti_dias,
        ralenti_dias_marcados=ralenti_ok,
        ralenti_dias_hasta_alerta=demora,
        litros_en_juego=litros,
        litros_detectados=litros_ok,
    )


def detectar_flota(
    flota: Flota, umbral: float = UMBRAL, calentamiento: int = CALENTAMIENTO
) -> list[Deteccion]:
    return [detectar(u.l100, umbral, calentamiento) for u in flota.unidades]


def curva_sensibilidad(
    flota: Flota, umbrales: Sequence[float], calentamiento: int = CALENTAMIENTO
) -> list[Evaluacion]:
    """Evalúa el detector con cada umbral. Se recalcula entero: la historia depende del umbral."""
    return [evaluar(flota, detectar_flota(flota, u, calentamiento), u, calentamiento) for u in umbrales]


#: Umbrales de la curva de sensibilidad.
UMBRALES_CURVA: tuple[float, ...] = tuple(round(2.0 + 0.25 * i, 2) for i in range(17))
