"""Heurísticas clásicas de ruteo: la vara para medir cuánto aporta el optimizador.

Cuatro maneras de armar el mismo día sin un solver, de las que caben en una planilla a las que
piden un programa corto:

* :func:`vecino_con_capacidad`: el vecino más cercano, pero mirando la capacidad (un camión a la
  vez, sin zonas);
* :func:`ahorros`: el método de los ahorros de Clarke y Wright (1964), en su versión paralela;
* :func:`mejora_local`: búsqueda local sobre un plan dado (2-opt dentro de cada ruta, mover un
  cliente y cambiar dos clientes entre rutas), hasta que ningún movimiento mejora;
* :func:`insercion_con_ventanas`: inserción secuencial al estilo de la heurística I1 de Solomon
  (1987), la única de las cuatro que respeta las ventanas horarias.

Todas devuelven rutas (listas de clientes de 1 a n), que se miden con la misma función que los
demás planes (:func:`ruteo.planes.evaluar`).

**Determinismo.** Trabajan con el tiempo de manejo en segundos enteros (:func:`segundos`), no con
los minutos en coma flotante: dos alternativas que empatan, empatan de verdad, y el empate se
resuelve por el índice del cliente. Así el resultado no depende del último bit de la matriz ni de
la máquina.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ruteo.escenario import Escenario, Matrices

#: Segundos por minuto.
_ESCALA = 60

type Costos = list[list[int]]
type Rutas = list[list[int]]


def segundos(matrices: Matrices) -> Costos:
    """Tiempo de manejo entre cada par de paradas en segundos enteros, redondeado hacia arriba y
    simétrico (el mayor de los dos sentidos: la red no tiene sentidos de circulación y las dos
    direcciones solo difieren por redondeo)."""
    n = matrices.tiempo.shape[0]
    arriba = [[math.ceil(float(matrices.tiempo[i, j]) * _ESCALA) for j in range(n)] for i in range(n)]
    return [[0 if i == j else max(arriba[i][j], arriba[j][i]) for j in range(n)] for i in range(n)]


def manejo(costos: Costos, rutas: Sequence[Sequence[int]]) -> int:
    """Segundos de manejo de un plan: depósito, paradas y vuelta de cada ruta."""
    total = 0
    for ruta in rutas:
        actual = 0
        for parada in ruta:
            total += costos[actual][parada]
            actual = parada
        total += costos[actual][0]
    return total


def vecino_con_capacidad(escenario: Escenario, costos: Costos) -> Rutas:
    """Un camión a la vez: va siempre al cliente pendiente más cercano cuyo pedido todavía le
    entra; cuando no le entra ninguno, vuelve y sale el siguiente. Empates: el de menor índice."""
    pendientes = list(range(1, escenario.n + 1))
    rutas: Rutas = []
    while pendientes:
        ruta: list[int] = []
        actual, carga = 0, 0
        while True:
            caben = [c for c in pendientes if carga + escenario.cajas[c - 1] <= escenario.capacidad]
            if not caben:
                break
            siguiente = min(caben, key=lambda c: (costos[actual][c], c))
            ruta.append(siguiente)
            pendientes.remove(siguiente)
            actual, carga = siguiente, carga + escenario.cajas[siguiente - 1]
        if not ruta:
            raise ValueError("Hay un pedido que no entra en un camión vacío.")
        rutas.append(ruta)
    return rutas


def ahorros(escenario: Escenario, costos: Costos) -> Rutas:
    """Ahorros de Clarke y Wright, versión paralela.

    Se parte de una ruta por cliente. Unir la ruta que termina en ``i`` con la que empieza en
    ``j`` ahorra ``s_ij = c_i0 + c_0j - c_ij``. Se recorren los pares de mayor a menor ahorro y se
    unen si ``i`` y ``j`` son extremos de rutas distintas y la carga conjunta entra en un camión
    (una ruta se puede recorrer al revés: los costos son simétricos). Empates: por ``(i, j)``.
    No limita la cantidad de rutas: usa las que le salgan.
    """
    n = escenario.n
    pares = sorted(
        (
            (costos[i][0] + costos[0][j] - costos[i][j], i, j)
            for i in range(1, n + 1)
            for j in range(i + 1, n + 1)
        ),
        key=lambda p: (-p[0], p[1], p[2]),
    )
    ruta_de = {c: [c] for c in range(1, n + 1)}  # la misma lista para todos los clientes de una ruta
    carga = {c: escenario.cajas[c - 1] for c in range(1, n + 1)}  # por cliente: la de su ruta
    for ahorro, i, j in pares:
        if ahorro <= 0:
            break
        a, b = ruta_de[i], ruta_de[j]
        if a is b or carga[i] + carga[j] > escenario.capacidad:
            continue
        if i not in (a[0], a[-1]) or j not in (b[0], b[-1]):
            continue
        if a[-1] != i:
            a.reverse()
        if b[0] != j:
            b.reverse()
        a.extend(b)
        total = carga[i] + carga[j]
        for cliente in a:
            ruta_de[cliente] = a
            carga[cliente] = total
    vistas: set[int] = set()
    rutas: Rutas = []
    for cliente in range(1, n + 1):
        if id(ruta_de[cliente]) not in vistas:
            vistas.add(id(ruta_de[cliente]))
            rutas.append(list(ruta_de[cliente]))
    return rutas


def _dos_opt(costos: Costos, ruta: list[int]) -> bool:
    """Invierte un tramo de la ruta si acorta el recorrido (primer movimiento que mejora)."""
    camino = [0, *ruta, 0]
    for i in range(1, len(camino) - 2):
        for j in range(i + 1, len(camino) - 1):
            antes = costos[camino[i - 1]][camino[i]] + costos[camino[j]][camino[j + 1]]
            despues = costos[camino[i - 1]][camino[j]] + costos[camino[i]][camino[j + 1]]
            if despues < antes:
                ruta[i - 1 : j] = reversed(ruta[i - 1 : j])
                return True
    return False


def _costo_ruta(costos: Costos, ruta: Sequence[int]) -> int:
    return manejo(costos, [ruta])


def _mover(escenario: Escenario, costos: Costos, rutas: Rutas, cargas: list[int]) -> bool:
    """Pasa un cliente a la mejor posición de otra ruta (o de la suya) si acorta el plan."""
    for a, origen in enumerate(rutas):
        for i, cliente in enumerate(origen):
            sin = origen[:i] + origen[i + 1 :]
            gana = _costo_ruta(costos, origen) - _costo_ruta(costos, sin)
            cajas = escenario.cajas[cliente - 1]
            for b, destino in enumerate(rutas):
                if b != a and cargas[b] + cajas > escenario.capacidad:
                    continue
                base = sin if b == a else destino
                camino = [0, *base, 0]
                for pos in range(len(base) + 1):
                    if b == a and pos == i:
                        continue
                    pierde = (
                        costos[camino[pos]][cliente]
                        + costos[cliente][camino[pos + 1]]
                        - costos[camino[pos]][camino[pos + 1]]
                    )
                    if pierde < gana:
                        if b == a:
                            rutas[a] = [*sin[:pos], cliente, *sin[pos:]]
                        else:
                            rutas[a] = sin
                            destino.insert(pos, cliente)
                            cargas[a] -= cajas
                            cargas[b] += cajas
                        return True
    return False


def _cambiar(escenario: Escenario, costos: Costos, rutas: Rutas, cargas: list[int]) -> bool:
    """Cambia un cliente de una ruta por uno de otra si las dos cargas entran y el plan se acorta."""
    for a in range(len(rutas)):
        for b in range(a + 1, len(rutas)):
            actual = _costo_ruta(costos, rutas[a]) + _costo_ruta(costos, rutas[b])
            for i, u in enumerate(rutas[a]):
                for j, v in enumerate(rutas[b]):
                    delta = escenario.cajas[v - 1] - escenario.cajas[u - 1]
                    if cargas[a] + delta > escenario.capacidad or cargas[b] - delta > escenario.capacidad:
                        continue
                    nueva_a = [*rutas[a][:i], v, *rutas[a][i + 1 :]]
                    nueva_b = [*rutas[b][:j], u, *rutas[b][j + 1 :]]
                    if _costo_ruta(costos, nueva_a) + _costo_ruta(costos, nueva_b) < actual:
                        rutas[a], rutas[b] = nueva_a, nueva_b
                        cargas[a] += delta
                        cargas[b] -= delta
                        return True
    return False


def mejora_local(escenario: Escenario, costos: Costos, rutas: Sequence[Sequence[int]]) -> Rutas:
    """Búsqueda local hasta un óptimo local: 2-opt en cada ruta, mover un cliente y cambiar dos
    clientes entre rutas, siempre el primer movimiento que acorta el manejo y sin pasar la
    capacidad. Cada movimiento baja el costo (un entero) al menos un segundo, así que termina."""
    plan: Rutas = [list(r) for r in rutas if r]
    cargas = [sum(escenario.cajas[c - 1] for c in r) for r in plan]
    while True:
        if any(_dos_opt(costos, ruta) for ruta in plan):
            continue
        if _mover(escenario, costos, plan, cargas) or _cambiar(escenario, costos, plan, cargas):
            vacias = [k for k, r in enumerate(plan) if not r]
            for k in reversed(vacias):
                del plan[k], cargas[k]
            continue
        return plan


def _llega_a_tiempo(escenario: Escenario, costos: Costos, ruta: Sequence[int]) -> bool:
    """Si la ruta, saliendo a las 08:00 y esperando cuando llega antes, atiende a todos dentro de
    su ventana y vuelve dentro de la jornada. En segundos enteros."""
    servicio = math.ceil(escenario.servicio_min * _ESCALA)
    reloj, actual = 0, 0
    for parada in ruta:
        abre, cierra = escenario.ventanas[parada - 1]
        reloj = max(reloj + costos[actual][parada], abre * _ESCALA)
        if reloj > cierra * _ESCALA:
            return False
        reloj += servicio
        actual = parada
    return reloj + costos[actual][0] <= escenario.jornada_min * _ESCALA


def insercion_con_ventanas(escenario: Escenario, costos: Costos) -> Rutas:
    """Inserción secuencial con ventanas, al estilo de la heurística I1 de Solomon (1987).

    Cada ruta arranca con el cliente pendiente cuya ventana cierra antes (empate: el más lejano
    del depósito; después, el de menor índice). Luego, mientras haya alguno que entre: para cada
    pendiente se busca su posición más barata entre las que respetan la capacidad, todas las
    ventanas y la jornada (``desvío = c_iu + c_uj - c_ij``), y se inserta el que más ahorra
    frente a atenderlo en una ruta propia (``2 c_0u - desvío``). Cuando no entra ninguno, se abre
    otra ruta. No limita la cantidad de rutas.
    """
    pendientes = list(range(1, escenario.n + 1))
    rutas: Rutas = []
    while pendientes:
        semilla = min(pendientes, key=lambda c: (escenario.ventanas[c - 1][1], -costos[0][c], c))
        if not _llega_a_tiempo(escenario, costos, [semilla]):
            raise ValueError(f"Al cliente {semilla} no se llega a tiempo ni en una ruta propia.")
        ruta, carga = [semilla], escenario.cajas[semilla - 1]
        pendientes.remove(semilla)
        while True:
            mejor: tuple[int, int, int] | None = None  # (-ahorro, cliente, posición)
            for cliente in pendientes:
                if carga + escenario.cajas[cliente - 1] > escenario.capacidad:
                    continue
                camino = [0, *ruta, 0]
                for pos in range(len(ruta) + 1):
                    desvio = (
                        costos[camino[pos]][cliente]
                        + costos[cliente][camino[pos + 1]]
                        - costos[camino[pos]][camino[pos + 1]]
                    )
                    candidato = (desvio - 2 * costos[0][cliente], cliente, pos)
                    if (mejor is None or candidato < mejor) and _llega_a_tiempo(
                        escenario, costos, [*ruta[:pos], cliente, *ruta[pos:]]
                    ):
                        mejor = candidato
            if mejor is None:
                break
            _, cliente, pos = mejor
            ruta.insert(pos, cliente)
            carga += escenario.cajas[cliente - 1]
            pendientes.remove(cliente)
        rutas.append(ruta)
    return rutas
