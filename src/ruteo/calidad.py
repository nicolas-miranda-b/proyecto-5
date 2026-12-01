"""Qué tan bueno es el plan: heurísticas clásicas, OR-Tools y una cota inferior.

El ahorro del README se mide contra el plan de hoy, que es fácil de superar. Esta comparación
responde otra pregunta: **¿cuánto le falta al plan optimizado para el óptimo?** Para eso:

* se arma el mismo día con las heurísticas de :mod:`ruteo.heuristicas` (vecino más cercano con
  capacidad, ahorros de Clarke y Wright, la misma con búsqueda local, e inserción con ventanas);
* se mide cada plan con la misma función que los demás (:func:`ruteo.planes.evaluar`, con
  ventanas) y con el mismo costo en Bs (:func:`ruteo.costos.costo_plan`);
* se calcula una **cota inferior** del tiempo de manejo (:func:`cota_inferior`): ningún plan que
  respete la capacidad maneja menos, tenga o no ventanas. La distancia de cada plan a la cota es lo
  más que podría estar por encima del óptimo.

**Cota.** Relajación lineal de la formulación de dos índices del CVRP (Laporte y Nobert, 1983):
una variable por par de paradas, ``x_ij`` entre 0 y 1 (entre 0 y 2 si una es el depósito: un
camión puede ir y volver a un solo cliente), grado 2 en cada cliente y, para conjuntos ``S`` de
clientes, el corte de capacidad ``x(δ(S)) ≥ 2⌈q(S)/Q⌉``: al conjunto entran y salen al menos los
camiones que hacen falta para llevar sus cajas. Hay demasiados conjuntos para escribirlos todos, así
que se agregan por rondas los que la solución del momento viola (separación heurística: las
componentes conexas de la solución y, desde cada cliente, el conjunto que crece sumando al vecino
más unido). Cada ronda da una cota válida; con más cortes, más alta. Se resuelve con GLOP, el
simplex de OR-Tools (ya es dependencia del repo).

El costo de cada par es el tiempo de manejo en segundos **redondeado hacia abajo**, el menor de los
dos sentidos: así, el tiempo medido de cualquier plan es mayor o igual que el de la cota.

**Determinismo.** Las soluciones del simplex se redondean a seis decimales antes de buscar cortes,
los candidatos se ordenan por la violación y por sus clientes, y la cota se publica con un decimal.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from ortools.linear_solver import pywraplp

from ruteo.costos import costo_plan, entregas
from ruteo.escenario import Escenario, Matrices
from ruteo.heuristicas import (
    ahorros,
    insercion_con_ventanas,
    mejora_local,
    segundos,
    vecino_con_capacidad,
)
from ruteo.planes import Plan, evaluar

#: Rondas de cortes como máximo, y cortes nuevos por ronda.
RONDAS_CORTES = 60
CORTES_POR_RONDA = 50

#: Tolerancia para declarar violado un corte (en unidades de ``x``).
_VIOLACION_MIN = 1e-4


@dataclass(frozen=True)
class Cota:
    """Cota inferior del tiempo de manejo de un día, en minutos."""

    manejo_min: float
    cortes: int
    rondas: int
    completa: bool  # la separación ya no encontró cortes violados
    camiones_minimos: int


def costos_abajo(matrices: Matrices) -> list[list[int]]:
    """Segundos de manejo entre cada par, redondeados hacia abajo y el menor de los dos sentidos:
    nunca más que lo que un plan maneja de verdad."""
    n = matrices.tiempo.shape[0]
    return [
        [
            0 if i == j else math.floor(min(float(matrices.tiempo[i, j]), float(matrices.tiempo[j, i])) * 60)
            for j in range(n)
        ]
        for i in range(n)
    ]


def cota_inferior(
    escenario: Escenario,
    matrices: Matrices,
    *,
    rondas: int = RONDAS_CORTES,
    cortes_por_ronda: int = CORTES_POR_RONDA,
) -> Cota:
    """Relajación lineal con cortes de capacidad (ver el módulo). Vale para todo plan que no pase
    la capacidad de ningún camión, use los camiones que use y con o sin ventanas."""
    n, capacidad = escenario.n, escenario.capacidad
    cajas = [0, *escenario.cajas]
    costo = costos_abajo(matrices)
    minimos = math.ceil(escenario.cajas_totales / capacidad)
    solver = pywraplp.Solver.CreateSolver("GLOP")
    if solver is None:  # pragma: no cover - GLOP viene con OR-Tools
        raise RuntimeError("OR-Tools no trae GLOP.")
    x: dict[tuple[int, int], pywraplp.Variable] = {}
    for i in range(n + 1):
        for j in range(i + 1, n + 1):
            x[i, j] = solver.NumVar(0.0, 2.0 if i == 0 else 1.0, f"x_{i}_{j}")

    def arista(i: int, j: int) -> pywraplp.Variable:
        return x[min(i, j), max(i, j)]

    for i in range(1, n + 1):
        solver.Add(sum(arista(i, j) for j in range(n + 1) if j != i) == 2)
    solver.Add(sum(x[0, j] for j in range(1, n + 1)) >= 2 * minimos)
    solver.Minimize(sum(costo[i][j] * v for (i, j), v in x.items()))

    agregados: set[frozenset[int]] = set()
    valor, ronda, completa = 0.0, 0, False
    for ronda in range(1, rondas + 1):  # noqa: B007 - se informa cuántas rondas hizo
        if solver.Solve() != pywraplp.Solver.OPTIMAL:  # pragma: no cover - el LP siempre es factible
            raise RuntimeError("El simplex no encontró el óptimo de la relajación.")
        valor = solver.Objective().Value()
        solucion = {k: round(v.solution_value(), 6) for k, v in x.items()}
        violados = _separar(solucion, cajas, capacidad, n, agregados)
        if not violados:
            completa = True
            break
        for conjunto in violados[:cortes_por_ronda]:
            agregados.add(conjunto)
            pedidos = 2 * math.ceil(sum(cajas[c] for c in conjunto) / capacidad)
            solver.Add(
                sum(arista(i, j) for i in sorted(conjunto) for j in range(n + 1) if j not in conjunto)
                >= pedidos
            )
    return Cota(
        manejo_min=round(valor / 60, 1),
        cortes=len(agregados),
        rondas=ronda,
        completa=completa,
        camiones_minimos=minimos,
    )


def _candidatos(x: dict[tuple[int, int], float], n: int) -> list[frozenset[int]]:
    """Conjuntos donde buscar cortes: las componentes conexas de la solución (sin el depósito) y,
    desde cada cliente, el conjunto que crece sumando al vecino más unido a él."""
    vecinos: dict[int, dict[int, float]] = {i: {} for i in range(1, n + 1)}
    for (i, j), v in x.items():
        if i > 0 and v > 0:
            vecinos[i][j] = v
            vecinos[j][i] = v
    candidatos: list[frozenset[int]] = []
    vistos: set[int] = set()
    for inicio in range(1, n + 1):
        if inicio in vistos:
            continue
        componente: set[int] = set()
        pila = [inicio]
        while pila:
            nodo = pila.pop()
            if nodo not in componente:
                componente.add(nodo)
                pila.extend(sorted(vecinos[nodo]))
        vistos |= componente
        candidatos.append(frozenset(componente))
    for inicio in range(1, n + 1):
        creciente = {inicio}
        union = dict(vecinos[inicio])
        for _ in range(n // 2):
            externos = [(peso, -c) for c, peso in union.items() if c not in creciente]
            if not externos:
                break
            siguiente = -max(externos)[1]  # empate de peso: el de menor índice
            creciente.add(siguiente)
            for c, peso in vecinos[siguiente].items():
                union[c] = union.get(c, 0.0) + peso
            candidatos.append(frozenset(creciente))
    return candidatos


def _separar(
    x: dict[tuple[int, int], float],
    cajas: Sequence[int],
    capacidad: int,
    n: int,
    agregados: set[frozenset[int]],
) -> list[frozenset[int]]:
    """Conjuntos de clientes cuyo corte de capacidad viola ``x``, del más violado al menos."""
    violados: dict[frozenset[int], float] = {}
    for conjunto in _candidatos(x, n):
        if conjunto in agregados or conjunto in violados:
            continue
        corte = sum(v for (i, j), v in x.items() if (i in conjunto) != (j in conjunto))
        pedido = 2 * math.ceil(sum(cajas[c] for c in conjunto) / capacidad)
        if corte < pedido - _VIOLACION_MIN:
            violados[conjunto] = round(pedido - corte, 6)
    return sorted(violados, key=lambda s: (-violados[s], len(s), sorted(s)))


@dataclass(frozen=True)
class Metodo:
    """Un plan del día normal armado con un método, medido con ventanas y valorizado en Bs."""

    clave: str
    nombre: str
    mira_capacidad: bool
    mira_ventanas: bool
    plan: Plan
    costo_bs: int
    a_tiempo: int
    pedidos: int

    @property
    def manejo_min(self) -> float:
        return self.plan.manejo_horas * 60


def _metodo(
    clave: str,
    nombre: str,
    rutas: Sequence[Sequence[int]],
    escenario: Escenario,
    matrices: Matrices,
    *,
    capacidad: bool,
    ventanas: bool,
) -> Metodo:
    plan = evaluar(escenario, matrices, rutas, nombre, con_ventanas=True)
    costo = costo_plan(plan, escenario.camiones)
    e = entregas(plan, escenario)
    return Metodo(
        clave=clave,
        nombre=nombre,
        mira_capacidad=capacidad,
        mira_ventanas=ventanas,
        plan=plan,
        costo_bs=round(costo.diesel_bs) + round(costo.tripulacion_bs) + round(costo.alquiler_bs),
        a_tiempo=e.a_tiempo,
        pedidos=e.pedidos,
    )


def comparar_metodos(
    escenario: Escenario, matrices: Matrices, manual: Plan, cvrp: Plan, cvrptw: Plan | None
) -> list[Metodo]:
    """Los planes del día normal, del más simple al recomendado. ``manual``, ``cvrp`` y ``cvrptw``
    son los planes que ya resolvió ``build`` (no se vuelven a resolver)."""
    costos = segundos(matrices)
    clarke = ahorros(escenario, costos)

    def rutas(plan: Plan) -> list[list[int]]:
        return [list(r.paradas) for r in plan.rutas]

    metodos = [
        _metodo(
            "zonas",
            "Zonas fijas (el plan de hoy)",
            rutas(manual),
            escenario,
            matrices,
            capacidad=False,
            ventanas=False,
        ),
        _metodo(
            "vecino",
            "Vecino más cercano con capacidad",
            vecino_con_capacidad(escenario, costos),
            escenario,
            matrices,
            capacidad=True,
            ventanas=False,
        ),
        _metodo(
            "ahorros",
            "Ahorros (Clarke y Wright)",
            clarke,
            escenario,
            matrices,
            capacidad=True,
            ventanas=False,
        ),
        _metodo(
            "ahorros_local",
            "Ahorros + búsqueda local",
            mejora_local(escenario, costos, clarke),
            escenario,
            matrices,
            capacidad=True,
            ventanas=False,
        ),
        _metodo(
            "insercion",
            "Inserción con ventanas (Solomon)",
            insercion_con_ventanas(escenario, costos),
            escenario,
            matrices,
            capacidad=True,
            ventanas=True,
        ),
        _metodo(
            "cvrp",
            "OR-Tools sin ventanas (CVRP)",
            rutas(cvrp),
            escenario,
            matrices,
            capacidad=True,
            ventanas=False,
        ),
    ]
    if cvrptw is not None:
        metodos.append(
            _metodo(
                "cvrptw",
                "OR-Tools con ventanas (CVRPTW)",
                rutas(cvrptw),
                escenario,
                matrices,
                capacidad=True,
                ventanas=True,
            )
        )
    return metodos
