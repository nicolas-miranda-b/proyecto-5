"""Costo diario de un plan, en bolivianos, y entregas a tiempo.

**Costo del día** = diésel + horas de chofer y ayudante + alquiler de camiones, con los supuestos
de :mod:`ruteo.config`:

* diésel: ``km × 18 l/100 km × Bs 20,57`` por litro;
* chofer y ayudante: Bs 25 y Bs 18 la hora (supuesto), por el tiempo de reparto de cada camión,
  desde que sale del depósito por primera vez hasta que vuelve por última vez (manejo, atención,
  esperas y recargas). La parte que pasa del fin de la jornada (16:00) son **horas extra** y se
  paga con recargo (doble, supuesto);
* alquiler: Bs 600 por camión y día (supuesto), por cada camión que sale por encima de la flota
  propia.

**Entregas a tiempo**: pedidos atendidos hoy dentro de la ventana que pidió el cliente, sobre los
pedidos del día. Un pedido fuera del plan, o que no entra en un camión sobrecargado, no se entrega:
el camión sale con lo que le entra, en el orden de su ruta, y lo que no entró queda en el depósito.
"""

from __future__ import annotations

from dataclasses import dataclass

from ruteo.config import (
    ALQUILER_CAMION_DIA_BS,
    CONSUMO_REPARTO_L100,
    COSTO_HORA_AYUDANTE_BS,
    COSTO_HORA_CHOFER_BS,
    PRECIO_DIESEL_BS,
    RECARGO_HORA_EXTRA,
)
from ruteo.escenario import Escenario
from ruteo.planes import Plan

#: Tolerancia en minutos para comparar horas (errores de redondeo en coma flotante).
_TOLERANCIA_MIN = 1e-6


@dataclass(frozen=True)
class Precios:
    """Los precios con que se valoriza un plan. Por defecto, los supuestos de ``config``."""

    diesel_bs_litro: float = PRECIO_DIESEL_BS
    consumo_l100: float = CONSUMO_REPARTO_L100
    hora_tripulacion_bs: float = COSTO_HORA_CHOFER_BS + COSTO_HORA_AYUDANTE_BS
    recargo_hora_extra: float = RECARGO_HORA_EXTRA
    alquiler_camion_bs: float = ALQUILER_CAMION_DIA_BS


PRECIOS = Precios()


@dataclass(frozen=True)
class Costo:
    """Lo que cuesta un plan en un día. Las horas son las que se pagan a la tripulación."""

    km: float
    litros: float
    diesel_bs: float
    horas_tripulacion: float
    horas_extra: float
    tripulacion_bs: float
    camiones_alquilados: int
    alquiler_bs: float

    @property
    def total_bs(self) -> float:
        return self.diesel_bs + self.tripulacion_bs + self.alquiler_bs

    def mas(self, otro: Costo) -> Costo:
        """La suma de dos costos (por ejemplo, el plan de hoy y el de los postergados mañana)."""
        return Costo(
            km=self.km + otro.km,
            litros=self.litros + otro.litros,
            diesel_bs=self.diesel_bs + otro.diesel_bs,
            horas_tripulacion=self.horas_tripulacion + otro.horas_tripulacion,
            horas_extra=self.horas_extra + otro.horas_extra,
            tripulacion_bs=self.tripulacion_bs + otro.tripulacion_bs,
            camiones_alquilados=max(self.camiones_alquilados, otro.camiones_alquilados),
            alquiler_bs=self.alquiler_bs + otro.alquiler_bs,
        )


def horas_de_reparto(plan: Plan) -> tuple[float, float]:
    """Horas que se pagan a la tripulación y, de ellas, las que pasan del fin de la jornada."""
    pagadas = extra = 0.0
    for camion, (sale, vuelve) in plan.jornadas().items():
        jornada = next(r.jornada_min for r in plan.rutas if r.camion == camion)
        pagadas += (vuelve - sale) / 60
        pasadas = vuelve - max(sale, jornada)
        if pasadas > _TOLERANCIA_MIN:
            extra += pasadas / 60
    return pagadas, extra


def costo_plan(plan: Plan, camiones_propios: int, precios: Precios = PRECIOS) -> Costo:
    """Costo del día de ``plan``. Los camiones que salen por encima de ``camiones_propios`` se
    alquilan."""
    litros = plan.km * precios.consumo_l100 / 100
    pagadas, extra = horas_de_reparto(plan)
    tripulacion = (pagadas - extra) * precios.hora_tripulacion_bs
    tripulacion += extra * precios.hora_tripulacion_bs * precios.recargo_hora_extra
    alquilados = max(0, plan.camiones - camiones_propios)
    return Costo(
        km=plan.km,
        litros=litros,
        diesel_bs=litros * precios.diesel_bs_litro,
        horas_tripulacion=pagadas,
        horas_extra=extra,
        tripulacion_bs=tripulacion,
        camiones_alquilados=alquilados,
        alquiler_bs=alquilados * precios.alquiler_camion_bs,
    )


@dataclass(frozen=True)
class Entregas:
    """Qué pasa con los pedidos del día en un plan."""

    pedidos: int
    entregados: int
    a_tiempo: int
    fuera: int
    sin_lugar: int

    @property
    def tarde(self) -> int:
        """Entregados hoy, pero fuera de la ventana del cliente."""
        return self.entregados - self.a_tiempo

    @property
    def no_entregados(self) -> int:
        return self.fuera + self.sin_lugar

    @property
    def a_tiempo_pct(self) -> float:
        return 100 * self.a_tiempo / self.pedidos if self.pedidos else 0.0


def entregas(plan: Plan, escenario: Escenario) -> Entregas:
    """Pedidos entregados y a tiempo, contra las ventanas de ``escenario``.

    Cada vuelta sale con los pedidos de su ruta en orden mientras entren en el camión; desde el
    primero que no entra, el resto de esa vuelta no se entrega (``sin_lugar``). Un pedido está a
    tiempo si su atención empieza dentro de la ventana del cliente: ni antes de que abra ni después
    de que cierre. Así, un plan resuelto con ventanas más anchas se mide contra las que pidió el
    cliente.
    """
    entregados = a_tiempo = sin_lugar = 0
    for ruta in plan.rutas:
        carga, lleno = 0, False
        for parada, inicio in zip(ruta.paradas, ruta.llegadas_min, strict=True):
            carga += escenario.cajas[parada - 1]
            lleno = lleno or carga > ruta.capacidad
            if lleno:
                sin_lugar += 1
                continue
            entregados += 1
            abre, cierra = escenario.ventanas[parada - 1]
            if abre - _TOLERANCIA_MIN <= inicio <= cierra + _TOLERANCIA_MIN:
                a_tiempo += 1
    return Entregas(
        pedidos=escenario.n,
        entregados=entregados,
        a_tiempo=a_tiempo,
        fuera=len(plan.fuera),
        sin_lugar=sin_lugar,
    )
