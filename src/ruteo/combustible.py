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


# --------------------------------------------------------------------------- #
# Gráfico de control CUSUM: alzas sostenidas y chicas
# --------------------------------------------------------------------------- #

#: Referencia ``k`` y umbral ``h`` del CUSUM, en unidades del z robusto. Son los valores de manual
#: (Montgomery, *Introduction to Statistical Quality Control*): ``k = 0,5`` apunta a corrimientos de
#: una desviación estándar y ``h = 5`` da, con datos normales, una falsa alarma cada ~465 días.
#: Se fijaron antes de mirar los resultados.
CUSUM_K = 0.5
CUSUM_H = 5.0


@dataclass(frozen=True)
class Cusum:
    """CUSUM de una cola sobre el z robusto de cada día. Antes del calentamiento, ``s`` es NaN."""

    s: NDArray[np.float64]
    alarma: NDArray[np.bool_]


def cusum(z: NDArray[np.float64], k: float = CUSUM_K, h: float = CUSUM_H, tope: float = UMBRAL) -> Cusum:
    """``S_t = max(0, S_(t-1) + min(z_t, tope) − k)``; alarma si ``S_t > h``, y entonces vuelve a 0.

    El z se acota en ``tope`` (el umbral del detector): un pico de un día ya lo marca el z robusto,
    y sin el tope empujaría al CUSUM a una alarma que no agrega nada. Gastar menos resta (hasta 0):
    una cola, como el detector.
    """
    s = np.full(len(z), np.nan)
    alarma = np.zeros(len(z), dtype=np.bool_)
    acumulado = 0.0
    for dia, valor in enumerate(z):
        if np.isnan(valor):
            continue
        acumulado = max(0.0, acumulado + min(float(valor), tope) - k)
        s[dia] = acumulado
        if acumulado > h:
            alarma[dia] = True
            acumulado = 0.0
    return Cusum(s=s, alarma=alarma)


def con_cusum(deteccion: Deteccion, k: float = CUSUM_K, h: float = CUSUM_H) -> Deteccion:
    """El detector combinado: alerta si el z robusto pasa el umbral **o** si el CUSUM da alarma."""
    alarma = cusum(deteccion.z, k, h).alarma
    return Deteccion(
        alerta=deteccion.alerta | alarma, z=deteccion.z, mediana=deteccion.mediana, mad=deteccion.mad
    )


#: Tamaños de las anomalías sembradas en la validación: picos de un día y alzas de dos semanas.
MAGNITUDES_PICO: tuple[float, ...] = (0.05, 0.10, 0.15, 0.20, 0.30, 0.45)
MAGNITUDES_ALZA: tuple[float, ...] = (0.03, 0.05, 0.08, 0.12, 0.17, 0.25)
DURACION_ALZA = 14
REPLICAS_VALIDACION = 200


@dataclass(frozen=True)
class Acierto:
    """Cómo le fue a un detector con una anomalía de un tamaño, en ``replicas`` series."""

    detectadas: int  # series en que hubo al menos una alerta durante la anomalía
    replicas: int
    dias_marcados: int  # días de anomalía con alerta, sumando todas las series
    dias: int
    demora_total: int  # suma, en las detectadas, de los días hasta la primera alerta (1 = el mismo)

    @property
    def p_detecta(self) -> float:
        return self.detectadas / self.replicas if self.replicas else 0.0

    @property
    def demora_media(self) -> float | None:
        return self.demora_total / self.detectadas if self.detectadas else None

    @property
    def marcados(self) -> float:
        return self.dias_marcados / self.dias if self.dias else 0.0


@dataclass(frozen=True)
class Validacion:
    """El z robusto solo y el combinado con el CUSUM, sobre anomalías sembradas de cada tamaño."""

    replicas: int
    picos: dict[float, tuple[Acierto, Acierto]]  # magnitud → (z, z + CUSUM)
    alzas: dict[float, tuple[Acierto, Acierto]]
    falsas: tuple[int, int]  # alertas en series limpias: (z, z + CUSUM)
    dias_limpios: int

    def falsas_por_mil(self, indice: int) -> float:
        return 1000 * self.falsas[indice] / self.dias_limpios if self.dias_limpios else 0.0


def _serie_limpia(rng: np.random.Generator, dias: int) -> NDArray[np.float64]:
    """Un camión como los de :func:`simular_flota`, sin anomalías."""
    base = float(rng.uniform(30, 38))
    serie: NDArray[np.float64] = base * rng.normal(1.0, 0.045, dias)
    return serie


def _acierto(alertas: Sequence[NDArray[np.bool_]], inicios: Sequence[int], duracion: int) -> Acierto:
    detectadas = marcados = demora = 0
    for alerta, desde in zip(alertas, inicios, strict=True):
        tramo = alerta[desde : desde + duracion]
        marcados += int(tramo.sum())
        if tramo.any():
            detectadas += 1
            demora += int(np.argmax(tramo)) + 1
    return Acierto(detectadas, len(alertas), marcados, duracion * len(alertas), demora)


def validar(
    semilla: int,
    replicas: int = REPLICAS_VALIDACION,
    dias: int = 90,
    calentamiento: int = CALENTAMIENTO,
    umbral: float = UMBRAL,
) -> Validacion:
    """Siembra anomalías de tamaño conocido en series simuladas y cuenta qué detecta cada detector.

    Para cada tamaño, ``replicas`` series de un camión: un **pico** de un día (un faltante) en un día
    al azar desde el 21, o un **alza** de :data:`DURACION_ALZA` días (ralentí, un inyector que gotea)
    que empieza al azar entre el día 31 y el último posible. Las falsas alarmas se cuentan en otras
    ``replicas`` series limpias. Mismo umbral, mismo calentamiento y mismas series para los dos
    detectores: la diferencia es solo el CUSUM.
    """
    rng = np.random.default_rng(semilla)

    def detectores(serie: NDArray[np.float64]) -> tuple[NDArray[np.bool_], NDArray[np.bool_]]:
        det = detectar(serie, umbral, calentamiento)
        return det.alerta, con_cusum(det).alerta

    def sembrar(
        magnitudes: Sequence[float], duracion: int, primero: int
    ) -> dict[float, tuple[Acierto, Acierto]]:
        salida: dict[float, tuple[Acierto, Acierto]] = {}
        for magnitud in magnitudes:
            solo_z: list[NDArray[np.bool_]] = []
            combinado: list[NDArray[np.bool_]] = []
            inicios: list[int] = []
            for _ in range(replicas):
                serie = _serie_limpia(rng, dias)
                desde = int(rng.integers(primero, dias - duracion + 1))
                serie[desde : desde + duracion] *= 1 + magnitud
                a, b = detectores(serie)
                solo_z.append(a)
                combinado.append(b)
                inicios.append(desde)
            salida[magnitud] = (_acierto(solo_z, inicios, duracion), _acierto(combinado, inicios, duracion))
        return salida

    picos = sembrar(MAGNITUDES_PICO, 1, 20)
    alzas = sembrar(MAGNITUDES_ALZA, DURACION_ALZA, 30)
    falsas_z = falsas_c = 0
    for _ in range(replicas):
        a, b = detectores(_serie_limpia(rng, dias))
        falsas_z += int(a[calentamiento:].sum())
        falsas_c += int(b[calentamiento:].sum())
    return Validacion(
        replicas=replicas,
        picos=picos,
        alzas=alzas,
        falsas=(falsas_z, falsas_c),
        dias_limpios=replicas * (dias - calentamiento),
    )
