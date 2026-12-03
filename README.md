# Ruteo de reparto en Santa Cruz: cuánto cuesta un día y qué hacer cuando la flota no alcanza

[![CI](https://github.com/nicolas-miranda-b/ruteo-reparto/actions/workflows/ci.yml/badge.svg)](https://github.com/nicolas-miranda-b/ruteo-reparto/actions/workflows/ci.yml) · **Demo interactiva:** <https://nicolas-miranda-b.github.io/proyectos/ruteo/>

<!-- titular:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
**La decisión.** Planificar el día normal (64 pedidos, simulado) con rutas optimizadas con capacidad y horarios y **30 minutos de holgura**: el reparto sale con 5 camiones en lugar de 6, recorre 49,8 km menos (−22,0 %) y cuesta **Bs 242 menos por día (17 %)** que el plan por zonas fijas, y llega tarde 0,02 veces por día en 2.000 días simulados con tráfico y atención variables. El mismo modelo sin holgura cumple 64 de 64 horarios en el papel y llega tarde 1,80 veces por día, al mismo costo.

| Plan del día normal | Camiones | km | Bs por día | A tiempo en el plan | Entregas tarde por día, simulado | Manejo sobre la cota |
|---|---:|---:|---:|---:|---:|---:|
| Hoy: zonas fijas | 6 | 226,5 | 1.464 | 59 de 64 | no se simuló | pasa la capacidad |
| Optimizado sin holgura (el paso anterior) | 5 | 176,2 | 1.222 | 64 de 64 | 1,80 (alguna en el 87 % de los días) | como mucho +8,7 % |
| **Optimizado con 30 min de holgura (el recomendado)** | **5** | **176,7** | **1.222** | **64 de 64** | **0,02 (alguna en el 2 % de los días)** | **como mucho +7,6 %** |

**Además.** El día de 100 pedidos, que no entra en una vuelta por camión: **segunda vuelta de la flota propia**, Bs 1.847 por día, contra Bs 3.541 de alquilar 3 camiones. Combustible: un CUSUM sobre el z robusto detecta 82 % de las alzas sostenidas de 5 % (el z solo, 20 %); a cambio, en la flota simulada la precisión baja de 83 % a 67 %. Calles reales (OpenStreetMap); pedidos, flota, costos de tripulación y variabilidad de los tiempos, simulados o supuestos. «Sobre la cota» es lo más que el plan puede manejar por encima del óptimo.

> **In English.** Delivery routing in Santa Cruz de la Sierra, Bolivia, on the real road network (OpenStreetMap); orders, fleet, costs and travel-time variability are simulated or assumed. **Recommended for a 64-order day: OR-Tools routes with capacity and time windows, planned with 30-minute buffers:** 5 trucks instead of 6, 49.8 km less (−22.0 %) and **Bs 242 a day less (17 %)** than fixed zones, at most 7.6 % above a lower bound on driving time, and late 0.02 times a day over 2,000 simulated days (1.80 without buffers, at the same cost). When 100 orders do not fit in one trip per truck: **a planned second trip with the same fleet (Bs 1,847 a day)**, against Bs 3,541 for renting 3 trucks. Fuel: a CUSUM on a robust z-score catches 82 % of sustained 5 % increases (z-score alone: 20 %), while precision drops from 83 % to 67 %.
<!-- titular:fin -->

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

<!-- recomendacion-dia-normal:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
**El día normal: rutas optimizadas con capacidad y horarios, planificadas con 30 minutos de holgura.** El mismo reparto de 64 pedidos sale con 5 camiones en lugar de 6, recorre 49,8 km menos y cuesta Bs 242 menos por día (17 %). El plan por zonas pasa la capacidad en 19 cajas y deja 5 pedidos sin entregar a tiempo.

**Por qué con holgura.** El paso anterior es el mismo modelo sin holgura. En el plan cumple 64 de 64 horarios, pero 4 atenciones empiezan a menos de 10 minutos del cierre de su ventana. Con tráfico y atenciones que varían como en un día real (supuestos; 2.000 días simulados) llega tarde 1,80 veces por día, y alguna entrega llega tarde en el 87 % de los días. Resuelto con las ventanas cerradas 30 minutos antes, cuesta lo mismo (Bs 1.222), recorre 176,7 km en lugar de 176,2 y llega tarde 0,02 veces por día (alguna en el 2 % de los días). Ese es el plan recomendado, y el que se publica para la página en la clave `recomendado`.

**Qué tan bueno es.** No solo es mejor que las zonas fijas: contra una cota inferior del manejo, el plan recomendado está como mucho 7,6 % por encima del óptimo (el plan sin holgura, 8,7 %). Un CVRP que ignora los horarios queda a 4,3 % de la cota, pero incumple 10 ventanas: no es un plan que se pueda entregar. Frente a la mejor heurística que respeta los horarios, el recomendado ahorra Bs 134 por día.
<!-- recomendacion-dia-normal:fin -->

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

<!-- recomendacion-combustible:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
**Combustible: revisar cada día las alertas del detector, y sumarle un CUSUM sabiendo lo que cuesta.** El z robusto marca 9 de 11 faltantes simulados el mismo día y el ralentí desde su primer día, con 4 falsas alarmas en 1.064 días-camión. Pero un alza de 5 % sostenida 14 días casi no la ve (20 % de las sembradas); con un CUSUM encima, 82 %. El costo, en la misma flota simulada: 11 falsas alarmas en lugar de 4 (10,3 cada 1.000 días-camión en lugar de 3,8), y la precisión (alertas que eran anomalías) pasa de 83 % a 67 %.
<!-- recomendacion-combustible:fin -->

<!-- cifras:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
Un día de reparto, en bolivianos por día. Flota: 6 camiones de 90 cajas.

| Día | Plan | Costo (Bs/día) | A tiempo en el plan | km | Horas en ruta | Camiones (vueltas) | Qué se rompe |
|---|---|---:|---:|---:|---:|---:|---|
| Día normal (64 pedidos, una vuelta por camión) | Manual | 1.464 | 59 de 64 (92 %) | 226,5 | 14,6 | 6 (6) | 19 cajas de más; 3 pedidos no entran en el camión; 2 fuera de su ventana |
|  | Optimizado sin holgura (el paso anterior) | 1.222 | 64 de 64 (100 %) | 176,2 | 13,3 | 5 (5) | nada en el plan; simulado, 1,80 entregas tarde por día |
|  | **Optimizado con 30 min de holgura (el recomendado)** | **1.222** | 64 de 64 (100 %) | 176,7 | 13,2 | 5 (5) | nada en el plan; simulado, 0,02 entregas tarde por día |
| Demanda alta (100 pedidos, hasta dos vueltas por camión) | Manual | 2.258 | 76 de 100 (76 %) | 321,3 | 21,8 | 6 (12) | 24 fuera de su ventana; 6 vueltas de recarga; 1 camión necesita 3 vueltas |
|  | Optimizado | 1.847 | 100 de 100 (100 %) | 252,2 | 19,7 | 6 (9) | nada |
| Sin solución (100 pedidos, una vuelta por camión) | Manual | 1.796 | 63 de 100 (63 %) | 254,9 | 19,8 | 6 (6) | 184 cajas de más; 27 pedidos no entran en el camión; 10 fuera de su ventana |
|  | Optimizado | 1.454 | 84 de 100 (84 %) | 202,7 | 16,3 | 6 (6) | 16 pedidos fuera del plan |

- **Día normal:** el plan recomendado (el optimizado con 30 min de holgura) cuesta Bs 242 menos por día que el manual (17 %), entrega 64 de 64 pedidos a tiempo en el plan y deja 1 camión en el depósito: unos Bs 72.600 al año en 300 días de reparto. Recorre 49,8 km menos (−22,0 %); el optimizado sin holgura, 50,3 km menos (−22,2 %), y un CVRP que ignora los horarios, 56,7 km menos (−25,0 %). En 2.000 días simulados con tráfico y atención variables (supuestos), el recomendado llega tarde 0,02 veces por día y el optimizado sin holgura, 1,80.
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

**Qué tan bueno es el plan: cada manera de armar el mismo día contra una cota inferior.** El plan
recomendado queda mucho más cerca de la cota que las heurísticas que caben en una planilla. El CVRP
sin ventanas queda todavía más cerca, pero incumple horarios: su distancia a la cota no es la del
plan que se recomienda.
![Manejo de cada método contra la cota inferior](docs/img/metodos.png)

**El día de cada camión, sin holgura y con la holgura del plan recomendado.** En rojo, las
atenciones que empiezan a menos de 10 minutos del cierre de la ventana.
![Horario de cada camión del plan sin holgura y del recomendado](docs/img/gantt.png)

**Robustez: cuánto llega tarde el plan cuando el día no sale como en la planilla, con y sin
holgura.**
![Probabilidad de llegar tarde por parada y entregas tarde por día](docs/img/robustez.png)

**Las rutas: un panel por camión, antes (zonas fijas) y después (el plan recomendado, con
holgura).**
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
| ¿Aguanta el plan un día real? | **Simulación de Monte Carlo** de viajes y atenciones (2.000 días) y planes con **holgura** | Un plan con tiempos fijos no dice cuánto riesgo tiene cada parada; la simulación sí, y la holgura lo baja: por eso el plan recomendado es el de holgura |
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

**El plan recomendado** (`robustez.py`). Es ese mismo CVRPTW resuelto con la ventana de cada cliente
cerrada 30 minutos antes (la holgura), con las horas de salida de ese plan, y medido contra las
ventanas que pidió el cliente. El CVRPTW sin holgura queda como el paso anterior: es el plan de las
claves `despues` y `ahorro` de la página, que no cambian.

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

Estas dos tablas y la figura son del optimizado **sin holgura**, el paso anterior. El plan
recomendado le suma la holgura: sus cifras están en la tabla del principio y en
[Calidad del plan, robustez y CUSUM](#calidad-del-plan-robustez-y-cusum).

![Kilómetros, horas en ruta y camiones por plan](docs/img/comparacion_barras.png)

## Validación

Lo comprueban las pruebas (`make check`: 83, sobre una grilla de calles chica):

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
- **El plan recomendado**: medido con las ventanas que pidió cada cliente da las mismas llegadas y
  esperas que con las recortadas, y ninguna atención empieza a menos de la holgura del cierre; sus
  rutas, su costo y sus tardanzas son los del plan con esa holgura en la tabla de robustez; y las
  claves que la página ya lee salen idénticas, se calcule o no el plan recomendado.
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
**Qué tan bueno es el plan.** El mismo día normal, armado con cada método y medido igual. Ningún plan que respete la capacidad maneja menos que la cota (319,9 min): la distancia a ella es lo más que un plan puede estar por encima del óptimo.

| Método | Mira capacidad | Mira ventanas | km | Manejo (min) | Sobre la cota | Fuera de horario | Bs/día |
|---|:---:|:---:|---:|---:|---:|---:|---:|
| Zonas fijas (el plan de hoy) | no | no | 226,5 | 425,5 | pasa la capacidad (19 cajas) | 2 | 1.464 |
| Vecino más cercano con capacidad | sí | no | 220,8 | 414,9 | +29,7 % | 7 | 1.435 |
| Ahorros (Clarke y Wright) | sí | no | 193,8 | 365,7 | +14,3 % | 9 | 1.301 |
| Ahorros + búsqueda local | sí | no | 193,2 | 364,8 | +14,0 % | 9 | 1.298 |
| Inserción con ventanas (Solomon) | sí | sí | 203,7 | 392,6 | +22,7 % | 0 | 1.356 |
| OR-Tools sin ventanas (CVRP) | sí | no | 169,8 | 333,7 | +4,3 % | 10 | 1.189 |
| OR-Tools con ventanas (CVRPTW) | sí | sí | 176,2 | 347,8 | +8,7 % | 0 | 1.222 |
| **OR-Tools con ventanas y 30 min de holgura (el recomendado)** | sí | sí | 176,7 | 344,1 | +7,6 % | 0 | 1.222 |
| Cota inferior (relajación lineal) | | | | 319,9 | | | |

La mejor heurística que respeta las ventanas (inserción) cuesta Bs 1.356 por día; el plan recomendado, Bs 1.222: Bs 134 menos, frente a una línea base más dura que las zonas fijas.

La cota no es el óptimo: su búsqueda de cortes es heurística y no mira las ventanas, así que el «+7,6 %» del plan recomendado es una distancia máxima: el plan maneja como mucho 7,6 % más que el óptimo. El +4,3 % del CVRP sin ventanas no se le puede atribuir: ese plan incumple 10 horarios.

**Robustez.** Cada plan en 2.000 días simulados con tráfico y atención variables (supuestos). Los planes con holgura se resuelven con las ventanas cerradas antes y se miden con las que pidió cada cliente:

| Plan | km | Horas en ruta | Bs/día | Objetivo de la búsqueda (min) | Entregas tarde por día | Días con alguna tarde | El peor de cada diez días |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sin holgura (el paso anterior) | 176,2 | 13,3 | 1.222 | 796,45 | 1,80 | 87 % | 3 |
| 15 min de holgura | 177,0 | 13,3 | 1.226 | 796,93 | 0,42 | 32 % | 1 |
| **30 min de holgura (el recomendado)** | 176,7 | 13,2 | 1.222 | 792,77 | 0,02 | 2 % | 0 |

El plan con 30 minutos de holgura recorre 176,7 km contra 176,2 del plan sin holgura, y sus rutas duran 13,2 h contra 13,3 (objetivo de la búsqueda: 792,77 min contra 796,45). Que dure menos dice que la búsqueda, cortada en 5.000 soluciones, no es exacta: todo plan que cumple las ventanas recortadas cumple también las originales, así que con una búsqueda exacta el plan con holgura nunca duraría menos. En general la holgura cuesta algo, y se mide igual. La variabilidad de los tiempos es un supuesto (§ 9 de [`docs/metodo.md`](docs/metodo.md)).

**Control de combustible.** El z robusto solo y sumado a un CUSUM, en la flota publicada y en 200 series por tamaño con alzas sembradas de 14 días:

| Detector | Faltantes (flota) | Días de ralentí (flota) | Falsas alarmas (flota) | Alertas que eran anomalías (flota) | Alza de 3 % | Alza de 5 % | Alza de 8 % | Alza de 12 % | Alza de 17 % | Alza de 25 % | Falsas cada 1.000 días |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| z robusto (el publicado) | 9 de 11 | 11 de 14 | 4 | 83 % | 10 % | 20 % | 40 % | 73 % | 97 % | 100 % | 1,9 |
| z robusto + CUSUM | 10 de 11 | 12 de 14 | 11 | 67 % | 45 % | 82 % | 98 % | 100 % | 100 % | 100 % | 5,0 |

Lo que cuesta el CUSUM en la flota simulada: 11 falsas alarmas en lugar de 4 (10,3 cada 1.000 días-camión en lugar de 3,8), y la precisión (alertas que eran anomalías) pasa de 83 % a 67 %.
<!-- cifras-calidad:fin -->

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
<!-- limites-calidad:inicio (lo escribe `python -m ruteo report`; no editar a mano) -->
- **Optimizado, como mucho a 7,6 % del óptimo.** Es la distancia del plan recomendado a la cota inferior del manejo (el plan sin holgura, 8,7 %). La cota no mira las ventanas y su búsqueda de cortes es heurística: el óptimo está entre la cota y el plan, así que la distancia real es como mucho esa. El 4,3 % es del CVRP sin ventanas, que incumple 10 horarios: no vale para un plan que los cumple.
- **La holgura sale gratis solo porque la búsqueda no es exacta.** El plan con 30 minutos de holgura recorre 176,7 km contra 176,2 del plan sin holgura, y sus rutas duran 13,2 h contra 13,3 (objetivo de la búsqueda: 792,77 min contra 796,45). Que dure menos dice que la búsqueda, cortada en 5.000 soluciones, no es exacta: todo plan que cumple las ventanas recortadas cumple también las originales, así que con una búsqueda exacta el plan con holgura nunca duraría menos. Con otro día, otra semilla u otro límite de soluciones la holgura puede costar algo; se mide igual.
- **La holgura y la simulación son solo del día normal.** Los planes del día de demanda alta (la segunda vuelta y las demás salidas) se resolvieron sin holgura y no se simularon con tiempos variables.
- **Robustez con tiempos supuestos.** El tráfico y la atención se simulan con triangulares elegidas a mano; con el GPS de la flota se miden por tramo y por hora. El chofer de la simulación no reordena la ruta si viene atrasado. La holgura de 30 minutos se eligió mirando estos mismos días simulados: no hay una muestra aparte que la confirme. El plan por zonas no se simuló: la comparación de tardanzas es entre planes optimizados.
- **El CUSUM avisa más y acierta menos.** Ve alzas de 5 % que el z casi no ve, y a cambio, en la flota simulada, da 11 falsas alarmas en lugar de 4 (10,3 cada 1.000 días-camión en lugar de 3,8), y la precisión (alertas que eran anomalías) pasa de 83 % a 67 %. No separa un desperfecto de un cambio legítimo de carga o de ruta.
- **Sin ventana móvil en el detector.** Cada camión se compara con toda su historia anterior sin alertas. Si su consumo cambia de nivel por una razón legítima (otra ruta, más carga, la temporada de lluvias), el detector sigue comparando con la historia vieja hasta que alguien la reinicia a mano. Una ventana móvil lo haría sola; no se implementó, porque la flota simulada no tiene cambios legítimos de nivel contra los que medir cuántos días tendría que abarcar.
- **La línea base no usa la misma regla los dos días.** El día normal el plan manual no vuelve a cargar: sale con 19 cajas de más y 3 pedidos no entran en el camión. El día de demanda alta, el chofer vuelve al depósito cuando el próximo pedido ya no le entra. Con esa regla también el día normal, el plan manual entregaría 64 de 64 pedidos (62 a tiempo) con 7 vueltas, 235,7 km y Bs 1.533, y el ahorro del plan recomendado sería de Bs 311 por día (20 %) en lugar de Bs 242 (17 %). La cifra principal usa la línea base sin recarga, que cuesta menos porque deja pedidos sin entregar: el ahorro publicado es el menor de los dos. Es un dato de sensibilidad (`linea_base_con_recarga` en `outputs/calidad.json`): la línea base no cambia.
<!-- limites-calidad:fin -->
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
.venv/bin/python -m ruteo report       # docs/img/*.png, outputs/reporte.md y los bloques de cifras del README
.venv/bin/python -m ruteo export-web   # outputs/web/ruteo.json y combustible.json para la página
.venv/bin/python -m ruteo export-web --comparar ruta/a/public/demos   # además, ¿la página los puede leer?
```

`build` acepta otros escenarios: `--clientes`, `--camiones`, `--capacidad`, `--servicio-min`,
`--costo-fijo-camion`, `--limite-soluciones`, `--clientes-demanda-alta`,
`--limite-soluciones-demanda`, `--umbral`, `--semilla`, `--sin-ventanas`, `--sin-demanda`,
`--sin-calidad`, `--dias-robustez` y `--replicas-validacion`. Ver
`python -m ruteo build --help`. `report` regenera los bloques de cifras del README (los que están
entre marcas `<!-- nombre:inicio -->` y `<!-- nombre:fin -->`: el titular, la recomendación, las
tablas y los límites con cifras) solo cuando lee las salidas de siempre (`outputs/`), o con
`--readme`.

**Las cifras son reproducibles.** Todo lo simulado sale de una semilla fija y la búsqueda de OR-Tools
se corta por cantidad de soluciones (5.000 el día normal, 1.000 los de 100 pedidos), no por tiempo:
con los mismos datos recorre siempre el mismo camino y da el mismo plan en cualquier máquina. Dos
corridas de `make reproducir` escriben `outputs/` idénticos byte a byte.

### Qué escribe cada comando

| Archivo | Contenido |
|---|---|
| `outputs/rutas_antes.geojson`, `rutas_despues.geojson`, `rutas_despues_ventanas.geojson`, `rutas_recomendado.geojson` | Rutas del día normal sobre la red, depósito y clientes: zonas fijas, CVRP, CVRPTW sin holgura y el recomendado (con holgura). GitHub los muestra como mapa |
| `outputs/comparacion.json` | El día normal: escenario, clientes y cada plan con sus rutas, cargas, llegadas y ahorros |
| `outputs/escenarios.json` | Los tres días con el plan manual y el optimizado (costo, entregas, rutas por vuelta), los pedidos fuera con su causa, las salidas, la recomendada y la sensibilidad |
| `outputs/escenarios.csv`, `recuperacion.csv`, `pedidos_fuera.csv` | Lo mismo en tablas: un plan por fila, una salida por fila, un pedido fuera por fila |
| `outputs/combustible_diario.csv`, `combustible_alertas.csv`, `combustible_sensibilidad.csv` | Los 90 días de cada unidad, los días alertados y cada umbral |
| `outputs/resumen.json` | Las cifras principales y los supuestos |
| `outputs/calidad.json` | El día normal con cada método contra la cota inferior; la robustez del plan con y sin holgura (por plan y por parada); el plan recomendado (`recomendado`: rutas, costo, ahorro, distancia a la cota y tardanzas simuladas); y la línea base con recarga (`linea_base_con_recarga`), como sensibilidad |
| `outputs/linea_tiempo.json` | El horario de cada camión (tramos de manejo, espera y atención) y su animación cada dos minutos: del plan sin holgura (`horario`, `animacion`) y del recomendado (`recomendado`) |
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
  robustez.py      días simulados con tiempos variables, planes con holgura y cuál se recomienda
  horarios.py      el horario de cada camión y los pasos de la animación
  costos.py        costo del día en Bs y entregas a tiempo
  demanda.py       demanda alta, el día sin solución, sus salidas y la recomendada
  combustible.py   flota simulada, detector robusto, CUSUM, evaluación, validación y sensibilidad
  salidas.py       build: escribe outputs/
  reporte.py       report: figuras, reporte y bloque de cifras de los tres días del README
  galeria.py       report: figuras de la calidad, la robustez y el CUSUM, y los bloques del README
                   con el titular, la recomendación, sus tablas y sus límites
  web.py           export-web: JSON de la página y comparación de claves
  cli.py           python -m ruteo
tests/             pytest con escenarios chicos (una grilla de calles)
docs/metodo.md     formulación del CVRP, de los días que no entran, del detector y de los métodos nuevos
data/              red vial de OpenStreetMap y su licencia
```

## Para la página: claves nuevas de `ruteo.json` y `combustible.json`

`export-web` suma a `ruteo.json` seis claves sobre las de la primera página (`deposito`, `clientes`,
`capacidad`, `antes`, `despues`, `ahorro` y `red`): `escenarios` y `recuperacion` (los días que no
entran, de la versión anterior), y `metodos`, `robustez`, `dia_en_el_tiempo` y `recomendado` (las
nuevas). A `combustible.json` le suma dos, `cusum` y `validacion`. Las claves de antes quedan con la
misma estructura y los mismos valores (lo comprueba `export-web --comparar`, que informa las claves
nuevas sin contarlas como error, y una prueba que compara los valores). Todo es número, texto o
booleano; los únicos nulos posibles son `sobre_cota_pct` del plan por zonas (pasa la capacidad: la
cota no vale para él) y una demora de `validacion` si un detector no detectó ninguna anomalía de ese
tamaño (en lo publicado, no pasa).

**Qué plan es cada clave.**

| Clave | Plan |
|---|---|
| `antes` | Zonas fijas, medidas con las ventanas de los clientes |
| `despues`, `ahorro` | El optimizado con ventanas **sin holgura** (CVRPTW, las rutas de `rutas_despues_ventanas.geojson`): el paso anterior. `ahorro` es `antes` menos ese plan. No cambian, porque la página de hoy las lee |
| `recomendado` | **El plan que se recomienda**: el mismo CVRPTW resuelto con holgura (`holgura_min`), las rutas de `rutas_recomendado.geojson`. Tiene la forma de `despues` y, además, su costo, su ahorro frente a `antes`, su distancia a la cota, sus tardanzas simuladas y su propio `dia_en_el_tiempo` |
| `dia_en_el_tiempo` | Horario y animación del plan sin holgura (`despues`). Los del recomendado están en `recomendado.dia_en_el_tiempo` |
| `robustez.planes` | Los tres planes: sin holgura y con 15 y 30 minutos |
| `robustez.paradas` | Las paradas del plan sin holgura (`despues`), con su camión, su orden y su margen en ese plan; `p_tarde_pct` es, por holgura, lo que llega tarde ese mismo cliente en cada plan. Las paradas del recomendado, en su propio orden de ruta, están en `recomendado.paradas` |
| `metodos.planes` | Los siete métodos; `cvrptw` es el plan sin holgura. El recomendado lleva su `manejo_min` y su `sobre_cota_pct` en `recomendado` |

El CVRP sin ventanas, que ahorra más km pero incumple horarios, no se publica en la página; sus
cifras están en `outputs/comparacion.json`.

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
  planes: {                             // del más simple al CVRPTW sin holgura ("cvrptw")
    clave: "zonas" | "vecino" | "ahorros" | "ahorros_local" | "insercion" | "cvrp" | "cvrptw";
    nombre: string; mira_capacidad: boolean; mira_ventanas: boolean;
    km: number; manejo_min: number; camiones: number; cajas_de_mas: number;
    ventanas_incumplidas: number; a_tiempo: number; pedidos: number; costo_bs: number;
    sobre_cota_pct: number | null;      // % por encima de la cota; null si pasa la capacidad
  }[];
}
robustez: {
  dias_simulados: number;
  holguras_min: number[];               // [0, 15, 30]: 0 es el plan sin holgura (`despues`)
  planes: {                             // en el orden de holguras_min
    holgura_min: number; km: number; camiones: number; costo_bs: number;
    tardias_media: number;              // entregas tarde por día, en promedio
    p_alguna_tarde_pct: number;         // días con al menos una tarde (0 a 100)
    tardias_p90: number;                // entregas tarde del peor de cada diez días
    histograma_tardias: number[];       // días con 0, 1, 2… entregas tarde
  }[];
  paradas: {                            // del plan sin holgura (`despues`), en orden de ruta
    cliente: number; camion: number; orden: number;
    margen_min: number;                 // cierre de la ventana menos inicio planificado
    p_tarde_pct: number[];              // % de días que llega tarde, en el orden de holguras_min
  }[];
}
dia_en_el_tiempo: {
  horario: {                            // un elemento por camión del plan sin holgura (`despues`)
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
// El plan que se recomienda: el CVRPTW resuelto con holgura, medido con las ventanas del cliente.
recomendado: {
  holgura_min: number;                  // minutos que se cerró antes cada ventana al resolver (30)
  rutas: { vehiculo: number; paradas: number[]; km: number; min: number; carga: number;
           linea: [number, number][] }[];   // como `despues.rutas`
  km: number; horas: number; vehiculos: number; ruta_mas_larga_min: number;  // como `despues`
  costo_bs: number;                     // Bs por día
  a_tiempo: number; pedidos: number;    // en el plan, contra las ventanas que pidió el cliente
  manejo_min: number; sobre_cota_pct: number;  // como en `metodos.planes`
  ahorro: { km: number; km_pct: number; horas: number; horas_pct: number;  // como `ahorro`:
            costo_bs: number; costo_pct: number };                         // `antes` menos este plan
  dias_simulados: number;
  tardias_media: number; p_alguna_tarde_pct: number; tardias_p90: number;
  histograma_tardias: number[];         // como en `robustez.planes`
  sin_holgura: {                        // el plan de `despues`, para mostrarlo como el paso anterior
    km: number; horas: number; costo_bs: number;
    tardias_media: number; p_alguna_tarde_pct: number; tardias_p90: number };
  paradas: { cliente: number; camion: number; orden: number;  // en orden de ruta de este plan
             margen_min: number;        // cierre de la ventana del cliente menos inicio planificado
             p_tarde_pct: number }[];   // % de días que llega tarde
  dia_en_el_tiempo: { horario: ...; animacion: ... };  // la misma forma que `dia_en_el_tiempo`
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
