# Método

Este documento formula los problemas tal como están implementados: el ruteo
(`src/ruteo/planes.py`), su costo en bolivianos (`src/ruteo/costos.py`), los días en que la flota
no alcanza (`src/ruteo/demanda.py`), el detector de consumo y su CUSUM (`src/ruteo/combustible.py`),
la calidad del plan contra heurísticas y una cota inferior (`src/ruteo/heuristicas.py`,
`src/ruteo/calidad.py`), su robustez ante tiempos variables (`src/ruteo/robustez.py`) y el horario de
cada camión (`src/ruteo/horarios.py`). Moneda:
bolivianos (Bs); distancias en km; horizonte: un día de reparto, de 08:00 a 16:00 (el combustible,
90 días).

## 1. Red y matrices

La red es un grafo no dirigido `G = (N, A)`: cada nodo es un punto de una vía de OpenStreetMap
`(lon, lat)` y cada tramo `a` entre dos puntos consecutivos tiene

- largo `ℓ_a` en km (distancia de círculo máximo, radio terrestre medio 6.371,0088 km);
- tiempo `τ_a = ℓ_a / v(clase) · 60` en minutos, con `v` = 45, 35, 28 y 22 km/h para las clases
  `trunk`, `primary`, `secondary` y `tertiary`.

Si dos vías comparten un tramo, queda el más rápido. Se conserva la componente conexa mayor.

Sean `0` el depósito y `1…n` los clientes, cada uno en el nodo de la red más cercano (con la
longitud corregida por `cos(lat)`). Para cada par `(i, j)`:

- `t_ij` = tiempo del camino más rápido de `i` a `j` (Dijkstra con peso `τ`);
- `d_ij` = largo de **ese mismo** camino (no el más corto en km);
- `P_ij` = la lista de nodos del camino, que es la geometría de la ruta en los mapas y el GeoJSON.

Los empates de tiempo se resuelven por el primer predecesor hallado, que depende solo del orden de
inserción del grafo: el resultado es el mismo en cada corrida.

## 2. Plan «antes»: zonas fijas y vecino más cercano

Con `K` camiones, el cliente `i` en `(lon_i, lat_i)` va al sector

```
s(i) = ⌊ (atan2(lat_i − lat_c, lon_i − lon_c) + π) / 2π · K ⌋ mod K
```

donde `c` es la plaza 24 de Septiembre. Dentro de cada sector, el chofer sale del depósito y va
siempre al cliente pendiente con menor `t` desde donde está (empate: menor índice). Este plan **no
mira la capacidad**: si `Σ q_i > Q` en un sector, el plan se marca con sobrecarga y se informan las
cajas de más. En costo, eso favorece al plan de hoy: no paga la segunda vuelta que ese camión
necesitaría en la práctica (las entregas que no entran sí se descuentan, § 4.1).

## 3. Plan «después»: CVRP

Datos: clientes `V = {1…n}`, depósito `0`, demanda `q_i` (cajas), `K` camiones idénticos de
capacidad `Q`, tiempo de atención `s_i` (`s_0 = 0`), costo fijo `F ≥ 0` por camión usado.

Variables: `x_ijk ∈ {0,1}` si el camión `k` va de `i` a `j`; `y_k ∈ {0,1}` si el camión `k` sale.

```
min   Σ_k Σ_(i,j) c_ij · x_ijk  +  F · Σ_k y_k          c_ij = s_i + t_ij

s.a.  Σ_k Σ_j x_ijk = 1                    ∀ i ∈ V      (cada cliente, exactamente una visita)
      Σ_j x_0jk = Σ_j x_j0k = y_k          ∀ k          (cada camión sale y vuelve al depósito)
      Σ_i x_ihk = Σ_j x_hjk                ∀ h, k       (conservación del flujo)
      Σ_i q_i Σ_j x_ijk ≤ Q                ∀ k          (capacidad)
      sin subtours
```

Como cada cliente se visita una sola vez, `Σ s_i` es constante: minimizar `c` es minimizar el
tiempo de manejo, más la atención fija. En OR-Tools:

- `RoutingModel` con `K` vehículos y depósito `0`;
- costo de arco `c_ij` en **segundos enteros redondeados hacia arriba** (`RegisterTransitMatrix`);
- dimensión `carga` con `RegisterUnaryTransitVector(q)` y capacidad `Q` por camión;
- `SetFixedCostOfAllVehicles(F)` si se pide costo fijo (en minutos equivalentes).

### 3.1 Con ventanas de tiempo: CVRPTW

Cada cliente tiene una ventana `[a_i, b_i]` en minutos desde las 08:00 para **empezar** la
atención, y la jornada dura `H = 480` minutos. Con `T_i` la hora de inicio de la atención en `i` y
`w_i ≥ 0` la espera:

```
T_j = T_i + s_i + t_ij + w_j      si el camión va de i a j
a_i ≤ T_i ≤ b_i                   ∀ i ∈ V
0 ≤ T_0^k  y  T_fin^k ≤ H         ∀ k   (cada camión sale cuando le conviene, desde las 08:00)
```

El objetivo suma la espera: `min Σ c_ij x_ijk + Σ w_i + F Σ y_k`, que es la **duración total de
las rutas** desde que cada camión sale hasta que vuelve. Si la espera no costara, el modelo haría
salir a todos a las 08:00 y esperar en la puerta de los clientes que abren a las 10:00.

En OR-Tools: dimensión `tiempo` sobre el mismo tránsito `c_ij`, con holgura (espera) hasta `H` y
capacidad `H`; `CumulVar(i).SetRange(a_i, b_i)` en cada cliente;
`SetSlackCostCoefficientForAllVehicles(1)` para que la espera cueste lo mismo que manejar; y la
hora de salida libre, con el inicio maximizado y el fin minimizado por el finalizador.

Redondear hacia arriba cada tránsito hace que el modelo sea un poco pesimista: al medir el plan en
minutos reales, ningún camión llega más tarde de lo que el modelo previó, así que las ventanas que
el modelo cumple también se cumplen en la medición.

## 4. Medición común

Todos los planes se miden con la misma función (`evaluar`):

- **km** `= Σ d_ij` y **manejo** `= Σ t_ij` sobre los arcos usados, incluida la vuelta;
- **horas en ruta** = manejo + atención + espera, desde la salida hasta la vuelta de cada camión;
- **ruta más larga** = la mayor de esas duraciones;
- **sobrecarga** = `max(0, Σ q_i − Q)` por camión;
- **ventanas incumplidas** = paradas cuya atención empieza después de `b_i`.

Sin ventanas, todos salen a las 08:00 y no hay esperas. Con ventanas, **cada plan** (también el
«antes») sale lo más tarde posible sin atrasar ninguna atención. Saliendo a las 08:00, sea `S_k` el
inicio de la atención en la k-ésima parada, `W_k` la espera acumulada hasta ella inclusive y `b_k`
el cierre de su ventana. Salir `δ` minutos más tarde no atrasa a `k` mientras
`δ ≤ max(0, b_k − S_k) + W_k` (holgura hacia adelante, Savelsbergh 1992); una parada que ya llegaba
tarde no empeora. Se toma

```
δ = min( W_total , min_k [ max(0, b_k − S_k) + W_k ] )
```

porque salir más tarde que la espera total ya no acorta la ruta. Así la comparación con ventanas no
le carga al plan de hoy esperas que un chofer razonable evitaría.

### 4.1 Entregas a tiempo

**A tiempo** = pedidos atendidos hoy con el inicio de la atención dentro de la ventana que pidió el
cliente `[a_i, b_i]`, sobre **todos** los pedidos del día. No cuentan:

- los que el plan deja **fuera** (disyunciones, § 6.1) o pasa al día siguiente;
- los que **no entran** en un camión sobrecargado: cada vuelta sale con los pedidos de su ruta, en
  orden, mientras entren; desde el primero que no entra, el resto de esa vuelta queda en el depósito.
  Así el plan manual de una vuelta, que no mira la capacidad, no se anota entregas imposibles;
- los atendidos antes de que abra o después de que cierre la ventana original (por ejemplo, en un
  plan resuelto con ventanas ensanchadas).

### 4.2 Costo del día

```
costo = diésel + tripulación + alquiler                                        [Bs por día]
diésel      = km · 18 / 100 · 20,57
tripulación = Σ_k [ (H_k − E_k) · 43 + E_k · 43 · 2 ]
alquiler    = 600 · max(0, camiones que salen − camiones propios)
```

- `H_k` = horas de reparto del camión `k`: desde que sale del depósito por primera vez hasta que
  vuelve por última vez (manejo, atención, esperas, recargas y lo que espere en el depósito entre
  dos vueltas). Se paga solo el reparto: el resto de la jornada, chofer y ayudante hacen otras tareas.
- `E_k` = la parte de `H_k` después de las 16:00: **horas extra**, con recargo.
- Bs 43 la hora = chofer (Bs 25) + ayudante (Bs 18); recargo 2 (doble); alquiler Bs 600 por camión y
  día, sin chofer ni combustible. **Son supuestos** (`src/ruteo/config.py`), no datos: se reemplazan
  por la planilla y las cotizaciones del distribuidor. El diésel (Bs 20,57) es el precio publicado;
  el rendimiento (18 l/100 km), supuesto.

## 5. Determinismo y límite de soluciones

La búsqueda arranca con `PATH_CHEAPEST_ARC` y mejora con **Guided Local Search** (GLS), que no
termina sola. Cortarla por tiempo haría que el resultado dependa de la velocidad de la máquina. Por
eso se corta por **cantidad de soluciones** (`solution_limit = 5.000`): la búsqueda local de
OR-Tools corre en un solo hilo y es determinista, así que con los mismos datos y parámetros recorre
el mismo camino y entrega el mismo plan en cualquier máquina. Las pruebas lo comprueban corriendo
`build` dos veces y comparando los archivos byte a byte. El límite de tiempo (900 s) queda como red de seguridad; si
alguna vez cortara él, `comparacion.json` lo dice en `solver.corte` y `build` avisa. El corte se
decide contando las soluciones que recorrió la búsqueda, no mirando el reloj: en una máquina lenta
o suspendida, el reloj pasaba el límite aunque la búsqueda hubiera cortado por soluciones, y
`corte` cambiaba sin que cambiara el plan.

Convergencia sobre el escenario publicado (objetivo en minutos: manejo + atención, más la espera
con ventanas; tiempos medidos en una sola máquina, solo como referencia):

| Límite de soluciones | CVRP: objetivo | CVRP: km | CVRP: s | CVRPTW: objetivo | CVRPTW: km | CVRPTW: s |
|---:|---:|---:|---:|---:|---:|---:|
| 200 | 810,95 | 189,8 | 0,6 | 814,27 | 187,5 | 0,9 |
| 500 | 782,27 | 169,8 | 1,5 | 809,33 | 184,3 | 2,1 |
| 1.000 | 782,27 | 169,8 | 3,4 | 796,45 | 176,2 | 4,7 |
| 2.000 | 782,27 | 169,8 | 7,1 | 796,45 | 176,2 | 10,6 |
| **5.000** (el usado) | **782,27** | **169,8** | 17,4 | **796,45** | **176,2** | 26,7 |
| 10.000 | 782,07 | 169,3 | 35,5 | 794,72 | 175,8 | 54,0 |
| 20.000 | 782,07 | 169,3 | 69,9 | 791,92 | 173,7 | 108,0 |

Con 5.000 soluciones el CVRP lleva miles de soluciones sin mejorar; seguir hasta 20.000 lo baja
0,2 minutos (0,03 %) y 0,5 km. Con ventanas la búsqueda todavía encuentra mejoras chicas: a 20.000
baja 4,5 minutos (0,6 %) y 2,5 km, en cuatro veces más tiempo. Ninguna cambia las conclusiones, y
el ahorro con ventanas que se publica queda, si algo, un poco corto. 5.000 es el compromiso entre
eso y que el día normal se resuelva en menos de un minuto. Para otro escenario se elige igual: se
corre `build --limite-soluciones` con valores crecientes hasta que el objetivo deje de moverse.

Se probaron también Tabu Search y Simulated Annealing en el CVRP con 2.000 soluciones: objetivos de
786,3 y 825,1 minutos (171,4 y 196,7 km), peores que los 782,3 minutos (169,8 km) de GLS con el
mismo límite.

## 6. Cuando la flota no alcanza

### 6.1 Disyunciones: entregar lo que entra y decir qué no

`plan_despues(..., disyunciones=True)` agrega, por cada cliente, una disyunción de un solo nodo con
penalidad `P` (`AddDisjunction([i], P)`): el cliente se puede dejar fuera pagando `P`.

```
min   Σ c_ij x_ijk + Σ w_i + F Σ y_k + P · Σ_i z_i       z_i = 1 si el cliente i queda fuera
s.a.  Σ_k Σ_j x_ijk + z_i = 1                ∀ i ∈ V
      (el resto, igual que en § 3 y § 3.1)
```

`P` = diez jornadas (4.800 minutos equivalentes) más el costo fijo de un camión. Sacar un pedido
ahorra, como mucho, la ruta entera de su camión (menos de una jornada): con esa penalidad, entre dos
planes el objetivo prefiere siempre el que deja **menos pedidos** fuera. La penalidad es la misma
para todos (un cliente es un cliente), así que conviene dejar fuera los grandes antes que los chicos.

Que el objetivo lo prefiera no quiere decir que la búsqueda lo encuentre. Arrancando de
`PATH_CHEAPEST_ARC`, que llena los camiones en el orden en que encuentra los arcos, el día de 100
pedidos con 1.000 soluciones dejaba fuera 18, y con 5.000 también: para meter un pedido más hay que
reacomodar las cargas de varios camiones a la vez, y la búsqueda local cambia pocos pedidos por paso. Por eso, con disyunciones, sin recargas y un día que no entra en una vuelta (§ 6.2), la búsqueda
arranca de un **empaquetado**:

1. **Reparto exacto** (`repartir`): si unas cajas entran en `K` camiones de `Q`. Primero la cuenta
   (`Σ q_i > K·Q`: no entran); después, el más grande primero en el primer camión con lugar (*first
   fit decreasing*), que casi siempre alcanza; si no, una búsqueda exhaustiva de mayor a menor que no
   prueba dos camiones con la misma carga, recuerda los estados que ya fallaron y corta cuando el
   lugar útil que queda no alcanza para lo que falta. Solo enteros: el mismo resultado en cualquier
   máquina.
2. **El mayor número de pedidos que entra** (`empaquetar`): si una selección de `k` pedidos entra,
   también entran los `k` más chicos (se cambia cada uno por uno igual o más chico, y ningún camión
   pasa a llevar más). Basta probar los `k` más chicos, desde la cota de la cuenta de capacidad hacia
   abajo; el primero que entra es el máximo. Empates de cajas: entra el de menor índice.
3. **Rutas iniciales** (`rutas_iniciales`): esos pedidos se rutean solos, con las mismas ventanas,
   jornada y límite de soluciones. Si alguno no llegara a tiempo, quedaría fuera.
4. **Búsqueda desde ahí**: `ReadAssignmentFromRoutes` y `SolveFromAssignmentWithParameters`. La
   búsqueda guarda la mejor solución que encuentra, así que nunca termina en un plan peor que aquel
   del que arranca; como cada pedido fuera cuesta más que cualquier ruta, no deja fuera más pedidos
   que el empaquetado. Sí puede cambiar **cuáles**, si así las rutas son más cortas.

En el día publicado, el empaquetado alcanza la cota de la cuenta: entran 84 de 100, los 84 se rutean
dentro de sus ventanas y el plan deja fuera 16 pedidos (183 cajas), el mínimo posible.

Sin disyunciones, un día sin solución no devuelve nada; además, la búsqueda de una primera solución
puede seguir hasta el límite de tiempo (900 s): con el día de 100 pedidos en una vuelta, se lo
comprobó. Con disyunciones el plan siempre existe. **En un día factible da el mismo plan**: en el día
publicado de 64 pedidos, con y sin ventanas, las rutas y el objetivo son idénticos a los del modelo
sin disyunciones con 5.000 soluciones, y las pruebas lo comprueban en escenarios chicos.

### 6.2 Por qué quedó fuera cada pedido

`causa_fuera` clasifica cada pedido fuera de un plan de una vuelta con una regla que se verifica a
mano:

1. **capacidad**: los pedidos que el plan entrega y este no entran juntos en los `K` camiones, se
   repartan como se repartan (`repartir`, § 6.1). No alcanza con que ningún camión del plan tenga
   lugar (`carga_k + q_i > Q` para todo `k`): puede ser que otro reparto de las cargas sí le haga
   lugar, y entonces no es capacidad;
2. **ventana**: entraba en la flota y hay camiones con lugar, pero en ninguno se lo puede meter, en
   ninguna posición de su ruta, sin que alguien (él u otro) se atienda fuera de su ventana o el camión
   vuelva pasadas las 16:00 (saliendo a las 08:00 y esperando si llega antes);
3. **búsqueda**: entraba en la flota y, o había un camión con lugar que llegaba a tiempo, o hacía
   falta reacomodar las cargas para hacerle lugar; la búsqueda, heurística, no lo ubicó. En los
   escenarios publicados no aparece; si apareciera, se informa igual.

Si un plan deja fuera exactamente el mínimo del empaquetado, cada pedido fuera es por capacidad o
por ventana: sumarlo al plan sería entregar un pedido más de los que entran. Si deja fuera más, al
menos uno es por búsqueda.

La **cuenta de capacidad** es la cota que no necesita solver: `faltan = max(0, Σ q_i − K·Q·v)` cajas
con `v` vueltas por camión, que son al menos tantos pedidos como hagan falta para sumarlas sacando
primero los más grandes. Ningún plan deja fuera menos, tenga las ventanas que tenga. El empaquetado
puede quedar por encima de la cota, porque las cajas no se parten (cuatro pedidos de 16 en dos
camiones de 30: la cuenta pide sacar uno y hay que sacar dos); en el día publicado la alcanza.

### 6.3 Segunda vuelta: nodos de recarga

`plan_despues(..., recargas=1)` deja que cada camión vuelva al depósito, cargue de nuevo y salga
otra vez dentro de la jornada. Por cada camión `k` se agrega un **nodo de recarga** en el depósito:

- opcional y sin costo si no se usa (disyunción con penalidad 0);
- solo para su camión (`VehicleVar(r).SetValues([-1, k])`), así cada camión hace a lo sumo dos
  vueltas;
- su atención dura lo que tarda cargar (30 minutos, supuesto) y su tiempo de viaje es el del
  depósito;
- en la dimensión `carga` (cajas entregadas en la vuelta) su tránsito es `−Q` con holgura de `0` a
  `Q`: la carga vuelve a cero. En los clientes y en la salida la holgura es 0.

Así todo queda dentro de las dimensiones de OR-Tools, y la búsqueda local sigue rápida. Se probó
antes la formulación con dos vehículos por camión y la restricción
`fin(vuelta 1) + 30 ≤ inicio(vuelta 2)` agregada al solver: con 100 pedidos tardaba más de 300 s en
1.000 soluciones, contra 10 s de esta.

La medición (`evaluar_vueltas`) recorre las vueltas de cada camión: la primera sale lo más tarde
posible sin atrasar a nadie (§ 4); cada una de las siguientes sale cuando el camión volvió y cargó, o
más tarde si así no atrasa a nadie.

### 6.4 El plan manual con recarga

En un día que no entra en una vuelta, el plan de hoy se ejecuta así (`plan_antes_con_recarga`): las
mismas zonas fijas; dentro de su zona, el chofer va al cliente pendiente más cercano; si su pedido ya
no entra en lo que le queda, vuelve al depósito, carga (30 minutos) y sigue con la misma regla desde
ahí. No tiene límite de jornada (lo que pasa de las 16:00 son horas extra) ni de vueltas: si su zona
no entra en dos, hace una tercera. El día de demanda alta le pasa a un camión, cuya zona suma 197
cajas para 180 en dos vueltas. Ese margen favorece al plan manual frente al optimizado, que hace a
lo sumo dos.

**El día normal la línea base no recarga** (§ 2): sale con cajas de más y deja pedidos sin entregar.
Las dos reglas no son la misma. Con la de esta sección también el día normal, el plan manual entrega
todo, con más vueltas y más costo; `correr_calidad` lo calcula y lo publica como dato de
sensibilidad (`linea_base_con_recarga` en `outputs/calidad.json`; las cifras, en «Límites» del
README). La línea base y la cifra principal no cambian: contra la línea base con recarga el ahorro
sería mayor, así que el publicado es el menor de los dos.

### 6.5 Los tres días

| Día | Pedidos | Regla | Plan manual | Optimizado |
|---|---:|---|---|---|
| Normal | 64 | una vuelta por camión | zonas fijas (§ 2) | CVRPTW (§ 3.1); el recomendado, con 30 minutos de holgura (§ 9) |
| Demanda alta | 100 | hasta dos vueltas por camión | zonas fijas con recarga (§ 6.4) | CVRPTW con recargas y disyunciones (§ 6.1, § 6.3) |
| Sin solución | 100 | una vuelta por camión | zonas fijas (§ 2) | CVRPTW con disyunciones (§ 6.1) |

El día de demanda alta se simula con la misma semilla, la misma flota y las mismas proporciones de
ventanas y de cajas que el normal, con 100 pedidos (unas 1,6 veces). El **día sin solución es ese
mismo día con la regla de hoy, una vuelta por camión**: se explica con una cuenta (más cajas que las
que lleva toda la flota en una vuelta) y es el día en que la decisión importa.

### 6.6 Salidas de recuperación y criterio

Para el día sin solución se comparan cuatro salidas, todas valorizadas con § 4.2 y medidas con § 4.1:

| Salida | Cómo se arma |
|---|---|
| Alquilar camiones | Una vuelta con `K + m` camiones, desde `m = ⌈faltan / Q⌉` (la cuenta de capacidad) hasta que no quede nada fuera. Se pagan los alquilados que salen |
| Segunda vuelta | El plan optimizado del día de demanda alta (§ 6.3): la flota propia |
| Pasar pedidos al día siguiente | Hoy, el plan con disyunciones; los que deja fuera se entregan mañana en rutas propias (un CVRPTW solo con ellos). Es una cota alta: mañana podrían compartir ruta con otros pedidos |
| Ensanchar ventanas | Las ventanas restringidas se abren a toda la jornada, el ensanche máximo: si así no alcanza, ninguno menor alcanza. Las entregas a tiempo se miden contra las ventanas originales |

**Factible**: el plan de hoy respeta la capacidad, las ventanas de la salida y la jornada, y no deja
fuera nada que la salida no decida dejar. **Cumple**: además, entrega **hoy** todos los pedidos,
dentro de la ventana que pidió cada cliente y sin horas extra. Se recomienda **la más barata que
cumple** (empates al boliviano por el orden de la tabla); si ninguna cumple, la más barata factible.
Postergar y ensanchar ventanas no cumplen por definición: piden algo al cliente, y se informan con su
costo para saber cuánto vale pedírselo.

La **sensibilidad** valoriza de nuevo los mismos planes con otros precios (diésel ±25 %, tripulación
al doble y a la mitad, alquiler a la mitad y gratis) y repite la recomendación. No vuelve a resolver
las rutas: mide la decisión, no el ruteo.

### 6.7 Límite de soluciones en los días de 100 pedidos

Los cuatro modelos de 100 pedidos se cortan en **1.000 soluciones** (`LIMITE_SOLUCIONES_DEMANDA`),
no en 5.000, para que `make reproducir` siga en unos tres minutos. Lo mismo, con 2.000 y 5.000
(objetivo en minutos, sin la penalidad de los pedidos fuera; tiempos en una sola máquina, solo como
referencia):

| Modelo (día de 100 pedidos) | 1.000: objetivo · km · fuera · s | 2.000 | 5.000 |
|---|---|---|---|
| Dos vueltas (demanda alta; salida «segunda vuelta») | 1.273,5 · 252,2 · 0 · 5 | 1.271,5 · 248,2 · 0 · 13 | 1.271,5 · 248,2 · 0 · 40 |
| Una vuelta con disyunciones (sin solución) | 981,1 · 202,7 · 16 · 14 | 967,0 · 197,0 · 16 · 31 | 961,5 · 191,9 · 16 · 79 |
| Con 3 camiones de alquiler | 1.176,1 · 242,9 · 0 · 7 | 1.153,6 · 233,1 · 0 · 15 | 1.151,0 · 232,5 · 0 · 39 |
| Ventanas abiertas | 952,2 · 188,5 · 16 · 16 | 952,6 · 188,7 · 16 · 31 | 948,3 · 187,4 · 16 · 75 |
| **Todo el día de demanda** (con los postergados) | **47 s** | 95 s | 240 s |

Los dos modelos de una vuelta que no entran incluyen el empaquetado y el ruteo de sus 84 pedidos
(§ 6.1), con el mismo límite. Por eso, con más soluciones el objetivo no siempre baja: cambia también
el plan del que arranca la búsqueda (las ventanas abiertas suben 0,4 minutos de 1.000 a 2.000).

| Costo de cada salida (Bs por día) | 1.000 (el usado) | 2.000 | 5.000 |
|---|---:|---:|---:|
| Segunda vuelta (recomendada en los tres) | 1.847 | 1.830 | 1.830 |
| Alquilar 3 camiones | 3.541 | 3.489 | 3.485 |
| Pasar 16 pedidos al día siguiente | 1.920 | 1.868 | 1.881 |
| Ensanchar ventanas (no recupera) | (1.380) | (1.381) | (1.373) |

Con 1.000 soluciones la segunda vuelta queda 1 % por encima de su valor con 2.000 o 5.000 (Bs 17
por día), el día sin solución deja fuera 16 pedidos con cualquier límite (el mínimo: el empaquetado
no depende del límite) y la recomendación no cambia. Lo que más se mueve es postergar, porque cambian
qué pedidos quedan fuera y sus rutas del día siguiente: queda entre Bs 38 y Bs 73 por encima de la
segunda vuelta, y no cumple en ningún caso. Ir a 5.000 multiplicaría por cinco el tiempo de
`make reproducir` sin cambiar ninguna conclusión.

Antes de arrancar del empaquetado, la búsqueda dejaba fuera 18 pedidos en una vuelta con los tres
límites, y 19 con las ventanas abiertas y 1.000 soluciones: con la capacidad sola entran 84.

## 7. Detector de consumo anómalo

Para cada unidad `u` y día `t`, el dato es el rendimiento `x_ut` en l/100 km. Con
`R_ut = { x_us : s < t, s sin alerta }` (la historia previa sin alertas de la misma unidad):

```
m_ut   = mediana(R_ut)
MAD_ut = max( mediana(|R_ut − m_ut|), 0,005 · m_ut )
z_ut   = 0,6745 · (x_ut − m_ut) / MAD_ut
alerta_ut  ⇔  z_ut > 3,5          (solo para t ≥ 14: los primeros 14 días arman la historia)
```

- **Por unidad:** cada camión se compara consigo mismo; uno viejo que gasta más no es una alerta.
- **Robusto:** la mediana y la MAD no se mueven con unos pocos días raros, a diferencia de la media
  y la desviación estándar. La constante 0,6745 hace que, con datos normales, `z` se lea como
  desviaciones estándar.
- **Sin contaminar la historia:** un día alertado no entra a `R`, así que un ralentí de dos semanas
  no se vuelve «lo normal» a los pocos días.
- **Una cola:** gastar menos no alerta.
- **El piso de la MAD** (0,5 % de la mediana) evita dividir por cero en una serie plana.
- **Umbral 3,5:** el valor que proponen Iglewicz y Hoaglin (1993, *How to Detect and Handle
  Outliers*) para el z modificado. Se fijó antes de mirar los resultados; la curva de sensibilidad
  muestra el costo de moverlo.

### 7.1 Simulación y evaluación

Cada unidad tiene un rendimiento base `b_u ~ U(30, 38)`, recorre `km_ut ~ N(215, 45)` acotado a
[90, 340] y su rendimiento normal es `b_u · N(1; 0,045)`. Se inyecta:

- **faltante**: en las unidades 3, 6, 10 y 12, de 2 a 3 días desde el día 21, el rendimiento del
  día se multiplica por `U(1,10; 1,45)`;
- **ralentí**: en la unidad 8, los días 49 a 62 se multiplican por 1,17.

Como la simulación conoce el rendimiento sin anomalía, los **litros en juego** son exactos:
`Σ km_ut · (x_ut − x_ut^normal) / 100` sobre los días anómalos. Sobre los días revisados
(`(90 − 14) × 14 = 1.064` días-camión):

- **faltantes detectados**: días de faltante con alerta ese mismo día;
- **días hasta detectar el ralentí**: primer día del ralentí con alerta, contado desde que empieza
  (1 = el mismo día);
- **falsas alarmas**: alertas en días sin anomalía;
- **precisión**: alertas que eran anomalías sobre el total de alertas.

La **curva de sensibilidad** repite todo para umbrales de 2,0 a 6,0 cada 0,25. Se recalcula entera
para cada umbral, porque la historia sin alertas depende del umbral.

### 7.2 CUSUM: alzas chicas y sostenidas

El z robusto compara cada día con la historia: ve un pico de un día, pero un alza de 5 % sostenida
dos semanas (ralentí, un inyector que gotea, un desvío diario) queda dentro de la variación normal
de cada día (±4,5 %) y no lo pasa nunca. Un gráfico de control **CUSUM** de una cola acumula lo
que el z de cada día pasa de una referencia `k` (`combustible.cusum`):

```
S_t  = max(0, S_(t−1) + min(z_t, 3,5) − k)          k = 0,5
alarma_t  ⇔  S_t > h                                 h = 5; tras una alarma, S vuelve a 0
```

- **Sobre el mismo z**: misma mediana, misma MAD y misma historia sin alertas que el detector;
  el CUSUM no estima nada nuevo.
- **z acotado en 3,5**: un pico de un día ya lo marca el z; sin el tope, un faltante dispararía
  también al CUSUM y no agregaría información.
- **`k` y `h` de manual** (Montgomery, *Introduction to Statistical Quality Control*): `k = 0,5`
  apunta a corrimientos de una desviación estándar y `h = 5` da, con datos normales, una falsa alarma
  cada ~465 días. Se fijaron antes de mirar los resultados.
- **Detector combinado** (`con_cusum`): alerta si el z pasa 3,5 **o** si el CUSUM da alarma. Nunca
  pierde una alerta del z.

**Validación con anomalías sembradas** (`combustible.validar`, semilla `SEMILLA + 3`). Para cada
tamaño, 200 series de un camión simulado como los de la flota (§ 7.1): un pico de un día (5 % a 45 %)
en un día al azar desde el 21, o un alza de 14 días (3 % a 25 %) que empieza al azar desde el 31.
Las falsas alarmas se cuentan en otras 200 series limpias (15.200 días-camión). Los dos detectores
ven las mismas series. Se informa, por tamaño, la proporción de anomalías con al menos una alerta
mientras duran y los días hasta la primera.

**Qué no hace.** No separa un alza de combustible de un cambio legítimo (más carga, otra ruta, la
temporada de lluvias): avisa que el camión gasta distinto, y alguien lo revisa. El precio del CUSUM
son más falsas alarmas: en la flota simulada baja la proporción de alertas que eran anomalías (la
precisión; las dos cifras están en la tabla de control del README, junto a lo que se gana en
detección). Si la flota cambia de nivel por una razón conocida, la historia hay que reiniciarla a
mano (una ventana móvil lo haría sola: no se implementó, porque en la simulación no hay cambios
legítimos de nivel contra los que medirla).

## 8. Qué tan bueno es el plan

### 8.1 Heurísticas

El mismo día normal se arma con cuatro métodos sin solver (`heuristicas.py`), sobre el tiempo de
manejo en **segundos enteros** (redondeado hacia arriba, el mayor de los dos sentidos) y con
empates por índice, para que no dependan del último bit de la matriz:

| Método | Qué hace | Capacidad | Ventanas |
|---|---|:---:|:---:|
| Vecino más cercano | Un camión a la vez, siempre al cliente pendiente más cercano que todavía le entra | sí | no |
| Ahorros (Clarke y Wright, 1964) | Una ruta por cliente; une rutas por extremos, de mayor a menor ahorro `c_i0 + c_0j − c_ij`, si la carga entra (versión paralela) | sí | no |
| Ahorros + búsqueda local | 2-opt dentro de cada ruta, mover un cliente y cambiar dos entre rutas, siempre el primer movimiento que acorta, hasta que ninguno acorta | sí | no |
| Inserción (Solomon, 1987, al estilo de I1) | Cada ruta arranca con el pendiente cuya ventana cierra antes; después inserta, en su posición más barata que respeta ventanas, capacidad y jornada, el que más ahorra frente a una ruta propia | sí | sí |

Todos se miden con `evaluar` (§ 4), con ventanas, y se valorizan con § 4.2. Ninguno limita la
cantidad de camiones; en el día publicado todos usan cinco.

### 8.2 Cota inferior

Relajación lineal de la formulación de dos índices del CVRP (Laporte y Nobert, 1983), resuelta con
GLOP, el simplex de OR-Tools (`calidad.cota_inferior`):

```
min   Σ_(i<j) c_ij x_ij
s.a.  Σ_j x_ij = 2                         ∀ i ∈ V          (grado 2 en cada cliente)
      Σ_j x_0j ≥ 2 ⌈Σ q_i / Q⌉                              (salen los camiones que hacen falta)
      Σ_(i∈S, j∉S) x_ij ≥ 2 ⌈q(S) / Q⌉       ∀ S ⊆ V          (cortes de capacidad)
      0 ≤ x_ij ≤ 1,   0 ≤ x_0j ≤ 2
```

- `c_ij` = segundos de manejo **redondeados hacia abajo**, el menor de los dos sentidos: el manejo
  medido de cualquier plan es mayor o igual.
- Los cortes de capacidad son demasiados para escribirlos todos: se agregan por rondas los que la
  solución del momento viola, hasta 50 por ronda y 60 rondas. Candidatos: las componentes conexas
  de la solución sin el depósito y, desde cada cliente, el conjunto que crece sumando al vecino más
  unido. Cada ronda da una cota válida; la del día publicado termina cuando la separación ya no
  encuentra cortes (18 rondas, 555 cortes).
- **Vale** para todo plan que respete la capacidad, use los camiones que use, con o sin ventanas.
  **No vale** para el plan por zonas, que pasa la capacidad.
- **Qué no da.** No es el óptimo: la separación es heurística (una exacta, como la de CVRPSEP, la
  subiría algo) y no mira las ventanas. «+8,7 % sobre la cota» quiere decir que el plan maneja,
  **como mucho**, 8,7 % más que el óptimo: el óptimo está entre la cota y el plan, no se sabe dónde.
  Con ventanas, el óptimo está más arriba que la cota, y la distancia real es como mucho la que se
  informa.
- **De qué plan es cada cifra.** Cada plan se compara con la misma cota. El CVRPTW sin holgura queda
  a +8,7 %; el recomendado (30 minutos de holgura, § 9), a +7,6 %. El +4,3 % es del CVRP sin
  ventanas, que incumple 10 horarios: no dice nada de un plan que los cumple.
- **Comprobado** contra la fuerza bruta (todas las particiones y órdenes) en un caso de seis clientes:
  la cota no pasa al óptimo y queda por encima del 80 % de él.
- **Determinismo.** Las soluciones del simplex se redondean a seis decimales antes de buscar cortes,
  los candidatos se ordenan por violación y por sus clientes, y la cota se publica con un decimal.

## 9. Robustez: tiempos variables y holgura

El plan se arma con tiempos fijos. `robustez.simular` ejecuta el mismo plan (mismas rutas y horas de
salida) en 2.000 días simulados (semilla `SEMILLA + 2`) con:

| Fuente de variación | Distribución (supuesto) | Media |
|---|---|---:|
| Tráfico del día, común a todos los tramos | triangular (0,9; 1,0; 1,2) × el tiempo del tramo | 1,03 |
| Cada tramo, independiente | triangular (0,8; 1,0; 1,5) × | 1,10 |
| Atención de cada cliente | triangular (5; 6; 10) minutos | 7 |

El chofer sigue el plan: sale a la hora prevista, espera si llega antes de que abra el cliente y, si
llega después del cierre, atiende igual (cuenta como tarde) y sigue. Se informa, por parada, la
proporción de días que llega tarde y el atraso del peor de cada diez días; por plan, las entregas
tarde por día (media, cuantil 90 e histograma), los días con alguna tarde y los días en que algún
camión vuelve pasadas las 16:00.

**Holgura.** El mismo CVRPTW se resuelve con cada ventana cerrada 15 y 30 minutos antes (sin cerrar
antes de que abra), con el mismo límite de soluciones; las salidas son las de ese plan, y se simula
contra las ventanas **originales**. Los tres planes se simulan con la misma semilla.

**El plan recomendado** es el de 30 minutos (`HOLGURA_RECOMENDADA_MIN`). No lo elige una regla: es
una decisión tomada mirando esta simulación, y se evalúa con los mismos días simulados con los que
se eligió. Sus rutas, su costo, su ahorro frente a las zonas fijas, su distancia a la cota y sus
tardanzas simuladas van en la clave `recomendado` de `outputs/calidad.json`; el modelo de ruteo es
el de § 3.1, sin cambios.

**Determinismo.** Solo sorteos uniformes (`Generator.random`, exactos a partir de los bits) y la
inversa de la triangular, que usa raíz cuadrada y operaciones básicas, redondeadas igual en cualquier
procesador: no hay exponenciales ni logaritmos de la biblioteca del sistema.

**Qué no hace.** Los factores son supuestos, no medidos: con el GPS de la flota se estiman por
tramo y franja horaria. No hay correlación entre tramos cercanos más allá del factor del día, ni
reacción del chofer (no reordena la ruta si viene atrasado). El plan con 30 minutos de holgura
recorre medio kilómetro más que el plan sin holgura, pero sus rutas duran menos (el objetivo de la
búsqueda es la duración, § 3.1) y cuesta lo mismo. Que dure menos dice que la búsqueda no es exacta
(§ 5: con más soluciones el CVRPTW también baja): todo plan que cumple las ventanas recortadas
cumple las originales, así que con una búsqueda exacta el plan con holgura nunca duraría menos. La
holgura no es gratis en general; aquí es barata.

## 10. El día en el tiempo

`horarios.horario` arma, para cada camión de un plan, sus tramos (manejo, espera y atención) desde
que sale hasta que vuelve, con la ventana y el margen de cada parada (minutos entre el inicio de la
atención y el cierre). `horarios.animacion` da la posición de cada camión cada dos
minutos, interpolada sobre los nodos de la red con el tiempo de cada tramo (`min` del grafo), quieta
en el cliente mientras espera o atiende y en el depósito antes de salir y después de volver. Solo
reordena lo que ya midió `evaluar`; no resuelve nada.

Se arma para dos planes, en `outputs/linea_tiempo.json`: el CVRPTW sin holgura (claves `horario` y
`animacion`, las que ya leía la página) y el recomendado (clave `recomendado`, con su propio
`horario` y `animacion`). El del recomendado se mide contra las ventanas que pidió cada cliente, no
contra las recortadas: el margen que muestra es el que de verdad le queda a cada cierre.
