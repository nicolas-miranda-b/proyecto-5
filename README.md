# Ruteo de reparto en Santa Cruz: cuánto cuesta un día y qué hacer cuando la flota no alcanza

[![CI](https://github.com/nicolas-miranda-b/ruteo-reparto/actions/workflows/ci.yml/badge.svg)](https://github.com/nicolas-miranda-b/ruteo-reparto/actions/workflows/ci.yml) · **Demo interactiva:** <https://nicolas-miranda-b.github.io/proyectos/ruteo/>

> **In English.** A portfolio case on last-mile delivery in Santa Cruz de la Sierra, Bolivia, built
> on the city's real road network (OpenStreetMap). On a simulated day of 64 deliveries, routing the
> six trucks with OR-Tools (capacitated VRP with time windows) instead of fixed zones cuts **22 % of
> the kilometres (25 % without time windows), one truck and Bs 242 a day (17 %)** in diesel and crew
> hours, with every customer served inside their time window. On a peak day with 100 orders (722 boxes for 540 of fleet
> capacity per trip) there is **no feasible one-trip plan**: a model with disjunctions, started from
> an exact packing of the boxes, leaves out 16 orders, the fewest any plan can, all of them for
> capacity. Of four ways out, the cheapest one that still serves everyone today and on time is a
> **planned second trip with the same fleet (Bs 1,847 a day)**, against Bs 3,541 for renting the
> three trucks it would take; postponing 16 orders costs more (Bs 1,920) and serves only 84 % on
> time, and widening time windows cannot fix a lack of boxes. The second trip is cheap here because
> the simulated routes are short; with longer ones it would mean overtime. A separate module flags
> abnormal diesel use per truck with a robust z-score. Against classic heuristics and a
> linear-programming lower bound, the OR-Tools plan drives **at most 4.3 % more than the optimum**
> (savings and nearest-neighbour heuristics: 14 % to 30 %). Simulating 2,000 days with variable traffic
> and service times, the recommended plan is late **1.8 times a day**; planning with 30-minute buffers
> cuts that to **0.02 at the same cost**. A CUSUM chart on top of the z-score catches **82 % of
> sustained 5 % fuel increases** (z-score alone: 20 %), at 5.0 instead of 1.9 false alarms per
> 1,000 truck-days. Depot, customers, loads,
> fleet, fuel data and crew and rental costs are **simulated or assumed** and labelled as such; only
> the road network and the diesel price are real. Everything is deterministic and reproducible with
> `make reproducir`.

**Demo:** <https://nicolas-miranda-b.github.io/proyectos/ruteo/> ·
**Código:** `git clone https://github.com/nicolas-miranda-b/ruteo-reparto` ·
**Unidades:** bolivianos (Bs) por día, km y horas; horizonte: **un día de reparto** (08:00 a 16:00),
salvo el combustible (90 días).

---

## La pregunta

Una distribuidora de Santa Cruz (simulada) reparte cada día con 6 camiones de 90 cajas desde el
Parque Industrial. Hoy el reparto se arma a mano: la ciudad se parte en zonas fijas, cada chofer tiene la
suya y va siempre al cliente más cercano. Tres preguntas, con números:

1. **¿Cuánto cuesta un día de reparto y cuánto se paga de más por armarlo así?** En kilómetros,
   diésel, horas de chofer y ayudante, y entregas fuera del horario del cliente.
2. **¿Qué se hace el día que llegan más pedidos de los que entran en la flota?** Alquilar camiones,
   hacer una segunda vuelta, pasar pedidos al día siguiente o pedirles a los clientes más horario.
3. **¿Qué consumos de diésel conviene revisar?** Con el diésel a Bs 20,57 el litro desde el 24 de
   noviembre de 2026 ([Agenda Minera](https://www.agendaminera.com/portal-agenda-minera/noticias-mineras/fencomin-exige-abrogar-decreto-que-elevo-el-diesel-a-bs-2057-y-advierte-riesgo-de-desempleo/)),
   más del doble que hace un año, un faltante de combustible ya no es un detalle.

## La recomendación

**El día normal: planificar las rutas con capacidad y horarios.** El mismo reparto de 64 pedidos
sale con 5 camiones en lugar de 6, recorre 50 km menos, cuesta Bs 242 menos por día (17 %) y
entrega todo dentro del horario de cada cliente; el plan por zonas sale con un camión sobrecargado y
deja 5 pedidos sin entregar a tiempo.

**Y planificarlo con 30 minutos de holgura.** Con tráfico y atenciones que varían como en un día
real (supuestos), el plan publicado llegaría tarde a 1,8 clientes por día, casi siempre a los últimos de
la mañana, que el plan deja a minutos de su cierre. Resolverlo con las ventanas cerradas 30 minutos
antes cuesta lo mismo (Bs 1.222) y baja las entregas tarde a 0,02 por día. Y el plan es bueno de
verdad, no solo mejor que las zonas fijas: maneja a lo sumo 4,3 % más que el óptimo (sin ventanas),
y frente a la mejor heurística que respeta los horarios ahorra Bs 134 por día.

**El día que no alcanza: una segunda vuelta planificada, con la flota propia.** Con 100 pedidos
(722 cajas) y 540 cajas de capacidad en una vuelta, no hay plan de una vuelta que lo entregue todo:
faltan 182 cajas y quedan fuera, como mínimo, 16 pedidos. Que 3 de los 6 camiones vuelvan a cargar y
salgan otra vez entrega los 100 a tiempo, sin horas extra, por Bs 1.847: Bs 18,5 por pedido, algo
menos que los Bs 19,1 de un día normal.
Alquilar cuesta casi el doble, porque un camión no alcanza (hacen falta tres); postergar cuesta más y
deja 16 clientes para mañana; ensanchar horarios no sirve, porque lo que falta son cajas, no horas.
Planificada a mano, la segunda vuelta cuesta Bs 411 más, entrega 24 pedidos tarde y un camión
necesita una tercera vuelta.

La segunda vuelta sale barata porque las vueltas de este día simulado son cortas, de una hora y
media a tres, y el último camión vuelve a las 13:22 con la jornada hasta las 16:00. Con rutas más largas, la
segunda vuelta pasaría a horas extra y la cuenta podría cambiar: con datos reales, se mide.

**Combustible: revisar cada día las alertas del detector, y sumarle un CUSUM.** El z robusto marca
9 de 11 faltantes simulados el mismo día y el ralentí desde su primer día, con 4 falsas alarmas en
1.064 días-camión. Pero un alza de 5 % sostenida dos semanas casi no la ve (20 % de las sembradas);
con un CUSUM encima, 82 %, a cambio de 5,0 falsas alarmas cada 1.000 días en lugar de 1,9.

<!-- cifras:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
Un día de reparto, en bolivianos por día. Flota: 6 camiones de 90 cajas.

| Día | Plan | Costo (Bs/día) | A tiempo | km | Horas en ruta | Camiones (vueltas) | Qué se rompe |
|---|---|---:|---:|---:|---:|---:|---|
| Día normal (64 pedidos, una vuelta por camión) | Manual | 1.464 | 59 de 64 (92 %) | 226,5 | 14,6 | 6 (6) | 19 cajas de más; 3 pedidos no entran en el camión; 2 fuera de su ventana |
|  | Optimizado | 1.222 | 64 de 64 (100 %) | 176,2 | 13,3 | 5 (5) | nada |
| Demanda alta (100 pedidos, hasta dos vueltas por camión) | Manual | 2.258 | 76 de 100 (76 %) | 321,3 | 21,8 | 6 (12) | 24 fuera de su ventana; 6 vueltas de recarga; 1 camión necesita 3 vueltas |
|  | Optimizado | 1.847 | 100 de 100 (100 %) | 252,2 | 19,7 | 6 (9) | nada |
| Sin solución (100 pedidos, una vuelta por camión) | Manual | 1.796 | 63 de 100 (63 %) | 254,9 | 19,8 | 6 (6) | 184 cajas de más; 27 pedidos no entran en el camión; 10 fuera de su ventana |
|  | Optimizado | 1.454 | 84 de 100 (84 %) | 202,7 | 16,3 | 6 (6) | 16 pedidos fuera del plan |

- **Día normal:** el optimizado cuesta Bs 242 menos por día (17 %), entrega los 64 pedidos a tiempo y deja 1 camión en el depósito: unos Bs 72.600 al año en 300 días de reparto. Recorre 50,3 km menos (−22,2 %); sin ventanas, el ahorro en distancia sería de 56,7 km (−25,0 %).
- **Sin solución:** 722 cajas y 540 de capacidad en una vuelta. Faltan 182 cajas: el optimizado deja fuera 16 pedidos, todos por capacidad.

| Salida | Costo (Bs/día) | A tiempo | km | Camiones | ¿Cumple? |
|---|---:|---:|---:|---:|---|
| **Segunda vuelta de la flota propia** (recomendada) | **1.847** | 100 % | 252,2 | 6 | sí |
| Alquilar 3 camiones | 3.541 | 100 % | 242,9 | 9 | sí |
| Pasar 16 pedidos al día siguiente | 1.920 | 84 % | 278,6 | 6 | no: deja pedidos para mañana |
| Ensanchar las ventanas de los clientes | (1.380) | 65 % | 188,5 | 6 | no recupera |

**Recomendada: segunda vuelta de la flota propia**, Bs 1.847 por día, 100 % a tiempo. 3 de 6 camiones vuelven a cargar y salen otra vez; el último vuelve a las 13:22. Alquilar convendría solo si cada camión costara menos de Bs 35 por día (el supuesto es Bs 600).
<!-- cifras:fin -->

> Todo sale de escenarios **simulados** sobre calles reales y de supuestos de costo rotulados como
> tales. Sirve para mostrar el método y el orden de magnitud, no como promesa de ahorro para una
> empresa en particular.

## Galería

Cada figura sale de `make reproducir` (`python -m ruteo report`), con los datos de `outputs/`.

**Los tres días: costo y entregas a tiempo del plan manual (gris) y del optimizado (azul).**
![Costo del día y entregas a tiempo en los tres días](docs/img/escenarios.png)

**El día que no alcanza: cada salida, de la más barata que cumple a la que no recupera.**
![Costo de cada salida del día sin solución](docs/img/recuperacion.png)

**Qué tan bueno es el plan: siete maneras de armar el mismo día contra una cota inferior.** Las
heurísticas que caben en una planilla quedan entre 14 % y 30 % por encima de la cota; OR-Tools, a lo
sumo 4,3 %.
![Manejo de cada método contra la cota inferior](docs/img/metodos.png)

**El día de cada camión, con las atenciones que empiezan a menos de 10 minutos del cierre.**
![Horario de cada camión del plan recomendado](docs/img/gantt.png)

**Robustez: cuánto llega tarde el plan cuando el día no sale como en la planilla, con y sin
holgura.**
![Probabilidad de llegar tarde por parada y entregas tarde por día](docs/img/robustez.png)

**Las rutas: un panel por camión, antes (zonas fijas) y después (el plan recomendado).**
![Rutas antes y después, un panel por camión](docs/img/mapa_rutas.png)

**Combustible: qué detecta cada detector según el tamaño de la anomalía sembrada.**
![Detección según el tamaño de la anomalía](docs/img/deteccion_por_tamano.png)

**Combustible: el z robusto y el CUSUM de la unidad con ralentí.**
![z robusto y CUSUM de U-08](docs/img/control_cusum.png)

## Qué técnica se usa y por qué

| Pregunta | Técnica | Por qué esa |
|---|---|---|
| ¿Cómo se arman las rutas? | CVRP con ventanas horarias en OR-Tools (búsqueda local guiada, cortada por cantidad de soluciones) | Capacidad, horarios y jornada en un mismo modelo; el corte por soluciones da el mismo plan en cualquier máquina |
| ¿Qué pasa el día que no entra? | Disyunciones arrancadas desde un empaquetado exacto, nodos de recarga para la segunda vuelta | El solver devuelve un plan y dice qué queda fuera y por qué, en lugar de no devolver nada |
| ¿Es bueno el plan, o solo mejor que el de hoy? | Heurísticas clásicas (vecino, Clarke y Wright, Solomon) y una **cota inferior** por programación lineal con cortes de capacidad (GLOP) | La cota acota lo que falta para el óptimo sin resolverlo; las heurísticas son una línea base más dura que las zonas fijas |
| ¿Aguanta el plan un día real? | **Simulación de Monte Carlo** de viajes y atenciones (2.000 días) y planes con **holgura** | Un plan con tiempos fijos no dice cuánto riesgo tiene cada parada; la simulación sí, y la holgura lo baja |
| ¿Qué consumos revisar? | z robusto (mediana y MAD) por camión y un **CUSUM** encima, validados con anomalías sembradas | El z ve picos; el CUSUM, alzas chicas y sostenidas. Sembrar anomalías de tamaño conocido mide qué ve cada uno |

## Datos y licencias

### Lo real

| Dato | Fuente y licencia |
|---|---|
| Calles y avenidas de Santa Cruz de la Sierra (3.935 vías; grafo de 23.442 nodos y 24.529 tramos) | © colaboradores de OpenStreetMap, **licencia ODbL**. Detalle en [`data/LEEME.md`](data/LEEME.md) |
| Precio del diésel: Bs 20,57 por litro | Precio publicado desde el 24-nov-2026 ([fuente](https://www.agendaminera.com/portal-agenda-minera/noticias-mineras/fencomin-exige-abrogar-decreto-que-elevo-el-diesel-a-bs-2057-y-advierte-riesgo-de-desempleo/)) |

### Los supuestos

Con nombre en [`src/ruteo/config.py`](src/ruteo/config.py); se reemplazan por lo medido con datos de
un distribuidor.

| Supuesto | Valor | Por qué |
|---|---:|---|
| Velocidad por clase de vía | 45, 35, 28 y 22 km/h | Troncal, primaria, secundaria y terciaria; sin datos de tráfico |
| Rendimiento del camión de reparto | 18 l/100 km | Camión liviano urbano |
| **Hora de chofer** | **Bs 25** | **Supuesto sin fuente**: sueldo de unos Bs 4.000 con ~30 % de aportes, en 208 horas al mes |
| **Hora de ayudante** | **Bs 18** | **Supuesto sin fuente**: sueldo de unos Bs 2.900, igual cálculo |
| Recargo de la hora pasada las 16:00 | doble | Supuesto; se confirma con la planilla y la norma vigente |
| Alquiler de un camión de 90 cajas | Bs 600 por día | Supuesto sin fuente; sin chofer ni combustible |
| Tiempo para volver a cargar un camión | 30 minutos | Supuesto |
| Atención por cliente | 7 minutos | Supuesto |
| Días de reparto al año (solo para anualizar) | 300 | Seis días por semana |

Se paga a chofer y ayudante el **tiempo de reparto**: desde que el camión sale hasta que vuelve por
última vez, con esperas y recargas. El resto de la jornada no se le carga al reparto.

### Los escenarios (simulados)

| Escenario | Qué es | Semilla |
|---|---|---|
| Día normal | 64 pedidos, 430 cajas; ventanas de 08:00 a 11:00 (35 %), de 10:00 a 13:00 (25 %) o libres; de 2 a 12 cajas por pedido | 20261128 |
| Demanda alta | 100 pedidos (unas 1,6 veces), 722 cajas; mismas proporciones, misma flota. Cada camión puede volver a cargar | 20261128 |
| Sin solución | El mismo día de demanda alta con la regla de hoy, **una vuelta por camión**: 722 cajas para 540. Se eligió porque se explica con una cuenta | 20261128 |
| Combustible | Otra flota, no los 6 camiones del reparto: 14 camiones más grandes (de 30 a 38 l/100 km), 90 días, 11 faltantes y dos semanas de ralentí inyectados | 20261129 |

El depósito está en el Parque Industrial; los clientes son puntos de la red, más probables cerca del
centro. No hay datos de ninguna empresa ni datos personales en este repositorio.

## Método

La formulación completa está en [`docs/metodo.md`](docs/metodo.md).

**Ruteo** (`red.py`, `escenario.py`, `planes.py`). La red de OpenStreetMap se vuelve un grafo con km
y minutos por tramo; un Dijkstra por parada da el tiempo, la distancia y la geometría del camino más
rápido entre cada par de puntos. El plan optimizado es un CVRP en OR-Tools (capacidad por camión),
con ventanas horarias (CVRPTW): minimiza la duración de las rutas, esperas incluidas, y cada camión
sale lo más tarde posible sin atrasar a nadie. La búsqueda se corta por cantidad de soluciones, no
por tiempo, para que el resultado sea el mismo en cualquier máquina.

**Costo y servicio** (`costos.py`). Costo del día = diésel + horas de chofer y ayudante (las pasadas
las 16:00, al doble) + alquiler. Entregas a tiempo = pedidos atendidos hoy dentro de la ventana que
pidió el cliente, sobre todos los pedidos del día: un pedido que no entra en un camión sobrecargado,
o que queda fuera del plan, no cuenta.

**Cuando la flota no alcanza** (`demanda.py`, `planes.py`).

- *Disyunciones*: cada pedido se puede dejar fuera con una penalidad mayor que cualquier ahorro de
  ruta. El solver entrega todo lo que entra y declara el resto fuera, en lugar de no devolver nada.
  En un día factible da exactamente el mismo plan que el modelo sin disyunciones.
- *Lo mínimo fuera*: la penalidad sola no alcanza, porque la búsqueda es heurística y, arrancando
  como siempre, dejaba fuera 18 pedidos cuando entran 84. Por eso, si el día no entra, arranca de un
  **empaquetado exacto**: el mayor número de pedidos que entra en la flota (si entran k pedidos
  cualesquiera, entran los k más chicos). La búsqueda nunca termina en un plan peor que aquel del que
  arranca.
- *Por qué quedó fuera*, con una regla verificable: **capacidad** si los pedidos del plan más este no
  entran en la flota, se repartan como se repartan; **ventana** si hay camiones con lugar pero
  ninguno llega a tiempo, lo pongan donde lo pongan en su ruta; **búsqueda** si entraba y la búsqueda
  no lo ubicó.
- *Segunda vuelta*: un nodo de recarga opcional por camión, en el depósito, donde la carga vuelve a
  cero y el camión tarda 30 minutos.
- *Salidas*: alquilar los camiones que falten, segunda vuelta, pasar al día siguiente lo que no entra
  (con el costo de entregarlo mañana) y abrir las ventanas de los clientes. Se recomienda **la más
  barata que cumple**: entrega hoy todos los pedidos, dentro de la ventana de cada cliente, sin pasar
  la capacidad y sin horas extra.

**Combustible** (`combustible.py`). Para cada camión y día, el z robusto
`0,6745 (x − mediana) / MAD` contra su propia historia sin alertas; alerta si pasa 3,5 (Iglewicz y
Hoaglin, fijado de antemano). Un camión viejo que gasta más no es una alerta: se compara consigo
mismo.

## Línea base: el plan manual

El plan de hoy, como regla simple: la ciudad se parte en 6 sectores por ángulo desde la plaza 24 de
Septiembre y cada chofer visita siempre al cliente pendiente más cercano. No mira la capacidad: el
día normal, un sector tiene 109 cajas para un camión de 90. El día de demanda alta, el chofer vuelve
al depósito a cargar cada vez que el próximo pedido ya no le entra, sin tope de vueltas: el camión
cuya zona suma 197 cajas hace tres.

Es una línea base **fácil de superar**: un despachador con experiencia lo hace mejor que zonas fijas.
Frente a sus planes el ahorro sería menor, y cuánto menor solo lo mide un piloto: el 22 % de aquí
(25 % sin ventanas) depende de cuán malo sea el plan de partida.

Las cifras del día normal, solo distancia y tiempo:

| Plan | km | Horas en ruta | Camiones | Ruta más larga | Sobrecargados |
|---|---:|---:|---:|---:|---:|
| Antes: zonas fijas | 226,5 | 14,6 | 6 | 3 h 04 min | 1 (19 cajas de más) |
| Después: CVRP | 169,8 | 13,0 | 5 | 3 h 00 min | 0 |
| **Ahorro** | **56,7 (−25,0 %)** | **1,6 (−11,0 %)** | **1** | | |

Con los horarios de los clientes:

| Plan | km | Horas en ruta | Camiones | Ventanas incumplidas |
|---|---:|---:|---:|---:|
| Antes: zonas fijas | 226,5 | 14,6 | 6 | 2 |
| CVRP que ignora los horarios | 169,8 | 13,0 | 5 | **10** |
| CVRP con ventanas (CVRPTW) | 176,2 | 13,3 | 5 | **0** |

Optimizar sin los horarios reales ahorra kilómetros pero incumple cinco veces más entregas que el
plan de hoy. Con las ventanas en el modelo se cumplen todas y el ahorro sigue siendo de 50,3 km por
día (−22,2 %) y un camión. En diésel solo, los 50,3 km del plan con ventanas son 9,1 litros y Bs 186
por día, unos Bs 55.900 al año en 300 días de reparto; con las horas de chofer y ayudante, el ahorro
es de Bs 242 por día, unos Bs 72.600 al año.

![Kilómetros, horas en ruta y camiones por plan](docs/img/comparacion_barras.png)

## Validación

Lo comprueban las pruebas (`make check`: 76, sobre una grilla de calles chica):

- **Cada pedido una vez o declarado fuera**, en el día de demanda alta con una y con dos vueltas.
- **Capacidad, ventanas y jornada** se respetan en todo lo que se entrega, y cada segunda vuelta
  sale después de que el camión volvió y cargó.
- **Disyunciones en un caso factible**: no dejan nada fuera y dan el mismo plan, con y sin ventanas.
  En el día publicado de 64 pedidos también: mismas rutas y mismo objetivo (se comprobó una vez,
  con 5.000 soluciones).
- **Lo mínimo fuera, contra la fuerza bruta**: el reparto y el empaquetado dan lo mismo que probar
  todas las asignaciones en 40 casos sorteados, y el plan con disyunciones deja fuera exactamente el
  mínimo, también en un caso en que la cuenta de capacidad no se alcanza (cuatro pedidos de 16 cajas
  para camiones de 30). La cuenta es la cota: ningún plan deja fuera menos de las cajas que faltan
  (`cajas − camiones × capacidad`) ni menos pedidos que los que hacen falta para sumarlas. En el
  publicado, la cuenta da 182 cajas y 16 pedidos, y el plan deja fuera 16 (183 cajas): ningún plan
  deja fuera menos.
- **Las causas**: con lo mínimo fuera, todas salen «por capacidad»; un pedido que entraba en un
  camión con lugar, o que entraba reacomodando las cargas, sale «por búsqueda»; un cliente con un
  horario al que nadie llega desde el depósito sale «por ventana».
- **Cada salida de recuperación vuelve factible el plan**: alquiler, segunda vuelta y postergar
  pasan la misma verificación de capacidad, ventanas y jornada. Ensanchar ventanas **no** recupera
  un faltante de capacidad, y la prueba comprueba que lo dice y por qué.
- **Determinismo**: dos corridas de `build` escriben archivos idénticos byte a byte, y dos corridas
  de los días de demanda alta dan los mismos resultados.
- El costo, las horas extra y las entregas a tiempo se recalculan a mano en las pruebas.
- **La cota no pasa al óptimo**: en un caso de seis clientes se prueban todas las particiones y
  órdenes, y la cota queda por debajo del óptimo y por encima del 80 % de él. Todos los planes que
  respetan la capacidad manejan más que la cota.
- **Las heurísticas dan planes válidos** (cada pedido una vez, sin pasar la capacidad; la inserción,
  sin incumplir ventanas) y la búsqueda local nunca empeora el plan del que parte.
- **La simulación de robustez**: con tiempos fijos iguales a los del plan nadie llega tarde; con
  viajes muy lentos, todos los días hay tardanzas; dos corridas con la misma semilla dan lo mismo.
- **El horario y la animación**: los tramos de cada camión son continuos de la salida a la vuelta, y
  mientras atiende el camión está en el nodo de su cliente.
- **El CUSUM** ve un alza de 7 % que el z no ve, vuelve a cero tras cada alarma, no se dispara con un
  pico solo y el detector combinado nunca pierde una alerta del z.
- **El corte de la búsqueda** se informa contando soluciones, no mirando el reloj: un plan cortado
  por soluciones lo dice aunque la máquina sea lenta.

El detector de combustible, contra las anomalías inyectadas (14 camiones, 90 días):

| Medida | Resultado |
|---|---:|
| Faltantes detectados el mismo día | 9 de 11 |
| Ralentí: días hasta la primera alerta | 1 (el mismo día que empieza) |
| Días de ralentí marcados | 11 de 14 |
| Falsas alarmas | 4 en 1.064 días-camión (3,8 cada 1.000) |
| Alertas que eran anomalías | 83 % |
| Litros de más en los días anómalos | 383 (Bs 7.884); 334 de ellos en días alertados |

Los dos faltantes que se escapan son los más chicos: **12 % y 14 %** sobre la mediana de su camión,
cuando el consumo diario de una unidad ya varía ±4,5 % por sí solo.

![Consumo diario de U-08, con el ralentí y sus alertas](docs/img/consumo_U-08.png)

![Consumo diario de U-06, con dos faltantes detectados y uno que se escapa](docs/img/consumo_U-06.png)

### Calidad del plan, robustez y CUSUM

<!-- cifras-calidad:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
**Qué tan bueno es el plan.** El mismo día normal, armado de siete maneras y medido igual. Ningún plan que respete la capacidad maneja menos que la cota (319,9 min): la distancia a ella es lo más que un plan puede estar por encima del óptimo.

| Método | Mira capacidad | Mira ventanas | km | Manejo (min) | Sobre la cota | Fuera de horario | Bs/día |
|---|:---:|:---:|---:|---:|---:|---:|---:|
| Zonas fijas (el plan de hoy) | no | no | 226,5 | 425,5 | pasa la capacidad (19 cajas) | 2 | 1.464 |
| Vecino más cercano con capacidad | sí | no | 220,8 | 414,9 | +29,7 % | 7 | 1.435 |
| Ahorros (Clarke y Wright) | sí | no | 193,8 | 365,7 | +14,3 % | 9 | 1.301 |
| Ahorros + búsqueda local | sí | no | 193,2 | 364,8 | +14,0 % | 9 | 1.298 |
| Inserción con ventanas (Solomon) | sí | sí | 203,7 | 392,6 | +22,7 % | 0 | 1.356 |
| OR-Tools sin ventanas (CVRP) | sí | no | 169,8 | 333,7 | +4,3 % | 10 | 1.189 |
| **OR-Tools con ventanas (CVRPTW)** | sí | sí | 176,2 | 347,8 | +8,7 % | 0 | 1.222 |
| Cota inferior (relajación lineal) | | | | 319,9 | | | |

La mejor heurística que respeta las ventanas (inserción) cuesta Bs 1.356 por día; el plan de OR-Tools, Bs 1.222: Bs 134 menos, frente a una línea base más dura que las zonas fijas.

**Robustez.** El mismo plan en 2.000 días simulados con tráfico y atención variables (supuestos), con y sin holgura:

| Plan | km | Bs/día | Entregas tarde por día | Días con alguna tarde | El peor de cada diez días |
|---|---:|---:|---:|---:|---:|
| Sin holgura (el publicado) | 176,2 | 1.222 | 1,80 | 87 % | 3 |
| 15 min de holgura | 177,0 | 1.226 | 0,42 | 32 % | 1 |
| 30 min de holgura | 176,7 | 1.222 | 0,02 | 2 % | 0 |

**Control de combustible.** El z robusto solo y sumado a un CUSUM, en la flota publicada y en 200 series por tamaño con alzas sembradas de 14 días:

| Detector | Faltantes (flota) | Días de ralentí (flota) | Falsas alarmas (flota) | Alza de 3 % | Alza de 5 % | Alza de 8 % | Alza de 12 % | Alza de 17 % | Alza de 25 % | Falsas cada 1.000 días |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| z robusto (el publicado) | 9 de 11 | 11 de 14 | 4 | 10 % | 20 % | 40 % | 73 % | 97 % | 100 % | 1,9 |
| z robusto + CUSUM | 10 de 11 | 12 de 14 | 11 | 45 % | 82 % | 98 % | 100 % | 100 % | 100 % | 5,0 |
<!-- cifras-calidad:fin -->

La cota no es el óptimo: la búsqueda de cortes es heurística y no mira las ventanas, así que «+8,7 %»
del plan con ventanas es una distancia máxima, no la real. La holgura de 30 minutos sale gratis aquí
porque la búsqueda, cortada en 5.000 soluciones, no es exacta (el plan con holgura resulta incluso un
poco más corto); en general la holgura cuesta algo, y se mide igual. La variabilidad de los tiempos es
un supuesto (§ 9 de [`docs/metodo.md`](docs/metodo.md)).

## Sensibilidad

**Precios.** La recomendación del día sin solución se repite con el diésel 25 % más caro o más
barato, la tripulación al doble o a la mitad y el alquiler a la mitad: siempre la segunda vuelta. Solo
cambia si el alquiler fuera prácticamente gratis (menos de unos Bs 35 por camión y día). La tabla
completa está en [`outputs/reporte.md`](outputs/reporte.md) y en `outputs/escenarios.json`.

**Límite de soluciones.** El día normal se corta en 5.000 soluciones: el CVRP ya no mejora y con
ventanas seguir hasta 20.000 ahorra 2,5 km. Los días de 100 pedidos se cortan en 1.000 para que
`make reproducir` tarde unos tres minutos; con 5.000 también quedan fuera 16 pedidos, la segunda
vuelta cuesta 1 % menos (Bs 1.830) y la recomendación no cambia. Postergar queda por encima de la
segunda vuelta con los tres límites probados, entre Bs 38 y Bs 73 por día; como su costo de mañana
es una cota alta (rutas propias para los postergados), con rutas compartidas la diferencia podría
achicarse, pero postergar igual no cumple. Las tablas de convergencia están en
[`docs/metodo.md`](docs/metodo.md#5-determinismo-y-límite-de-soluciones) (§ 5 y § 6.7).

**Umbral del detector.** Bajar a 3,0 marca un faltante más y dos días más de ralentí, a cambio de 7
falsas alarmas en lugar de 4; subir a 4,5 elimina las falsas alarmas pero deja la mitad del ralentí
sin marcar.

![Detectado contra falsas alarmas para cada umbral](docs/img/sensibilidad_umbral.png)

## Límites

- **Grafo no dirigido.** El extracto de OpenStreetMap no trae el sentido de las calles ni los giros
  prohibidos: el modelo puede ir en contramano. Las distancias reales serían algo mayores para todos
  los planes.
- **Velocidades supuestas y sin tráfico.** Un tiempo por clase de vía, igual a las 8 que a las 12.
- **Solo vías principales.** Cada cliente se ubica en el nodo más cercano de una avenida o calle
  principal; el último tramo hasta la puerta no se cuenta.
- **El plan manual es una regla simple.** Ver la línea base: el ahorro frente a un despachador real
  es menor.
- **Costos supuestos.** Las horas de chofer y ayudante, el recargo y el alquiler no tienen fuente:
  cambian el monto, no la recomendación dentro de los rangos probados.
- **Un día por escenario.** El ahorro y el día que no alcanza cambian con los pedidos; con datos
  reales se mide sobre semanas. Postergar se valoriza con rutas propias al día siguiente (una cota
  alta): si mañana es un día normal, deja solo 110 cajas libres y los postergados son 183.
- **Rutas cortas.** Las vueltas del día de demanda alta duran de una hora y media a tres, en una
  jornada de ocho: la segunda vuelta entra casi gratis. Con rutas más largas o una jornada más corta,
  haría horas extra, y alquilar o postergar podría convenir.
- **Optimizado, no óptimo.** OR-Tools da muy buenas rutas, sin garantía de óptimo. Cuántos pedidos
  quedan fuera sí es el mínimo, porque el empaquetado es exacto; la causa «búsqueda» existe para un
  plan que deja fuera un pedido que entraba (en lo publicado, no pasa).
- **Un tipo de camión y un depósito.** Capacidad en cajas, sin peso ni volumen; el optimizado hace a
  lo sumo dos vueltas por camión y el manual, las que necesite.
- **Dos flotas simuladas.** El reparto usa 6 camiones livianos (18 l/100 km) y el control de
  combustible, 14 camiones más grandes (de 30 a 38 l/100 km): son dos ejemplos aparte y sus cifras no
  se suman.
- **Optimizado, a lo sumo 4,3 % del óptimo.** Es lo que dice la cota inferior sin ventanas; con
  ventanas la cota no las mira y la distancia real al óptimo es menor que el 8,7 % que se informa.
- **Robustez con tiempos supuestos.** El tráfico y la atención se simulan con triangulares elegidas
  a mano; con el GPS de la flota se miden por tramo y por hora. El chofer de la simulación no
  reordena la ruta si viene atrasado.
- **El CUSUM avisa más.** Ve alzas de 5 % que el z no ve, a cambio de más falsas alarmas (en la flota
  publicada, 11 en lugar de 4). No separa un desperfecto de un cambio legítimo de carga o de ruta.
- **Combustible: solo el consumo del día.** El detector no ve faltantes chicos (menos de ~15 % de un
  día) ni separa un faltante de un día de mucho tráfico o carga. Las anomalías son inyectadas: la
  evaluación mide el método, no un hallazgo.

## Con datos de un distribuidor real

Lo mismo, sobre la operación real, en un piloto de 4 a 6 semanas en un centro de distribución:

| Para | Hace falta | Qué cambia en el modelo |
|---|---|---|
| Rutas del día | Pedidos con dirección (o coordenadas) y cajas, peso o volumen | Clientes y cargas reales en lugar del escenario simulado |
| Costo del día | Planilla de choferes y ayudantes, régimen de horas extra y cotizaciones de alquiler | Los supuestos de `config.py` reemplazados por lo pagado |
| Días que no alcanzan | El historial de pedidos por día | Cuántos días al año pasan de la capacidad, y el costo de cada salida en cada uno |
| Tiempos de viaje | Exportación del GPS de la flota | Velocidades por tramo y franja horaria; atención y recarga medidas |
| Horarios | Ventanas de recepción de cada cliente, y cuáles aceptan cambiarlas | Ventanas reales en el CVRPTW (ya soportado) |
| Flota | Tipos de camión, capacidad y costo por día | Capacidades distintas por camión y costo fijo real (ya soportado) |
| Red | OpenStreetMap completo, o un motor como OSRM o Valhalla con perfil de camión | Sentidos, giros y restricciones de peso |
| Combustible | Tickets de carga (fecha, hora, litros) y km del odómetro o GPS | Detector sobre litros reales; conciliación de litros cargados contra km recorridos |
| Faltantes chicos | Sensor de nivel de tanque o lectura de CAN | Caídas de nivel con el motor apagado |

El resultado es un plan de rutas diario, con la salida recomendada el día que no alcanza; un tablero
de costo por día y por pedido, kilómetros, entregas a tiempo y consumo por unidad; y una lista diaria
de cargas para revisar. El valor se mide contra una línea base de las semanas previas.

## Cómo reproducir

Requiere Python 3.12. Las dependencias tienen versión fija en `pyproject.toml`.

```bash
git clone https://github.com/nicolas-miranda-b/ruteo-reparto
cd ruteo-reparto
python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
make check        # ruff (lint y formato), mypy estricto y pytest: unos 20 segundos
make reproducir   # build + report + export-web: unos tres minutos
```

O paso a paso:

```bash
.venv/bin/python -m ruteo build        # outputs/: rutas, comparación, escenarios, combustible y resumen
.venv/bin/python -m ruteo report       # docs/img/*.png, outputs/reporte.md y el bloque de cifras del README
.venv/bin/python -m ruteo export-web   # outputs/web/ruteo.json y combustible.json para la página
.venv/bin/python -m ruteo export-web --comparar ruta/a/public/demos   # además, ¿la página los puede leer?
```

`build` acepta otros escenarios: `--clientes`, `--camiones`, `--capacidad`, `--servicio-min`,
`--costo-fijo-camion`, `--limite-soluciones`, `--clientes-demanda-alta`,
`--limite-soluciones-demanda`, `--umbral`, `--semilla`, `--sin-ventanas`, `--sin-demanda`,
`--sin-calidad`, `--dias-robustez` y `--replicas-validacion`. Ver
`python -m ruteo build --help`. `report` regenera el bloque de cifras del README solo cuando lee las
salidas de siempre (`outputs/`), o con `--readme`.

**Las cifras son reproducibles.** Todo lo simulado sale de una semilla fija y la búsqueda de OR-Tools
se corta por cantidad de soluciones (5.000 el día normal, 1.000 los de 100 pedidos), no por tiempo:
con los mismos datos recorre siempre el mismo camino y da el mismo plan en cualquier máquina. Dos
corridas de `make reproducir` escriben `outputs/` idénticos byte a byte.

### Qué escribe cada comando

| Archivo | Contenido |
|---|---|
| `outputs/rutas_antes.geojson`, `rutas_despues.geojson`, `rutas_despues_ventanas.geojson` | Rutas del día normal sobre la red, depósito y clientes. GitHub los muestra como mapa |
| `outputs/comparacion.json` | El día normal: escenario, clientes y cada plan con sus rutas, cargas, llegadas y ahorros |
| `outputs/escenarios.json` | Los tres días con el plan manual y el optimizado (costo, entregas, rutas por vuelta), los pedidos fuera con su causa, las salidas, la recomendada y la sensibilidad |
| `outputs/escenarios.csv`, `recuperacion.csv`, `pedidos_fuera.csv` | Lo mismo en tablas: un plan por fila, una salida por fila, un pedido fuera por fila |
| `outputs/combustible_diario.csv`, `combustible_alertas.csv`, `combustible_sensibilidad.csv` | Los 90 días de cada unidad, los días alertados y cada umbral |
| `outputs/resumen.json` | Las cifras principales y los supuestos |
| `outputs/calidad.json` | El día normal con cada método contra la cota inferior, y la robustez del plan con y sin holgura (por plan y por parada) |
| `outputs/linea_tiempo.json` | El horario de cada camión del plan recomendado (tramos de manejo, espera y atención) y su animación cada dos minutos |
| `outputs/combustible_control.json` | El CUSUM de cada unidad, los dos detectores sobre la flota y la validación con anomalías sembradas |
| `outputs/reporte.md`, `docs/img/*.png` | Reporte completo y figuras |
| `outputs/web/` | Los JSON de la demo (no se versiona) |

### Estructura

```
src/ruteo/
  config.py        semilla, lugares, velocidades y supuestos de costo (con su fuente o rotulados)
  red.py           de OpenStreetMap a un grafo con km y minutos por tramo
  escenario.py     el día simulado y las matrices de tiempo, distancia y geometría
  planes.py        plan por zonas (con y sin recarga), CVRP/CVRPTW con disyunciones y recargas, causas
  heuristicas.py   vecino más cercano, Clarke y Wright, búsqueda local e inserción con ventanas
  calidad.py       los métodos contra la cota inferior (relajación lineal con cortes de capacidad)
  robustez.py      días simulados con tiempos variables y planes con holgura
  horarios.py      el horario de cada camión y los pasos de la animación
  costos.py        costo del día en Bs y entregas a tiempo
  demanda.py       demanda alta, el día sin solución, sus salidas y la recomendada
  combustible.py   flota simulada, detector robusto, CUSUM, evaluación, validación y sensibilidad
  salidas.py       build: escribe outputs/
  reporte.py       report: figuras, reporte y bloque de cifras del README
  galeria.py       report: figuras y cifras de la calidad, la robustez y el CUSUM
  web.py           export-web: JSON de la página y comparación de claves
  cli.py           python -m ruteo
tests/             pytest con escenarios chicos (una grilla de calles)
docs/metodo.md     formulación del CVRP, de los días que no entran, del detector y de los métodos nuevos
data/              red vial de OpenStreetMap y su licencia
```

## Para la página: claves nuevas de `ruteo.json` y `combustible.json`

`export-web` agrega a `ruteo.json` cinco claves (`escenarios`, `recuperacion`, `metodos`,
`robustez` y `dia_en_el_tiempo`) y a `combustible.json` dos (`cusum` y `validacion`), y deja las de
hoy con la misma estructura (lo comprueba `export-web --comparar`, que informa las claves nuevas sin
contarlas como error). Todo es número, texto o booleano; los únicos nulos posibles son
`sobre_cota_pct` del plan por zonas (pasa la capacidad: la cota no vale para él) y una demora de
`validacion` si un detector no detectó ninguna anomalía de ese tamaño (en lo publicado, no pasa).

`despues` es el plan recomendado, el optimizado **con ventanas** (CVRPTW, las rutas de
`rutas_despues_ventanas.geojson`), y `ahorro` es `antes` menos ese plan: 50,3 km por día (−22,2 %).
El CVRP sin ventanas, que ahorra 56,7 km (−25,0 %) pero incumple 10 horarios, no se publica en la
página; sus cifras están en `outputs/comparacion.json`.

```ts
type Plan = {
  km: number; horas: number;            // km y horas en ruta del día
  camiones: number; vueltas: number;    // camiones que salen y salidas del depósito
  costo_bs: number;                     // Bs por día: diésel + chofer y ayudante + alquiler
  a_tiempo_pct: number;                 // 0 a 100, sobre los pedidos del día
  a_tiempo: number; entregados: number; no_entregados: number;
  cajas_de_mas: number; horas_extra: number;
  completo: boolean;                    // entrega todo hoy sin pasar la capacidad
}
type Dia = {
  nombre: string; regla: string;        // p. ej. "una vuelta por camión"
  pedidos: number; cajas: number;
  capacidad_flota: number;              // cajas que la flota lleva con las vueltas de la regla
  faltan_cajas: number;                 // la cuenta de capacidad; 0 si entra
  manual: Plan; optimizado: Plan;
}
type Salida = {
  clave: "alquiler" | "segunda_vuelta" | "postergar" | "ventanas";
  nombre: string; nota: string;         // nota: una o dos frases para mostrar
  factible: boolean; cumple: boolean;
  km: number; horas: number; camiones: number;
  costo_bs: number;                     // con postergar, incluye las rutas del día siguiente
  a_tiempo_pct: number;
}
// Lo que se suma a ruteo.json:
escenarios: { normal: Dia; demanda_alta: Dia; sin_solucion: Dia }
recuperacion: {
  escenario: "sin_solucion"; faltan_cajas: number; pedidos_fuera: number;
  salidas: Salida[];                    // en el orden de "clave" de arriba
  recomendada: Salida["clave"] | "";    // "" si ninguna cumple ni es factible
}
```

```ts
// Lo que se suma a ruteo.json (minutos desde las 08:00; Bs por día):
metodos: {
  cota_manejo_min: number;              // cota inferior del manejo del día
  planes: {                             // del más simple al recomendado ("cvrptw")
    clave: "zonas" | "vecino" | "ahorros" | "ahorros_local" | "insercion" | "cvrp" | "cvrptw";
    nombre: string; mira_capacidad: boolean; mira_ventanas: boolean;
    km: number; manejo_min: number; camiones: number; cajas_de_mas: number;
    ventanas_incumplidas: number; a_tiempo: number; pedidos: number; costo_bs: number;
    sobre_cota_pct: number | null;      // % por encima de la cota; null si pasa la capacidad
  }[];
}
robustez: {
  dias_simulados: number;
  holguras_min: number[];               // [0, 15, 30]: 0 es el plan publicado
  planes: {                             // en el orden de holguras_min
    holgura_min: number; km: number; camiones: number; costo_bs: number;
    tardias_media: number;              // entregas tarde por día, en promedio
    p_alguna_tarde_pct: number;         // días con al menos una tarde (0 a 100)
    tardias_p90: number;                // entregas tarde del peor de cada diez días
    histograma_tardias: number[];       // días con 0, 1, 2… entregas tarde
  }[];
  paradas: {                            // del plan publicado, en orden de ruta
    cliente: number; camion: number; orden: number;
    margen_min: number;                 // cierre de la ventana menos inicio planificado
    p_tarde_pct: number[];              // % de días que llega tarde, en el orden de holguras_min
  }[];
}
dia_en_el_tiempo: {
  horario: {                            // un elemento por camión del plan publicado
    camion: number; vuelta: number; sale_min: number; vuelve_min: number; carga: number;
    paradas: { cliente: number; cajas: number; llega_min: number; inicia_min: number;
               termina_min: number; ventana_min: [number, number]; margen_min: number }[];
    tramos: { tipo: "manejo" | "espera" | "atencion"; inicio_min: number; fin_min: number }[];
  }[];
  animacion: {
    inicio_min: number; paso_min: number; pasos: number;
    camiones: { camion: number;
                pos: [number, number][];  // [lon, lat] en cada paso (el depósito si no salió o ya volvió)
                estado: number[] }[];     // 0 depósito, 1 maneja, 2 espera, 3 atiende
  };
}
// Lo que se suma a combustible.json:
cusum: {
  k: number; h: number;                 // referencia y umbral del CUSUM (0,5 y 5)
  unidades: { unidad: string; s: number[]; alarma: number[] }[];  // 90 días; s = 0 en el calentamiento
  flota: { z: Evaluacion; z_cusum: Evaluacion };  // faltantes, ralentí y falsas alarmas de cada detector
}
validacion: {
  replicas: number; duracion_alza_dias: number;
  picos: Tasa[]; alzas: Tasa[];         // por tamaño de la anomalía sembrada
  falsas_por_mil_dias: { z: number; z_cusum: number };
}
type Tasa = { magnitud_pct: number; z_pct: number; z_cusum_pct: number;
              demora_z_dias: number | null; demora_z_cusum_dias: number | null };
```

La demo publicada usa un sorteo anterior del día normal, así que sus cifras difieren un poco de las
de aquí; `make reproducir` deja los JSON actuales en `outputs/web/`.

## Licencia

Código: [MIT](LICENSE), © 2026 Nicolás Miranda Bastos. Red vial: © colaboradores de OpenStreetMap,
[ODbL](https://opendatacommons.org/licenses/odbl/1-0/); las rutas GeoJSON de `outputs/` derivan de
ella y llevan la misma licencia.
