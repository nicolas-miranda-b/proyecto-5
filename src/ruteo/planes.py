"""Planes de reparto: el de hoy (zonas fijas) y el optimizado (CVRP con OR-Tools).

* **Antes.** La ciudad se parte en tantos sectores como camiones, por el ángulo de cada cliente
  respecto del centro, y cada chofer visita siempre al cliente más cercano en tiempo. No mira la
  capacidad: si a un sector le tocan más cajas de las que entran, el plan lo marca como sobrecarga.
* **Después.** Ruteo de vehículos con capacidad (CVRP) en OR-Tools: minimiza el tiempo en ruta
  (manejo + atención) sin pasar la capacidad de ningún camión. Opcionalmente con ventanas horarias
  por cliente (CVRPTW) y con un costo fijo por camión usado.

Para los días en que la flota no alcanza:

* **Con disyunciones** (``disyunciones=True``), cada pedido se puede dejar fuera pagando una
  penalidad mayor que cualquier ahorro de ruta: el solver entrega todo lo que entra y declara el
  resto fuera, en lugar de no devolver nada. Si la cuenta de capacidad dice que el día no entra en
  una vuelta, la búsqueda arranca de un **empaquetado** (:func:`empaquetar`): el mayor número de
  pedidos que entra en la flota, que se calcula de forma exacta. :func:`causa_fuera` dice por qué
  quedó fuera cada uno, con una regla que se puede verificar (capacidad, ventana o búsqueda).
* **Con recargas** (``recargas=1``), cada camión puede volver al depósito, cargar de nuevo y salir a
  una segunda vuelta dentro de la jornada. El plan manual tiene su equivalente:
  :func:`plan_antes_con_recarga`, en el que el chofer vuelve a cargar cuando el próximo pedido ya no
  le entra.

Los dos planes se miden con la misma función (:func:`evaluar`), así que las cifras se comparan
en igualdad de condiciones.

**Determinismo.** La búsqueda local guiada (Guided Local Search) de OR-Tools no termina sola; se
corta por cantidad de soluciones (``solution_limit``), no por tiempo. Con los mismos datos y
parámetros recorre siempre el mismo camino, así que da el mismo plan en cualquier máquina. El
límite de tiempo queda solo como red de seguridad, muy por encima de lo que tarda; si llegara a
cortar él, el plan lo dice en ``solver["corte"]``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

from ruteo.config import CENTRO, RECARGA_MIN
from ruteo.escenario import Escenario, Matrices, recortar

#: Segundos por minuto: el modelo de OR-Tools trabaja con enteros (segundos).
_ESCALA = 60

#: Soluciones que recorre la búsqueda local antes de cortar (ver ``docs/metodo.md``).
LIMITE_SOLUCIONES = 5000

#: Red de seguridad en segundos; la búsqueda corta antes por ``LIMITE_SOLUCIONES``.
LIMITE_SEGUNDOS = 900

_ESTADOS = {
    0: "sin resolver",
    1: "éxito",
    2: "éxito parcial (sin óptimo local)",
    3: "falla",
    4: "falla por tiempo",
    5: "modelo inválido",
    6: "infactible",
    7: "óptimo",
}


@dataclass(frozen=True)
class Ruta:
    """Una ruta medida. ``paradas`` son índices de cliente de 1 a n, en orden de visita."""

    camion: int
    paradas: tuple[int, ...]
    km: float
    manejo_min: float
    servicio_min: float
    espera_min: float
    carga: int
    capacidad: int
    llegadas_min: tuple[float, ...]
    tardias: tuple[int, ...]
    jornada_min: int
    salida_min: float = 0.0
    vuelta: int = 1

    @property
    def min(self) -> float:
        """Duración desde que sale del depósito hasta que vuelve: manejo, atención y espera."""
        return self.manejo_min + self.servicio_min + self.espera_min

    @property
    def sobrecarga(self) -> int:
        """Cajas por encima de la capacidad (0 si entra todo)."""
        return max(0, self.carga - self.capacidad)

    @property
    def fuera_de_jornada(self) -> bool:
        return self.vuelve_min > self.jornada_min + 1e-6

    @property
    def vuelve_min(self) -> float:
        """Hora de vuelta al depósito, en minutos desde las 08:00."""
        return self.salida_min + self.min


@dataclass(frozen=True)
class Plan:
    """Un plan de reparto: sus rutas (solo los camiones que salen) y cómo se armó.

    Con recargas, un camión puede tener varias rutas, una por vuelta (``Ruta.vuelta``).
    ``fuera`` son los clientes que el plan no entrega (solo con disyunciones).
    """

    nombre: str
    rutas: tuple[Ruta, ...]
    con_ventanas: bool
    solver: dict[str, object] = field(default_factory=dict)
    fuera: tuple[int, ...] = ()

    @property
    def km(self) -> float:
        return sum(r.km for r in self.rutas)

    @property
    def horas(self) -> float:
        return sum(r.min for r in self.rutas) / 60

    @property
    def manejo_horas(self) -> float:
        return sum(r.manejo_min for r in self.rutas) / 60

    @property
    def espera_horas(self) -> float:
        return sum(r.espera_min for r in self.rutas) / 60

    @property
    def camiones(self) -> int:
        """Camiones que salen (un camión con dos vueltas cuenta una vez)."""
        return len({r.camion for r in self.rutas})

    @property
    def vueltas(self) -> int:
        """Salidas del depósito, sumando las de todos los camiones."""
        return len(self.rutas)

    def jornadas(self) -> dict[int, tuple[float, float]]:
        """Para cada camión, la hora en que sale por primera vez y la hora en que vuelve por
        última vez (minutos desde las 08:00): el tiempo de reparto de su chofer y su ayudante."""
        jornadas: dict[int, tuple[float, float]] = {}
        for r in self.rutas:
            sale, vuelve = jornadas.get(r.camion, (math.inf, -math.inf))
            jornadas[r.camion] = (min(sale, r.salida_min), max(vuelve, r.vuelve_min))
        return jornadas

    @property
    def ruta_mas_larga_min(self) -> float:
        return max((r.min for r in self.rutas), default=0.0)

    @property
    def sobrecargadas(self) -> int:
        return sum(1 for r in self.rutas if r.sobrecarga)

    @property
    def cajas_de_mas(self) -> int:
        return sum(r.sobrecarga for r in self.rutas)

    @property
    def ventanas_incumplidas(self) -> int:
        return sum(len(r.tardias) for r in self.rutas)

    def visitas(self) -> list[int]:
        """Todas las paradas del plan, en el orden de las rutas."""
        return [p for r in self.rutas for p in r.paradas]


#: Tolerancia en minutos para declarar una llegada tardía (errores de redondeo en coma flotante).
_TOLERANCIA_MIN = 1e-6


def _recorrer(
    escenario: Escenario, matrices: Matrices, paradas: Sequence[int], salida: float, con_ventanas: bool
) -> tuple[float, float, float, list[float], list[int]]:
    """Recorre una ruta saliendo a la hora ``salida``: manejo, espera, km, inicio de cada atención
    y paradas atendidas tarde."""
    reloj, actual = salida, 0
    manejo = espera = distancia = 0.0
    llegadas: list[float] = []
    tardias: list[int] = []
    for parada in paradas:
        manejo += matrices.tiempo[actual, parada]
        distancia += matrices.distancia[actual, parada]
        reloj += matrices.tiempo[actual, parada]
        if con_ventanas:
            abre, cierra = escenario.ventanas[parada - 1]
            if reloj < abre:
                espera += abre - reloj
                reloj = float(abre)
            if reloj > cierra + _TOLERANCIA_MIN:
                tardias.append(parada)
        llegadas.append(reloj)
        reloj += escenario.servicio_min
        actual = parada
    manejo += matrices.tiempo[actual, 0]
    distancia += matrices.distancia[actual, 0]
    return float(manejo), float(espera), float(distancia), llegadas, tardias


def salida_mas_tarde(escenario: Escenario, matrices: Matrices, paradas: Sequence[int]) -> float:
    """Hora de salida más tarde que no atrasa ninguna atención: la holgura hacia adelante
    (Savelsbergh, 1992), acotada por la espera total de la ruta.

    Saliendo a la hora 0, sea ``s_k`` el inicio de la atención en la parada k, ``c_k`` el cierre de
    su ventana y ``W_k`` la espera acumulada hasta k inclusive. Salir ``d`` minutos más tarde no
    atrasa a k mientras ``d <= max(0, c_k - s_k) + W_k``: una parada ya tardía no empeora, y una a
    tiempo sigue a tiempo. Más allá de la espera total no se gana nada (solo se corre la vuelta).
    """
    _, _, _, inicios, _ = _recorrer(escenario, matrices, paradas, 0.0, con_ventanas=True)
    reloj, actual, acumulada, tope = 0.0, 0, 0.0, math.inf
    for parada, inicio in zip(paradas, inicios, strict=True):
        reloj += matrices.tiempo[actual, parada]
        acumulada += inicio - reloj  # espera en esta parada
        cierra = escenario.ventanas[parada - 1][1]
        tope = min(tope, max(0.0, cierra - inicio) + acumulada)
        reloj = inicio + escenario.servicio_min
        actual = parada
    return max(0.0, min(tope, acumulada))


def evaluar(
    escenario: Escenario,
    matrices: Matrices,
    rutas: Sequence[Sequence[int]],
    nombre: str,
    *,
    con_ventanas: bool = False,
    solver: dict[str, object] | None = None,
    fuera: Sequence[int] = (),
) -> Plan:
    """Mide un conjunto de rutas (una por camión; vacía si el camión no sale).

    Sin ventanas, todos los camiones salen a la hora 0 (08:00) y no hay esperas. Con
    ``con_ventanas``, cada camión sale lo más tarde posible sin atrasar ninguna atención
    (:func:`salida_mas_tarde`), espera si llega antes de que abra un cliente, y una parada atendida
    después del cierre cuenta como ventana incumplida. La misma regla vale para todos los planes.
    """
    medidas: list[Ruta] = []
    # Los camiones que salen se numeran de 1 a k; los que no salen no aparecen.
    for indice, paradas in enumerate(r for r in rutas if r):
        salida = salida_mas_tarde(escenario, matrices, paradas) if con_ventanas else 0.0
        manejo, espera, distancia, llegadas, tardias = _recorrer(
            escenario, matrices, paradas, salida, con_ventanas
        )
        medidas.append(
            Ruta(
                camion=indice + 1,
                paradas=tuple(paradas),
                km=distancia,
                manejo_min=manejo,
                servicio_min=escenario.servicio_min * len(paradas),
                espera_min=espera,
                carga=sum(escenario.cajas[p - 1] for p in paradas),
                capacidad=escenario.capacidad,
                llegadas_min=tuple(llegadas),
                tardias=tuple(tardias),
                jornada_min=escenario.jornada_min,
                salida_min=salida,
            )
        )
    return Plan(
        nombre=nombre,
        rutas=tuple(medidas),
        con_ventanas=con_ventanas,
        solver=solver or {},
        fuera=tuple(fuera),
    )


def evaluar_vueltas(
    escenario: Escenario,
    matrices: Matrices,
    camiones: Sequence[Sequence[Sequence[int]]],
    nombre: str,
    *,
    recarga_min: float = RECARGA_MIN,
    solver: dict[str, object] | None = None,
    fuera: Sequence[int] = (),
) -> Plan:
    """Mide un plan en el que cada camión puede hacer varias vueltas, siempre con ventanas.

    ``camiones[k]`` son las vueltas del camión k, cada una una lista de clientes. La primera vuelta
    sale lo más tarde posible sin atrasar a nadie (:func:`salida_mas_tarde`); cada vuelta siguiente
    sale cuando el camión volvió y terminó de cargar (``recarga_min`` después), o más tarde si así no
    atrasa a nadie. Las vueltas vacías no cuentan y los camiones sin vueltas no salen.
    """
    medidas: list[Ruta] = []
    numero = 0
    for vueltas in camiones:
        llenas = [list(v) for v in vueltas if v]
        if not llenas:
            continue
        numero += 1
        listo = 0.0  # desde cuándo puede salir el camión
        for orden, paradas in enumerate(llenas, start=1):
            salida = max(listo, salida_mas_tarde(escenario, matrices, paradas))
            manejo, espera, distancia, llegadas, tardias = _recorrer(
                escenario, matrices, paradas, salida, True
            )
            ruta = Ruta(
                camion=numero,
                paradas=tuple(paradas),
                km=distancia,
                manejo_min=manejo,
                servicio_min=escenario.servicio_min * len(paradas),
                espera_min=espera,
                carga=sum(escenario.cajas[p - 1] for p in paradas),
                capacidad=escenario.capacidad,
                llegadas_min=tuple(llegadas),
                tardias=tuple(tardias),
                jornada_min=escenario.jornada_min,
                salida_min=salida,
                vuelta=orden,
            )
            medidas.append(ruta)
            listo = ruta.vuelve_min + recarga_min
    return Plan(
        nombre=nombre, rutas=tuple(medidas), con_ventanas=True, solver=solver or {}, fuera=tuple(fuera)
    )


def sector(punto: tuple[float, float], sectores: int, centro: tuple[float, float] = CENTRO) -> int:
    """Sector (0 a ``sectores - 1``) de un punto (lon, lat) según su ángulo respecto del centro."""
    angulo = math.atan2(punto[1] - centro[0], punto[0] - centro[1])
    return int((angulo + math.pi) / (2 * math.pi) * sectores) % sectores


def rutas_antes(
    escenario: Escenario, matrices: Matrices, centro: tuple[float, float] = CENTRO
) -> list[list[int]]:
    """Zonas fijas por ángulo y, dentro de cada zona, el cliente más cercano en tiempo."""
    zonas: list[list[int]] = [[] for _ in range(escenario.camiones)]
    for indice, cliente in enumerate(escenario.clientes, start=1):
        zonas[sector(cliente, escenario.camiones, centro)].append(indice)
    rutas: list[list[int]] = []
    for zona in zonas:
        ruta: list[int] = []
        actual, pendientes = 0, list(zona)
        while pendientes:
            # Empate de tiempos: gana el de menor índice (``min`` devuelve el primero).
            siguiente = min(pendientes, key=lambda s: matrices.tiempo[actual, s])
            ruta.append(siguiente)
            pendientes.remove(siguiente)
            actual = siguiente
        rutas.append(ruta)
    return rutas


def plan_antes(
    escenario: Escenario,
    matrices: Matrices,
    *,
    con_ventanas: bool = False,
    centro: tuple[float, float] = CENTRO,
) -> Plan:
    """El plan de hoy: zonas fijas y vecino más cercano, sin mirar la capacidad."""
    nombre = "antes (zonas fijas, evaluado con ventanas)" if con_ventanas else "antes (zonas fijas)"
    return evaluar(
        escenario, matrices, rutas_antes(escenario, matrices, centro), nombre, con_ventanas=con_ventanas
    )


def plan_despues(
    escenario: Escenario,
    matrices: Matrices,
    *,
    con_ventanas: bool = False,
    costo_fijo_min: float = 0.0,
    limite_soluciones: int = LIMITE_SOLUCIONES,
    limite_segundos: int = LIMITE_SEGUNDOS,
    disyunciones: bool = False,
    recargas: int = 0,
    recarga_min: float = RECARGA_MIN,
    nombre: str | None = None,
) -> Plan:
    """CVRP (o CVRPTW con ``con_ventanas``) resuelto con OR-Tools.

    Costo de cada arco i→j: atención en i más manejo de i a j, en segundos enteros redondeados
    hacia arriba (así el plan medido en minutos nunca llega más tarde que el del modelo). Con
    ventanas se suma la espera, así que se minimiza la duración total de las rutas, y cada camión
    puede salir más tarde para no esperar. ``costo_fijo_min`` suma ese costo, en minutos
    equivalentes, por cada camión que sale.

    Sin disyunciones, un caso sin solución lanza ``RuntimeError``, pero antes la búsqueda de una
    primera solución puede durar hasta ``limite_segundos``. Con ``disyunciones``, cada pedido se
    puede dejar fuera pagando :func:`penalidad_fuera_min`; el plan siempre existe y
    ``Plan.fuera`` dice qué quedó sin entregar. Con ``recargas`` (por camión, solo con ventanas),
    cada camión puede volver al depósito, tardar ``recarga_min`` en cargar y salir de nuevo: hay un
    nodo de recarga por camión y vuelta extra, en el depósito, que el camión usa o no.

    Con disyunciones, sin recargas y un día que no entra en una vuelta (:func:`cuenta_capacidad`),
    la búsqueda no arranca de ``PATH_CHEAPEST_ARC``, que llena los camiones en el orden en que
    encuentra los arcos y deja fuera más pedidos de los necesarios, sino de :func:`rutas_iniciales`:
    las rutas de los pedidos de :func:`empaquetar`. Como la búsqueda nunca devuelve un plan peor que
    aquel del que arranca y cada pedido fuera cuesta más que cualquier ruta, el plan deja fuera, a
    lo sumo, lo que deja fuera el empaquetado.
    """
    if recargas and not con_ventanas:
        raise ValueError("Las vueltas extra necesitan el reloj de la jornada: usa con_ventanas=True.")
    inicial = (
        rutas_iniciales(
            escenario,
            matrices,
            con_ventanas=con_ventanas,
            costo_fijo_min=costo_fijo_min,
            limite_soluciones=limite_soluciones,
            limite_segundos=limite_segundos,
        )
        if disyunciones and not recargas and not cuenta_capacidad(escenario).alcanza
        else None
    )
    n = escenario.n + 1
    extra = escenario.camiones * recargas  # nodos de recarga: todos en el depósito
    punto = [*range(n), *([0] * extra)]  # punto de la matriz de cada nodo del modelo
    servicio = [0.0] + [escenario.servicio_min] * escenario.n + [recarga_min] * extra
    total = n + extra
    transito = [
        [
            math.ceil((servicio[i] + float(matrices.tiempo[punto[i], punto[j]])) * _ESCALA) if i != j else 0
            for j in range(total)
        ]
        for i in range(total)
    ]
    manager = pywrapcp.RoutingIndexManager(total, escenario.camiones, 0)
    modelo = pywrapcp.RoutingModel(manager)
    arco = modelo.RegisterTransitMatrix(transito)
    modelo.SetArcCostEvaluatorOfAllVehicles(arco)
    if costo_fijo_min:
        modelo.SetFixedCostOfAllVehicles(round(costo_fijo_min * _ESCALA))
    # En una recarga, la carga entregada vuelve a cero: tránsito -capacidad y holgura hasta capacidad.
    carga = modelo.RegisterUnaryTransitVector([0, *escenario.cajas, *([-escenario.capacidad] * extra)])
    modelo.AddDimensionWithVehicleCapacity(
        carga, escenario.capacidad if extra else 0, [escenario.capacidad] * escenario.camiones, True, "carga"
    )
    if extra:
        _permitir_recargas(modelo, manager, escenario.camiones, n, recargas)
    if con_ventanas:
        horizonte = escenario.jornada_min * _ESCALA
        # Holgura = espera permitida en cada parada; capacidad = la jornada (08:00 a 16:00).
        modelo.AddDimension(arco, horizonte, horizonte, False, "tiempo")
        reloj = modelo.GetDimensionOrDie("tiempo")
        for cliente, (abre, cierra) in enumerate(escenario.ventanas, start=1):
            reloj.CumulVar(manager.NodeToIndex(cliente)).SetRange(abre * _ESCALA, cierra * _ESCALA)
        # La espera cuesta lo mismo que manejar: el objetivo es la duración real de las rutas.
        # Cada camión puede salir desde las 08:00 hasta el fin de la jornada.
        reloj.SetSlackCostCoefficientForAllVehicles(1)
        for camion in range(escenario.camiones):
            modelo.AddVariableMaximizedByFinalizer(reloj.CumulVar(modelo.Start(camion)))
            modelo.AddVariableMinimizedByFinalizer(reloj.CumulVar(modelo.End(camion)))
    if disyunciones:
        penalidad = round(penalidad_fuera_min(escenario, costo_fijo_min) * _ESCALA)
        for cliente in range(1, n):
            modelo.AddDisjunction([manager.NodeToIndex(cliente)], penalidad)

    parametros = pywrapcp.DefaultRoutingSearchParameters()
    parametros.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    parametros.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    parametros.solution_limit = limite_soluciones
    parametros.time_limit.FromSeconds(limite_segundos)
    solucion = _resolver(modelo, manager, parametros, inicial)
    if solucion is None:
        estado = _ESTADOS.get(int(modelo.status()), str(modelo.status()))
        raise RuntimeError(f"OR-Tools no encontró un plan factible ({estado}).")

    vueltas, fuera = _leer_solucion(modelo, manager, solucion, escenario.camiones, n)
    info: dict[str, object] = {
        "modelo": "CVRPTW" if con_ventanas else "CVRP",
        "primera_solucion": "PATH_CHEAPEST_ARC" if inicial is None else "empaquetado de capacidad",
        "metaheuristica": "GUIDED_LOCAL_SEARCH",
        "limite_soluciones": limite_soluciones,
        "costo_fijo_camion_min": costo_fijo_min,
        "estado": _ESTADOS.get(int(modelo.status()), str(modelo.status())),
        # Se cuenta lo que hizo la búsqueda, no el reloj: en una máquina lenta o suspendida el
        # reloj pasaría el límite aunque la búsqueda haya cortado por soluciones.
        "corte": "soluciones" if modelo.solver().Solutions() >= limite_soluciones else "tiempo",
        "objetivo_min": round(solucion.ObjectiveValue() / _ESCALA, 2),
        **({} if inicial is None else {"fuera_al_arrancar": escenario.n - sum(len(r) for r in inicial)}),
    }
    if disyunciones:
        info["disyunciones"] = True
        info["penalidad_fuera_min"] = penalidad_fuera_min(escenario, costo_fijo_min)
    if recargas:
        info["vueltas_max"] = recargas + 1
        info["recarga_min"] = recarga_min
    nombre = nombre or ("después (CVRP con ventanas)" if con_ventanas else "después (CVRP)")
    if extra:
        return evaluar_vueltas(
            escenario, matrices, vueltas, nombre, recarga_min=recarga_min, solver=info, fuera=fuera
        )
    rutas = [recorrido[0] for recorrido in vueltas]
    return evaluar(escenario, matrices, rutas, nombre, con_ventanas=con_ventanas, solver=info, fuera=fuera)


def _resolver(
    modelo: pywrapcp.RoutingModel,
    manager: pywrapcp.RoutingIndexManager,
    parametros: object,
    inicial: Sequence[Sequence[int]] | None,
) -> pywrapcp.Assignment | None:
    """Resuelve desde la primera solución de los parámetros o, si se dan, desde las rutas
    ``inicial`` (una por camión, clientes de 1 a n)."""
    if inicial is None:
        return modelo.SolveWithParameters(parametros)
    modelo.CloseModelWithParameters(parametros)
    indices = [[manager.NodeToIndex(c) for c in ruta] for ruta in inicial]
    arranque = modelo.ReadAssignmentFromRoutes(indices, True)
    if arranque is None:
        raise RuntimeError("Las rutas del empaquetado no son un plan válido del modelo.")
    return modelo.SolveFromAssignmentWithParameters(arranque, parametros)


def _permitir_recargas(
    modelo: pywrapcp.RoutingModel, manager: pywrapcp.RoutingIndexManager, camiones: int, n: int, recargas: int
) -> None:
    """Nodos de recarga ``n`` a ``n + camiones * recargas - 1``: opcionales, cada uno de un camión.

    La carga entregada solo puede bajar (holgura) en una recarga; en los clientes y en la salida, no.
    """
    cajas = modelo.GetDimensionOrDie("carga")
    for cliente in range(1, n):
        cajas.SlackVar(manager.NodeToIndex(cliente)).SetValue(0)
    for camion in range(camiones):
        cajas.SlackVar(modelo.Start(camion)).SetValue(0)
    for nodo in range(n, n + camiones * recargas):
        indice = manager.NodeToIndex(nodo)
        modelo.AddDisjunction([indice], 0)  # una recarga que no se usa no cuesta nada
        modelo.VehicleVar(indice).SetValues([-1, (nodo - n) // recargas])


def _leer_solucion(
    modelo: pywrapcp.RoutingModel,
    manager: pywrapcp.RoutingIndexManager,
    solucion: pywrapcp.Assignment,
    camiones: int,
    n: int,
) -> tuple[list[list[list[int]]], list[int]]:
    """Las vueltas de cada camión (se corta en cada recarga) y los clientes que quedaron fuera."""
    vueltas: list[list[list[int]]] = []
    for camion in range(camiones):
        indice = modelo.Start(camion)
        recorrido: list[list[int]] = [[]]
        while not modelo.IsEnd(indice):
            nodo = manager.IndexToNode(indice)
            if nodo >= n:  # recarga en el depósito: empieza otra vuelta
                recorrido.append([])
            elif nodo:
                recorrido[-1].append(int(nodo))
            indice = solucion.Value(modelo.NextVar(indice))
        vueltas.append(recorrido)
    fuera = [
        cliente
        for cliente in range(1, n)
        if solucion.Value(modelo.NextVar(manager.NodeToIndex(cliente))) == manager.NodeToIndex(cliente)
    ]
    return vueltas, fuera


def penalidad_fuera_min(escenario: Escenario, costo_fijo_min: float = 0.0) -> float:
    """Lo que cuesta, en minutos equivalentes, dejar un pedido fuera: diez jornadas más el costo
    fijo de un camión.

    Sacar un pedido de un plan ahorra, como mucho, la ruta entera de su camión (menos de una
    jornada) y su costo fijo. Con una penalidad mayor, el solver solo deja fuera lo que no entra, y
    entre dos planes prefiere el que deja menos pedidos fuera. La misma penalidad para todos: un
    cliente es un cliente, tenga 2 cajas o 12.
    """
    return 10.0 * escenario.jornada_min + costo_fijo_min


# --------------------------------------------------------------------------- #
# Cuando la flota no alcanza
# --------------------------------------------------------------------------- #


def rutas_antes_con_recarga(
    escenario: Escenario, matrices: Matrices, centro: tuple[float, float] = CENTRO
) -> list[list[list[int]]]:
    """Zonas fijas y vecino más cercano, como :func:`rutas_antes`, pero el chofer vuelve a cargar.

    Dentro de su zona, el chofer va siempre al cliente pendiente más cercano. Si su pedido ya no
    entra en lo que le queda en el camión, vuelve al depósito, carga de nuevo y sigue desde ahí con
    la misma regla. Devuelve, por camión, la lista de sus vueltas.
    """
    zonas: list[list[int]] = [[] for _ in range(escenario.camiones)]
    for indice, cliente in enumerate(escenario.clientes, start=1):
        zonas[sector(cliente, escenario.camiones, centro)].append(indice)
    camiones: list[list[list[int]]] = []
    for zona in zonas:
        pendientes, vueltas = list(zona), []
        while pendientes:
            vuelta: list[int] = []
            actual, carga = 0, 0
            while pendientes:
                siguiente = min(pendientes, key=lambda s: matrices.tiempo[actual, s])
                cajas = escenario.cajas[siguiente - 1]
                if carga + cajas > escenario.capacidad:
                    if not vuelta:
                        raise ValueError(
                            f"El pedido {siguiente} ({cajas} cajas) no entra en un camión vacío."
                        )
                    break
                vuelta.append(siguiente)
                pendientes.remove(siguiente)
                actual, carga = siguiente, carga + cajas
            vueltas.append(vuelta)
        camiones.append(vueltas)
    return camiones


def plan_antes_con_recarga(
    escenario: Escenario,
    matrices: Matrices,
    *,
    recarga_min: float = RECARGA_MIN,
    centro: tuple[float, float] = CENTRO,
) -> Plan:
    """El plan de hoy en un día que no entra en una vuelta: zonas fijas, vecino más cercano y vuelta
    al depósito cada vez que se acaba la carga. Se mide con ventanas y sin límite de jornada: lo que
    pasa de las 16:00 son horas extra."""
    return evaluar_vueltas(
        escenario,
        matrices,
        rutas_antes_con_recarga(escenario, matrices, centro),
        "antes (zonas fijas, con recarga)",
        recarga_min=recarga_min,
    )


@dataclass(frozen=True)
class CuentaCapacidad:
    """La cuenta que no necesita solver: cuántas cajas no entran en la flota, como mínimo."""

    cajas: int
    capacidad_flota: int
    faltan_cajas: int
    pedidos_minimos_fuera: int

    @property
    def alcanza(self) -> bool:
        return self.faltan_cajas == 0


def cuenta_capacidad(escenario: Escenario, vueltas: int = 1) -> CuentaCapacidad:
    """Cajas del día contra lo que la flota lleva en ``vueltas`` vueltas.

    ``faltan_cajas`` es una cota inferior de lo que queda fuera: ningún plan la mejora, tenga las
    ventanas que tenga. ``pedidos_minimos_fuera`` es la otra cota: los pedidos que hay que sacar si
    se sacan primero los más grandes.
    """
    capacidad = escenario.camiones * escenario.capacidad * vueltas
    faltan = max(0, escenario.cajas_totales - capacidad)
    sacadas = minimos = 0
    for cajas in sorted(escenario.cajas, reverse=True):
        if sacadas >= faltan:
            break
        sacadas += cajas
        minimos += 1
    return CuentaCapacidad(escenario.cajas_totales, capacidad, faltan, minimos)


def repartir(cajas: Sequence[int], camiones: int, capacidad: int) -> list[list[int]] | None:
    """Un reparto de los pedidos ``cajas`` en ``camiones`` de ``capacidad`` sin pasarla, o ``None``
    si no existe ninguno. Devuelve, por camión, las posiciones de ``cajas`` que lleva.

    Es exacto. Primero, la cuenta: si las cajas suman más que la flota, no hay reparto. Después,
    el más grande primero en el primer camión con lugar (*first fit decreasing*), que casi siempre
    alcanza. Si no, una búsqueda exhaustiva con los pedidos de mayor a menor, que no prueba dos
    camiones con la misma carga (son intercambiables), recuerda los estados que ya fallaron y corta
    cuando el lugar que queda útil (el que admite al pedido más chico que falta) no alcanza para lo
    que falta. Solo usa enteros: da el mismo reparto en cualquier máquina.
    """
    orden = sorted(range(len(cajas)), key=lambda i: (-cajas[i], i))
    if sum(cajas) > camiones * capacidad or any(cajas[i] > capacidad for i in orden):
        return None
    cargas = [0] * camiones
    reparto: list[list[int]] = [[] for _ in range(camiones)]
    for i in orden:
        k = next((k for k in range(camiones) if cargas[k] + cajas[i] <= capacidad), None)
        if k is None:
            break
        cargas[k] += cajas[i]
        reparto[k].append(i)
    else:
        return reparto

    cargas = [0] * camiones
    reparto = [[] for _ in range(camiones)]
    faltan = [0] * (len(orden) + 1)  # cajas que faltan repartir desde cada posición
    for pos in range(len(orden) - 1, -1, -1):
        faltan[pos] = faltan[pos + 1] + cajas[orden[pos]]
    fallidos: set[tuple[int, tuple[int, ...]]] = set()

    def ubicar(pos: int) -> bool:
        if pos == len(orden):
            return True
        clave = (pos, tuple(sorted(cargas)))
        if clave in fallidos:
            return False
        menor = cajas[orden[-1]]
        util = sum(capacidad - c for c in cargas if capacidad - c >= menor)
        if util >= faltan[pos]:
            i, probadas = orden[pos], set()
            for k in range(camiones):
                if cargas[k] + cajas[i] > capacidad or cargas[k] in probadas:
                    continue
                probadas.add(cargas[k])
                cargas[k] += cajas[i]
                reparto[k].append(i)
                if ubicar(pos + 1):
                    return True
                cargas[k] -= cajas[i]
                reparto[k].pop()
        fallidos.add(clave)
        return False

    return reparto if ubicar(0) else None


def empaquetar(escenario: Escenario) -> list[list[int]]:
    """El mayor número de pedidos que entra en una vuelta de la flota, repartidos por camión
    (clientes de 1 a n). Solo mira la capacidad: ni ventanas ni jornada.

    Si alguna selección de k pedidos entra en la flota, también entran los k más chicos: se cambia
    cada pedido de la selección por uno igual o más chico, y ningún camión pasa a llevar más. Así,
    basta probar los k más chicos con :func:`repartir`, desde la cota de :func:`cuenta_capacidad`
    hacia abajo, y el primero que entra es el máximo. Empates de cajas: entra el de menor índice.
    """
    orden = sorted(range(1, escenario.n + 1), key=lambda c: (escenario.cajas[c - 1], c))
    for k in range(escenario.n - cuenta_capacidad(escenario).pedidos_minimos_fuera, -1, -1):
        elegidos = orden[:k]
        cajas = [escenario.cajas[c - 1] for c in elegidos]
        reparto = repartir(cajas, escenario.camiones, escenario.capacidad)
        if reparto is not None:
            return [sorted(elegidos[i] for i in camion) for camion in reparto]
    return [[] for _ in range(escenario.camiones)]  # no se llega: con k = 0 siempre hay reparto


def rutas_iniciales(
    escenario: Escenario,
    matrices: Matrices,
    *,
    con_ventanas: bool,
    costo_fijo_min: float,
    limite_soluciones: int,
    limite_segundos: int,
) -> list[list[int]]:
    """Rutas (una por camión, clientes de 1 a n) para arrancar la búsqueda en un día que no entra.

    Se toman los pedidos de :func:`empaquetar`, que entran en la flota, y se rutean solos, con las
    mismas ventanas, jornada y límite de soluciones. Si alguno no llega a tiempo, la búsqueda lo
    deja fuera; el resto es un plan válido del día completo, con los demás pedidos fuera.
    """
    elegidos = sorted(c for camion in empaquetar(escenario) for c in camion)
    sub, sub_m = recortar(escenario, matrices, elegidos)
    plan = plan_despues(
        sub,
        sub_m,
        con_ventanas=con_ventanas,
        costo_fijo_min=costo_fijo_min,
        limite_soluciones=limite_soluciones,
        limite_segundos=limite_segundos,
        disyunciones=True,
    )
    rutas = [[elegidos[p - 1] for p in r.paradas] for r in plan.rutas]
    return rutas + [[] for _ in range(escenario.camiones - len(rutas))]


#: Por qué quedó fuera un pedido (ver :func:`causa_fuera`).
CAUSA_CAPACIDAD = "capacidad"
CAUSA_VENTANA = "ventana"
CAUSA_BUSQUEDA = "búsqueda"


def _cabe_a_tiempo(escenario: Escenario, matrices: Matrices, paradas: Sequence[int]) -> bool:
    """Si una ruta que sale a las 08:00 atiende a todos dentro de su ventana y vuelve en la jornada."""
    manejo, espera, _, _, tardias = _recorrer(escenario, matrices, paradas, 0.0, con_ventanas=True)
    vuelve = manejo + espera + escenario.servicio_min * len(paradas)
    return not tardias and vuelve <= escenario.jornada_min + _TOLERANCIA_MIN


def causa_fuera(escenario: Escenario, matrices: Matrices, plan: Plan, cliente: int) -> str:
    """Por qué el pedido ``cliente`` quedó fuera de un plan de una vuelta. La regla:

    1. **capacidad**: los pedidos que el plan entrega y este no entran juntos en la flota, ni
       repartiéndolos de nuevo entre los camiones (:func:`repartir`, exacto). Que ningún camión
       del plan tenga lugar no alcanza: puede ser que otro reparto de las cargas sí le haga lugar;
    2. **ventana**: entraba en la flota y hay camiones con lugar, pero en ninguno se lo puede meter
       en ningún punto de su ruta sin que alguien (él u otro) se atienda fuera de su ventana o el
       camión vuelva pasada la jornada;
    3. **búsqueda**: entraba en la flota y, o había un camión con lugar que llegaba a tiempo, o
       hacía falta reacomodar las cargas para hacerle lugar. La búsqueda (heurística) no lo ubicó.

    Si un plan deja fuera exactamente lo mínimo de :func:`empaquetar`, todos sus pedidos fuera son
    por capacidad o por ventana; si deja fuera más, alguno es por búsqueda. Las ventanas son las
    del ``escenario`` con que se resolvió el plan.
    """
    if any(r.vuelta > 1 for r in plan.rutas):
        raise ValueError("La regla de causas es para planes de una vuelta.")
    cajas = escenario.cajas[cliente - 1]
    entregados = [escenario.cajas[p - 1] for p in plan.visitas()]
    if repartir([*entregados, cajas], escenario.camiones, escenario.capacidad) is None:
        return CAUSA_CAPACIDAD
    rutas = [list(r.paradas) for r in plan.rutas]
    rutas += [[] for _ in range(escenario.camiones - len(rutas))]
    con_lugar = [r for r in rutas if sum(escenario.cajas[p - 1] for p in r) + cajas <= escenario.capacidad]
    for ruta in con_lugar:
        for posicion in range(len(ruta) + 1):
            if _cabe_a_tiempo(escenario, matrices, [*ruta[:posicion], cliente, *ruta[posicion:]]):
                return CAUSA_BUSQUEDA
    return CAUSA_VENTANA if con_lugar else CAUSA_BUSQUEDA


def ahorro(antes: Plan, despues: Plan) -> dict[str, float]:
    """Diferencias entre dos planes: positivo es ahorro del segundo frente al primero.

    Se calculan sobre las cifras publicadas (km y horas con un decimal, minutos enteros), para
    que el ahorro cuadre con los totales que se muestran al lado.
    """
    km_a, km_d = round(antes.km, 1), round(despues.km, 1)
    h_a, h_d = round(antes.horas, 1), round(despues.horas, 1)

    def pct(a: float, b: float) -> float:
        return round(100 * (1 - b / a), 1) if a else 0.0

    return {
        "km": round(km_a - km_d, 1),
        "km_pct": pct(km_a, km_d),
        "horas": round(h_a - h_d, 1),
        "horas_pct": pct(h_a, h_d),
        "camiones": antes.camiones - despues.camiones,
        "ruta_mas_larga_min": round(antes.ruta_mas_larga_min) - round(despues.ruta_mas_larga_min),
    }
