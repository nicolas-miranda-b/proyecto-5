"""Robustez del plan: qué pasa con las ventanas cuando el día no sale como en la planilla.

El plan se arma con tiempos fijos (una velocidad por clase de vía y 7 minutos por cliente). Un día
real tiene tráfico, esperas en la puerta y clientes que tardan. Este módulo **simula muchos días
con el mismo plan** (mismas rutas, mismas horas de salida) y cuenta, en cada parada, cuántas veces
el camión llega después de que cierra la ventana.

**Variabilidad** (supuestos, rotulados en :data:`VARIABILIDAD`; con GPS de la flota se miden):

* un factor del **día**, común a todos los tramos (tráfico general): triangular entre 0,9 y 1,2;
* un factor por **tramo**, independiente: triangular entre 0,8 y 1,5 con moda 1 (los atascos alargan
  más de lo que acortan las calles libres);
* la **atención** de cada cliente: triangular entre 5 y 10 minutos con moda 6 (media 7, la del plan).

El chofer sigue el plan: sale a la hora prevista, espera si llega antes de que abra el cliente y, si
llega tarde, atiende igual y sigue.

**Holgura.** La forma estándar de proteger las ventanas es planificar con ellas cerradas unos
minutos antes. Se resuelve el mismo CVRPTW con las ventanas recortadas en 15 y en 30 minutos (el
plan con holgura) y se simula contra las ventanas **originales**: la holgura se paga en km y horas
y se cobra en entregas a tiempo. Las horas de salida son las del plan resuelto con holgura. El plan
con :data:`HOLGURA_RECOMENDADA_MIN` minutos es el que se recomienda; el plan sin holgura queda como
el paso anterior.

**Determinismo.** Solo se usan sorteos uniformes de un ``numpy.random.Generator`` con semilla y la
inversa de la triangular, que necesita solo raíz cuadrada y operaciones básicas (redondeadas igual
en cualquier procesador). No hay exponenciales ni logaritmos, cuyas implementaciones cambian el
último bit entre sistemas.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

from ruteo.escenario import Escenario, Matrices
from ruteo.planes import Plan

#: Días simulados por plan.
DIAS_SIMULADOS = 2000

#: Minutos de holgura con que se planifica: las ventanas se cierran antes por esa cantidad.
HOLGURAS_MIN: tuple[int, ...] = (15, 30)

#: La holgura del plan que se recomienda y se publica para la página (``recomendado``). Se eligió
#: mirando la simulación del día publicado: es la que deja menos entregas tarde, y ahí cuesta lo
#: mismo que el plan sin holgura. Es una decisión, no un cálculo: con otros datos se vuelve a mirar
#: la tabla de robustez.
HOLGURA_RECOMENDADA_MIN = 30

#: Tolerancia en minutos para declarar una llegada tardía.
_TOLERANCIA_MIN = 1e-6


@dataclass(frozen=True)
class Triangular:
    """Distribución triangular entre ``minimo`` y ``maximo`` con moda ``moda``."""

    minimo: float
    moda: float
    maximo: float

    @property
    def media(self) -> float:
        return (self.minimo + self.moda + self.maximo) / 3

    def sortear(self, rng: np.random.Generator, tamano: int | tuple[int, ...]) -> NDArray[np.float64]:
        """Por la inversa de la función de distribución: solo raíz cuadrada (exacta en IEEE 754)."""
        u = rng.random(tamano)
        a, c, b = self.minimo, self.moda, self.maximo
        corte = (c - a) / (b - a)
        izquierda = a + np.sqrt(u * (b - a) * (c - a))
        derecha = b - np.sqrt((1 - u) * (b - a) * (b - c))
        return np.where(u < corte, izquierda, derecha)


@dataclass(frozen=True)
class Variabilidad:
    """Supuestos de la simulación: factores de tiempo de viaje y minutos de atención."""

    dia: Triangular = Triangular(0.9, 1.0, 1.2)
    tramo: Triangular = Triangular(0.8, 1.0, 1.5)
    atencion_min: Triangular = Triangular(5.0, 6.0, 10.0)


VARIABILIDAD = Variabilidad()


@dataclass(frozen=True)
class Parada:
    """Una parada del plan y lo que pasó con ella en los días simulados."""

    cliente: int
    camion: int
    orden: int
    inicio_plan_min: float
    cierra_min: int
    p_tarde: float
    atraso_p90_min: float  # el atraso (después del cierre) que se pasa uno de cada diez días; 0 si no


@dataclass(frozen=True)
class Resultado:
    """Un plan simulado ``dias`` veces contra las ventanas originales."""

    nombre: str
    holgura_min: int
    dias: int
    paradas: tuple[Parada, ...]
    tardias_por_dia: NDArray[np.int_]
    p_vuelve_tarde: float  # algún camión vuelve después del fin de la jornada

    @property
    def tardias_media(self) -> float:
        return float(self.tardias_por_dia.mean())

    @property
    def p_alguna_tarde(self) -> float:
        return float((self.tardias_por_dia > 0).mean())

    def tardias_cuantil(self, q: float) -> int:
        """Cuantil de entregas tarde por día (método «inverted_cdf»: siempre un valor observado)."""
        return int(np.quantile(self.tardias_por_dia, q, method="inverted_cdf"))


def simular(
    plan: Plan,
    escenario: Escenario,
    matrices: Matrices,
    *,
    holgura_min: int = 0,
    dias: int = DIAS_SIMULADOS,
    semilla: int,
    variabilidad: Variabilidad = VARIABILIDAD,
) -> Resultado:
    """Simula ``dias`` días del plan (sus rutas y horas de salida) con tiempos variables y cuenta
    las entregas tarde contra las ventanas de ``escenario`` (las que pidió cada cliente)."""
    rng = np.random.default_rng(semilla)
    factor_dia = variabilidad.dia.sortear(rng, dias)
    tardias = np.zeros(dias, dtype=np.int_)
    vuelve_tarde = np.zeros(dias, dtype=np.bool_)
    paradas: list[Parada] = []
    for ruta in plan.rutas:
        reloj = np.full(dias, ruta.salida_min)
        actual = 0
        tramos = variabilidad.tramo.sortear(rng, (len(ruta.paradas) + 1, dias))
        atencion = variabilidad.atencion_min.sortear(rng, (len(ruta.paradas), dias))
        for orden, (cliente, inicio_plan) in enumerate(zip(ruta.paradas, ruta.llegadas_min, strict=True)):
            reloj = reloj + float(matrices.tiempo[actual, cliente]) * tramos[orden] * factor_dia
            abre, cierra = escenario.ventanas[cliente - 1]
            reloj = np.maximum(reloj, float(abre))
            atraso = reloj - cierra
            tarde = atraso > _TOLERANCIA_MIN
            tardias += tarde
            paradas.append(
                Parada(
                    cliente=cliente,
                    camion=ruta.camion,
                    orden=orden + 1,
                    inicio_plan_min=round(inicio_plan, 1),
                    cierra_min=cierra,
                    p_tarde=round(float(tarde.mean()), 4),
                    atraso_p90_min=round(max(0.0, float(np.quantile(atraso, 0.9, method="inverted_cdf"))), 1),
                )
            )
            reloj = reloj + atencion[orden]
            actual = cliente
        reloj = reloj + float(matrices.tiempo[actual, 0]) * tramos[-1] * factor_dia
        vuelve_tarde |= reloj > escenario.jornada_min + _TOLERANCIA_MIN
    return Resultado(
        nombre=plan.nombre,
        holgura_min=holgura_min,
        dias=dias,
        paradas=tuple(paradas),
        tardias_por_dia=tardias,
        p_vuelve_tarde=round(float(vuelve_tarde.mean()), 4),
    )


def con_holgura(escenario: Escenario, holgura_min: int) -> Escenario:
    """El mismo día con cada ventana cerrada ``holgura_min`` antes (sin cerrar antes de que abra)."""
    return replace(
        escenario,
        ventanas=tuple((abre, max(abre, cierra - holgura_min)) for abre, cierra in escenario.ventanas),
    )


def histograma(valores: Sequence[int] | NDArray[np.int_]) -> list[int]:
    """Cuántos días tuvieron 0, 1, 2… entregas tarde (hasta el máximo observado)."""
    arreglo = np.asarray(valores, dtype=np.int_)
    return [int(c) for c in np.bincount(arreglo)] if arreglo.size else []
