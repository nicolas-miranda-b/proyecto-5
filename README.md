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
> abnormal diesel use per truck with a robust z-score. Depot, customers, loads,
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

**Combustible: revisar cada día las alertas del detector.** Marca 9 de 11 faltantes simulados el
mismo día y el ralentí desde su primer día, con 4 falsas alarmas en 1.064 días-camión.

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

## Recorrido de 3 minutos

1. **La recomendación y las tablas de arriba** (40 s): qué hacer el día normal y el día que no
   alcanza, en Bs por día y entregas a tiempo.
2. **Los tres días** (40 s), [`docs/img/escenarios.png`](docs/img/escenarios.png): el costo y las
   entregas a tiempo del plan manual (gris) y del optimizado (azul). Mirar dónde cae el gris en el
   panel derecho.
3. **Las salidas del día sin solución** (40 s), [`docs/img/recuperacion.png`](docs/img/recuperacion.png):
   de la más barata que cumple a la que no recupera. La azul es la recomendada.
4. **Las rutas** (30 s), [`docs/img/mapa_rutas.png`](docs/img/mapa_rutas.png): un panel por camión.
   Arriba, el camión con 19 cajas de más del plan por zonas; abajo, el plan recomendado (con
   ventanas) y el camión que queda libre.
5. **El combustible** (20 s), [`docs/img/consumo_U-08.png`](docs/img/consumo_U-08.png): el ralentí
   marcado desde su primer día.
6. **Los límites** (10 s), [más abajo](#límites): qué no está en el modelo.

![Costo del día y entregas a tiempo en los tres días](docs/img/escenarios.png)

![Costo de cada salida del día sin solución](docs/img/recuperacion.png)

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

![Rutas antes y después, un panel por camión](docs/img/mapa_rutas.png)

![Kilómetros, horas en ruta y camiones por plan](docs/img/comparacion_barras.png)

## Validación

Lo comprueban las pruebas (`make check`: 55, en segundos, sobre una grilla de calles chica):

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

## Sensibilidad

**Precios.** La recomendación del día sin solución se repite con el diésel 25 % más caro o más
barato, la tripulación al doble o a la mitad y el alquiler a la mitad: siempre la segunda vuelta. Solo
cambia si el alquiler fuera prácticamente gratis (menos de unos Bs 35 por camión y día). La tabla
completa está en [`outputs/reporte.md`](outputs/reporte.md) y en `outputs/escenarios.json`.

**Límite de soluciones.** El día normal se corta en 5.000 soluciones: el CVRP ya no mejora y con
ventanas seguir hasta 20.000 ahorra 2,5 km. Los días de 100 pedidos se cortan en 1.000 para que
`make reproducir` tarde unos dos minutos; con 5.000 también quedan fuera 16 pedidos, la segunda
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
make reproducir   # build + report + export-web: unos dos minutos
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
`--limite-soluciones-demanda`, `--umbral`, `--semilla`, `--sin-ventanas` y `--sin-demanda`. Ver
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
| `outputs/reporte.md`, `docs/img/*.png` | Reporte completo y figuras |
| `outputs/web/` | Los JSON de la demo (no se versiona) |

### Estructura

```
src/ruteo/
  config.py        semilla, lugares, velocidades y supuestos de costo (con su fuente o rotulados)
  red.py           de OpenStreetMap a un grafo con km y minutos por tramo
  escenario.py     el día simulado y las matrices de tiempo, distancia y geometría
  planes.py        plan por zonas (con y sin recarga), CVRP/CVRPTW con disyunciones y recargas, causas
  costos.py        costo del día en Bs y entregas a tiempo
  demanda.py       demanda alta, el día sin solución, sus salidas y la recomendada
  combustible.py   flota simulada, detector robusto, evaluación y sensibilidad
  salidas.py       build: escribe outputs/
  reporte.py       report: figuras, reporte y bloque de cifras del README
  web.py           export-web: JSON de la página y comparación de claves
  cli.py           python -m ruteo
tests/             pytest con escenarios chicos (una grilla de calles)
docs/metodo.md     formulación del CVRP, de los días que no entran y del detector
data/              red vial de OpenStreetMap y su licencia
```

## Para la página: claves nuevas de `ruteo.json`

`export-web` agrega a `ruteo.json` dos claves, `escenarios` y `recuperacion`, y deja las de hoy con
la misma estructura (lo comprueba `export-web --comparar`, que informa las claves nuevas sin
contarlas como error). Todo es número, texto o booleano; no hay nulos.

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

La demo publicada usa un sorteo anterior del día normal, así que sus cifras difieren un poco de las
de aquí; `make reproducir` deja los JSON actuales en `outputs/web/`.

## Licencia

Código: [MIT](LICENSE), © 2026 Nicolás Miranda Bastos. Red vial: © colaboradores de OpenStreetMap,
[ODbL](https://opendatacommons.org/licenses/odbl/1-0/); las rutas GeoJSON de `outputs/` derivan de
ella y llevan la misma licencia.
