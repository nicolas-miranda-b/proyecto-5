"""Días en que la flota no alcanza: demanda alta, el escenario sin solución y cómo se recupera.

Tres días con la misma flota (6 camiones de 90 cajas), medidos con las mismas reglas: costo en Bs
(:mod:`ruteo.costos`), entregas a tiempo, km y horas.

* **normal**: el día publicado, 64 pedidos, con la regla de hoy: una vuelta por camión;
* **demanda alta**: 100 pedidos (unas 1,6 veces), simulados con la misma semilla. No entran en una
  vuelta, así que cada camión puede volver a cargar: el plan manual vuelve al depósito cuando se le
  acaba la carga (:func:`~ruteo.planes.plan_antes_con_recarga`) y el optimizado planea hasta dos
  vueltas por camión dentro de la jornada;
* **sin solución**: el mismo día de demanda alta con la regla de hoy, una vuelta por camión. Se
  explica con una cuenta: más cajas que las que lleva toda la flota. El optimizado, con
  disyunciones, entrega todo lo que entra y dice qué pedidos quedan fuera y por qué
  (:func:`~ruteo.planes.causa_fuera`).

Para el día sin solución se comparan cuatro salidas, cada una con su costo en Bs, km y entregas a
tiempo: alquilar los camiones que falten, una segunda vuelta de la flota propia, pasar al día
siguiente los pedidos que no entran y ensanchar las ventanas de los clientes. Se recomienda la más
barata que **cumple**: entrega hoy todos los pedidos, cada uno dentro de la ventana que pidió el
cliente, sin pasar la capacidad de ningún camión y sin horas extra.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from ruteo.config import CLIENTES_DEMANDA_ALTA, RECARGA_MIN
from ruteo.costos import PRECIOS, Costo, Entregas, Precios, costo_plan, entregas
from ruteo.escenario import Escenario, Matrices, calcular_matrices, recortar, simular_escenario
from ruteo.planes import (
    CuentaCapacidad,
    Plan,
    causa_fuera,
    cuenta_capacidad,
    plan_antes,
    plan_antes_con_recarga,
    plan_despues,
    rutas_antes,
)
from ruteo.red import Red

#: Soluciones de la búsqueda local en los días de 100 pedidos. Menos que las 5.000 del día normal
#: para que ``make reproducir`` siga en un par de minutos; la convergencia está en
#: ``docs/metodo.md`` (seguir hasta 5.000 no cambia cuántos pedidos quedan fuera ni la recomendación).
LIMITE_SOLUCIONES_DEMANDA = 1000

#: Las salidas que se comparan, en este orden.
OPCIONES = ("alquiler", "segunda_vuelta", "postergar", "ventanas")


@dataclass(frozen=True)
class Medicion:
    """Un plan, el escenario contra el que se mide y lo que cuesta."""

    plan: Plan
    escenario: Escenario
    camiones_propios: int
    costo: Costo
    entregas: Entregas

    @property
    def completo(self) -> bool:
        """Entrega hoy todos los pedidos sin pasar la capacidad de ningún camión."""
        return self.plan.cajas_de_mas == 0 and self.entregas.no_entregados == 0

    @property
    def costo_bs(self) -> int:
        """El costo que se publica: la suma del diésel, la tripulación y el alquiler ya redondeados
        al boliviano, para que cuadre con sus partes en todas las tablas."""
        c = self.costo
        return round(c.diesel_bs) + round(c.tripulacion_bs) + round(c.alquiler_bs)

    def con_precios(self, precios: Precios) -> Medicion:
        return medir(self.plan, self.escenario, self.camiones_propios, precios)


def medir(plan: Plan, escenario: Escenario, camiones_propios: int, precios: Precios = PRECIOS) -> Medicion:
    return Medicion(
        plan,
        escenario,
        camiones_propios,
        costo_plan(plan, camiones_propios, precios),
        entregas(plan, escenario),
    )


@dataclass(frozen=True)
class Dia:
    """Un día de reparto con su regla de vueltas, el plan manual y el optimizado."""

    clave: str
    nombre: str
    regla: str
    escenario: Escenario
    vueltas_max: int
    cuenta: CuentaCapacidad
    manual: Medicion
    optimizado: Medicion
    causas: dict[int, str] = field(default_factory=dict)
    cajas_de_mas_zonas: int = 0


def cajas_de_mas_zonas(escenario: Escenario, matrices: Matrices) -> int:
    """Cajas de las zonas fijas que no entran en una vuelta de su camión: la sobrecarga con que el
    plan manual sale del depósito (o las que lo obligan a volver a cargar)."""
    zonas = rutas_antes(escenario, matrices)
    return sum(max(0, sum(escenario.cajas[p - 1] for p in z) - escenario.capacidad) for z in zonas)


@dataclass(frozen=True)
class Opcion:
    """Una salida para el día sin solución: el plan de hoy y, si posterga pedidos, el de mañana."""

    clave: str
    nombre: str
    hoy: Medicion
    manana: Medicion | None
    factible: bool
    nota: str
    detalle: dict[str, Any] = field(default_factory=dict)

    @property
    def costo(self) -> Costo:
        return self.hoy.costo if self.manana is None else self.hoy.costo.mas(self.manana.costo)

    @property
    def costo_bs(self) -> int:
        """El costo que se publica: el de hoy más el de mañana, cada uno como en :class:`Medicion`."""
        return self.hoy.costo_bs + (0 if self.manana is None else self.manana.costo_bs)

    @property
    def cumple(self) -> bool:
        """Entrega hoy todo, a tiempo y sin horas extra (ver el módulo)."""
        e = self.hoy.entregas
        return (
            self.factible
            and self.manana is None
            and e.a_tiempo == e.pedidos
            and self.hoy.plan.cajas_de_mas == 0
            and self.costo.horas_extra == 0
        )

    def con_precios(self, precios: Precios) -> Opcion:
        manana = None if self.manana is None else self.manana.con_precios(precios)
        return replace(self, hoy=self.hoy.con_precios(precios), manana=manana)


@dataclass(frozen=True)
class Demanda:
    """Los tres días, las salidas del día sin solución y la recomendada."""

    dias: tuple[Dia, ...]
    opciones: tuple[Opcion, ...]
    recomendada: str | None
    limite_soluciones: int
    holgura_dia_normal: int

    def dia(self, clave: str) -> Dia:
        return next(d for d in self.dias if d.clave == clave)

    def opcion(self, clave: str) -> Opcion:
        return next(o for o in self.opciones if o.clave == clave)


def dia_normal(escenario: Escenario, manual: Plan, optimizado: Plan) -> Dia:
    """El día publicado: los planes ya resueltos, medidos con ventanas."""
    return Dia(
        clave="normal",
        nombre=f"Normal ({escenario.n} pedidos)",
        regla="una vuelta por camión",
        escenario=escenario,
        vueltas_max=1,
        cuenta=cuenta_capacidad(escenario),
        manual=medir(manual, escenario, escenario.camiones),
        optimizado=medir(optimizado, escenario, escenario.camiones),
        cajas_de_mas_zonas=manual.cajas_de_mas,
    )


def _hora(minutos: float) -> str:
    m = round(minutos) + 8 * 60
    return f"{m // 60:02d}:{m % 60:02d}"


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def recomendar(opciones: Sequence[Opcion]) -> str | None:
    """La más barata que cumple; si ninguna cumple, la más barata factible; si no, ninguna.

    Se compara el costo que se publica (:attr:`Opcion.costo_bs`); los empates se resuelven por el
    orden de :data:`OPCIONES`.
    """
    for criterio in ("cumple", "factible"):
        candidatas = [o for o in opciones if getattr(o, criterio)]
        if candidatas:
            return min(candidatas, key=lambda o: (o.costo_bs, OPCIONES.index(o.clave))).clave
    return None


def opciones_de_recuperacion(
    escenario: Escenario,
    matrices: Matrices,
    una_vuelta: Plan,
    dos_vueltas: Plan,
    *,
    holgura_dia_normal: int,
    limite_soluciones: int = LIMITE_SOLUCIONES_DEMANDA,
) -> tuple[Opcion, ...]:
    """Las cuatro salidas del día sin solución (``una_vuelta`` es su plan con disyunciones)."""
    propios = escenario.camiones
    cuenta = cuenta_capacidad(escenario)
    opciones: list[Opcion] = []

    # 1. Alquilar camiones: desde los que pide la cuenta de capacidad, hasta que entre todo.
    extra = max(1, math.ceil(cuenta.faltan_cajas / escenario.capacidad))
    while True:
        flota = replace(escenario, camiones=propios + extra)
        alquiler = plan_despues(
            flota,
            matrices,
            con_ventanas=True,
            disyunciones=True,
            limite_soluciones=limite_soluciones,
            nombre=f"con {extra} camiones de alquiler",
        )
        if not alquiler.fuera or extra >= propios:
            break
        extra += 1
    lleva = (propios + extra) * escenario.capacidad
    nota = f"Con {_plural(extra, 'camión', 'camiones')} más, la flota lleva {lleva} cajas en una vuelta."
    if extra > 1:
        nota += (
            f" Uno solo no alcanza: {propios + 1} camiones llevan {(propios + 1) * escenario.capacidad}"
            f" cajas y el día trae {escenario.cajas_totales}."
        )
    opciones.append(
        Opcion(
            "alquiler",
            f"Alquilar {_plural(extra, 'camión', 'camiones')}",
            medir(alquiler, escenario, propios),
            None,
            factible=not alquiler.fuera,
            nota=nota,
            detalle={"camiones_extra": extra},
        )
    )

    # 2. Segunda vuelta de la flota propia: el plan optimizado del día de demanda alta.
    hoy = medir(dos_vueltas, escenario, propios)
    con_dos = sorted({r.camion for r in dos_vueltas.rutas if r.vuelta > 1})
    ultimo = max((r.vuelve_min for r in dos_vueltas.rutas), default=0.0)
    opciones.append(
        Opcion(
            "segunda_vuelta",
            "Segunda vuelta de la flota propia",
            hoy,
            None,
            factible=not dos_vueltas.fuera and not any(r.fuera_de_jornada for r in dos_vueltas.rutas),
            nota=(
                f"{len(con_dos)} de {dos_vueltas.camiones} camiones"
                f" {'vuelve a cargar y sale' if len(con_dos) == 1 else 'vuelven a cargar y salen'} otra vez;"
                f" el último vuelve a las {_hora(ultimo)}."
            ),
            detalle={"camiones_con_segunda_vuelta": len(con_dos), "ultima_vuelta": _hora(ultimo)},
        )
    )

    # 3. Pasar al día siguiente lo que no entra en una vuelta (los pedidos que dejó el solver).
    postergados = sorted(una_vuelta.fuera)
    sub, sub_m = recortar(escenario, matrices, postergados)
    manana = plan_despues(
        sub,
        sub_m,
        con_ventanas=True,
        disyunciones=True,
        limite_soluciones=limite_soluciones,
        nombre="los postergados, al día siguiente",
    )
    cajas_post = sum(escenario.cajas[c - 1] for c in postergados)
    opciones.append(
        Opcion(
            "postergar",
            f"Pasar {_plural(len(postergados), 'pedido', 'pedidos')} al día siguiente",
            medir(una_vuelta, escenario, propios),
            medir(manana, sub, propios),
            factible=una_vuelta.cajas_de_mas == 0 and not manana.fuera,
            nota=(
                f"Los postergados ({_plural(len(postergados), 'pedido', 'pedidos')}) suman {cajas_post}"
                f" cajas y se entregan al día siguiente"
                f" en rutas propias ({_plural(manana.camiones, 'camión', 'camiones')}): una"
                f" cota alta del costo, porque mañana podrían compartir ruta. Pero un día normal deja"
                f" {holgura_dia_normal} cajas libres: si mañana es normal, tampoco entran sin otra vuelta."
            ),
            detalle={
                "postergados": [
                    {
                        "cliente": c,
                        "cajas": escenario.cajas[c - 1],
                        "ventana_min": list(escenario.ventanas[c - 1]),
                    }
                    for c in postergados
                ],
                "cajas_postergadas": cajas_post,
            },
        )
    )

    # 4. Ensanchar las ventanas: se abren todas las que no son de jornada completa, el máximo posible.
    restringidas = sum(1 for v in escenario.ventanas if v != (0, escenario.jornada_min))
    abiertas = replace(escenario, ventanas=tuple((0, escenario.jornada_min) for _ in escenario.ventanas))
    ancho = plan_despues(
        abiertas,
        matrices,
        con_ventanas=True,
        disyunciones=True,
        limite_soluciones=limite_soluciones,
        nombre="con todas las ventanas abiertas",
    )
    causas = {c: causa_fuera(abiertas, matrices, ancho, c) for c in ancho.fuera}
    cajas_fuera = sum(escenario.cajas[c - 1] for c in ancho.fuera)
    if ancho.fuera:
        nota = (
            f"Aun con las {restringidas} ventanas restringidas abiertas de 08:00 a 16:00 quedan fuera"
            f" {_plural(len(ancho.fuera), 'pedido', 'pedidos')} ({cajas_fuera} cajas),"
            f" {'todos ' if len(ancho.fuera) > 1 else ''}por capacidad: el faltante es de"
            " cajas, y abrir ventanas no agrega lugar en los camiones."
            if all(c == "capacidad" for c in causas.values())
            else f"Aun con las {restringidas} ventanas abiertas quedan fuera {len(ancho.fuera)} pedidos."
        )
    else:
        nota = f"Con las {restringidas} ventanas restringidas abiertas de 08:00 a 16:00 entra todo."
    opciones.append(
        Opcion(
            "ventanas",
            "Ensanchar las ventanas de los clientes",
            medir(ancho, escenario, propios),
            None,
            factible=not ancho.fuera,
            nota=nota,
            detalle={
                "ventanas_abiertas": restringidas,
                "fuera": len(ancho.fuera),
                "cajas_fuera": cajas_fuera,
                "causas": dict(sorted((str(c), causa) for c, causa in causas.items())),
            },
        )
    )
    return tuple(opciones)


def correr_demanda(
    grafo: Red,
    normal: Dia,
    *,
    semilla: int,
    clientes: int = CLIENTES_DEMANDA_ALTA,
    limite_soluciones: int = LIMITE_SOLUCIONES_DEMANDA,
    recarga_min: float = RECARGA_MIN,
) -> Demanda:
    """Simula el día de demanda alta con la misma semilla y la flota del día normal, y lo resuelve
    con dos vueltas y con una (sin solución), más las salidas de recuperación."""
    base = normal.escenario
    alta = simular_escenario(
        grafo,
        semilla,
        clientes=clientes,
        camiones=base.camiones,
        capacidad=base.capacidad,
        servicio_min=base.servicio_min,
        jornada_min=base.jornada_min,
    )
    matrices = calcular_matrices(grafo, alta.paradas)
    propios = alta.camiones
    zonas = cajas_de_mas_zonas(alta, matrices)
    dos_vueltas = plan_despues(
        alta,
        matrices,
        con_ventanas=True,
        disyunciones=True,
        recargas=1,
        recarga_min=recarga_min,
        limite_soluciones=limite_soluciones,
        nombre="después (CVRP con ventanas, hasta 2 vueltas)",
    )
    demanda_alta = Dia(
        clave="demanda_alta",
        nombre=f"Demanda alta ({alta.n} pedidos)",
        regla="hasta dos vueltas por camión",
        escenario=alta,
        vueltas_max=2,
        cuenta=cuenta_capacidad(alta, vueltas=2),
        manual=medir(plan_antes_con_recarga(alta, matrices, recarga_min=recarga_min), alta, propios),
        optimizado=medir(dos_vueltas, alta, propios),
        cajas_de_mas_zonas=zonas,
    )
    una_vuelta = plan_despues(
        alta,
        matrices,
        con_ventanas=True,
        disyunciones=True,
        limite_soluciones=limite_soluciones,
        nombre="después (CVRP con ventanas y disyunciones)",
    )
    sin_solucion = Dia(
        clave="sin_solucion",
        nombre=f"Sin solución ({alta.n} pedidos, una vuelta)",
        regla="una vuelta por camión",
        escenario=alta,
        vueltas_max=1,
        cuenta=cuenta_capacidad(alta),
        manual=medir(plan_antes(alta, matrices, con_ventanas=True), alta, propios),
        optimizado=medir(una_vuelta, alta, propios),
        causas={c: causa_fuera(alta, matrices, una_vuelta, c) for c in una_vuelta.fuera},
        cajas_de_mas_zonas=zonas,
    )
    holgura = normal.cuenta.capacidad_flota - normal.cuenta.cajas
    opciones = (
        opciones_de_recuperacion(
            alta,
            matrices,
            una_vuelta,
            dos_vueltas,
            holgura_dia_normal=holgura,
            limite_soluciones=limite_soluciones,
        )
        if una_vuelta.fuera
        else ()
    )
    return Demanda(
        dias=(normal, demanda_alta, sin_solucion),
        opciones=opciones,
        recomendada=recomendar(opciones),
        limite_soluciones=limite_soluciones,
        holgura_dia_normal=holgura,
    )


def alquiler_de_empate(opciones: Sequence[Opcion], recomendada: str | None) -> float | None:
    """Alquiler por camión y día con el que alquilar costaría lo mismo que la recomendada.

    Por debajo de ese precio, conviene alquilar. ``None`` si alquilar es la recomendada, si no
    cumple o si no alquila nada. Puede ser negativo: ni gratis conviene.
    """
    alquiler = next((o for o in opciones if o.clave == "alquiler"), None)
    elegida = next((o for o in opciones if o.clave == recomendada), None)
    if alquiler is None or elegida is None or alquiler is elegida or not alquiler.cumple:
        return None
    camiones = alquiler.costo.camiones_alquilados
    if not camiones:
        return None
    return (elegida.costo.total_bs - (alquiler.costo.total_bs - alquiler.costo.alquiler_bs)) / camiones


#: Cambios de precio con que se pone a prueba la recomendación (no cambian los planes).
VARIANTES_PRECIOS: tuple[tuple[str, Precios], ...] = (
    ("supuestos de base", PRECIOS),
    ("diésel 25 % más caro", replace(PRECIOS, diesel_bs_litro=PRECIOS.diesel_bs_litro * 1.25)),
    ("diésel 25 % más barato", replace(PRECIOS, diesel_bs_litro=PRECIOS.diesel_bs_litro * 0.75)),
    ("tripulación al doble", replace(PRECIOS, hora_tripulacion_bs=PRECIOS.hora_tripulacion_bs * 2)),
    ("tripulación a la mitad", replace(PRECIOS, hora_tripulacion_bs=PRECIOS.hora_tripulacion_bs * 0.5)),
    ("alquiler a la mitad", replace(PRECIOS, alquiler_camion_bs=PRECIOS.alquiler_camion_bs * 0.5)),
    ("alquiler gratis", replace(PRECIOS, alquiler_camion_bs=0.0)),
)


def sensibilidad(opciones: Sequence[Opcion]) -> list[dict[str, Any]]:
    """Costo de cada salida y la recomendada con otros precios. Los planes no se vuelven a resolver:
    solo se valorizan de nuevo, así que esto mide la decisión, no las rutas."""
    filas: list[dict[str, Any]] = []
    for nombre, precios in VARIANTES_PRECIOS:
        variantes = [o.con_precios(precios) for o in opciones]
        filas.append(
            {
                "variante": nombre,
                "costo_bs": {o.clave: o.costo_bs for o in variantes},
                "recomendada": recomendar(variantes),
            }
        )
    return filas
