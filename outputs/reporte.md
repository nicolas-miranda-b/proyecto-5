# Reporte: ruteo de reparto y control de combustible

Generado por `python -m ruteo report` a partir de `outputs/`. Calles reales (OpenStreetMap,
ODbL, 24.529 tramos); depósito, clientes, cargas, flota y consumos simulados
(semillas 20261128 y 20261129). Demo: https://nicolas-miranda-b.github.io/proyectos/ruteo/

## Ruteo de un día

64 entregas (430 cajas) desde un depósito en el
Parque Industrial, 6 camiones de 90 cajas y
7 minutos de atención por cliente.

| Plan | km | Horas en ruta | Camiones | Ruta más larga | Sobrecargados |
|---|---:|---:|---:|---:|---:|
| Antes: zonas fijas | 226,5 | 14,6 | 6 | 3 h 04 min | 1 (19 cajas de más) |
| Después: CVRP | 169,8 | 13,0 | 5 | 3 h 00 min | 0 |

Ahorro: **56,7 km por día (−25,0 %)**, 1,6 h en ruta
(−11,0 %) y 1 camión menos.

### Con ventanas horarias

Los mismos clientes, ahora con horario de recepción (de 08:00 a 11:00, de 10:00 a 13:00
o libre). Cada camión sale lo más tarde posible sin atrasar a nadie; si igual llega antes,
espera, y si llega después del cierre, incumple.

| Plan | km | Horas en ruta | Camiones | Ruta más larga | Sobrecargados | Espera (h) | Ventanas incumplidas |
|---|---:|---:|---:|---:|---:|---:|---:|
| Antes: zonas fijas | 226,5 | 14,6 | 6 | 3 h 04 min | 1 (19 cajas de más) | 0,0 | 2 |
| CVRP sin ventanas | 169,8 | 13,0 | 5 | 3 h 00 min | 0 | 0,0 | 10 |
| CVRP con ventanas | 176,2 | 13,3 | 5 | 3 h 42 min | 0 | 0,0 | 0 |
| **CVRP con ventanas y 30 min de holgura (el recomendado)** | 176,7 | 13,2 | 5 | 3 h 21 min | 0 | 0,0 | 0 |

Frente al plan de hoy, el optimizado con ventanas recorre 50,3 km menos
(−22,2 %) e incumple 0 ventanas.
El recomendado, resuelto con las ventanas cerradas 30 minutos antes, recorre 49,8 km menos
(−22,0 %) e incumple 0 ventanas; por qué se recomienda está en la sección de robustez.

En diésel, el plan recomendado (con ventanas y 30 min de holgura) recorre 49,8 km menos por día. Con 18 l/100 km (supuesto) y el
diésel a Bs 20,57 por litro, son 9,0 litros y Bs 184 por día:
unos Bs 55.300 al año en 300 días de reparto.

![Rutas antes y después](../docs/img/mapa_rutas.png)

![Kilómetros, horas y camiones](../docs/img/comparacion_barras.png)

## Control de combustible

14 unidades durante 90 días. Detector: z robusto por unidad contra su
propia historia sin alertas, umbral 3,5; los primeros 14 días
solo arman la historia.

| Medida | Valor |
|---|---:|
| Faltantes detectados el mismo día | 9 de 11 |
| Días hasta la primera alerta de ralentí | 1 |
| Días de ralentí marcados | 11 de 14 |
| Falsas alarmas | 4 en 1.064 días-camión (3,8 cada 1.000) |
| Precisión (alertas que eran anomalías) | 83 % |
| Litros de más en los días anómalos | 383 (Bs 7.884) |
| De esos, en días alertados | 334 (Bs 6.867) |

![Consumo de U-08](../docs/img/consumo_U-08.png)

![Consumo de U-06](../docs/img/consumo_U-06.png)

![Sensibilidad del umbral](../docs/img/sensibilidad_umbral.png)

## Cuando la flota no alcanza

Tres días con la misma flota. Costo = diésel + chofer y ayudante (Bs 25 y Bs 18 la hora, supuesto) + alquiler; horizonte: un día. «A tiempo» es atendido hoy dentro de la ventana que pidió el cliente.

| Día | Plan | Costo (Bs/día) | A tiempo en el plan | km | Horas en ruta | Camiones (vueltas) | Qué se rompe |
|---|---|---:|---:|---:|---:|---:|---|
| Día normal (64 pedidos, una vuelta por camión) | Manual | 1.464 | 59 de 64 (92 %) | 226,5 | 14,6 | 6 (6) | 19 cajas de más; 3 pedidos no entran en el camión; 2 fuera de su ventana |
|  | Optimizado sin holgura (el paso anterior) | 1.222 | 64 de 64 (100 %) | 176,2 | 13,3 | 5 (5) | nada en el plan; simulado, 1,80 entregas tarde por día |
|  | **Optimizado con 30 min de holgura (el recomendado)** | **1.222** | 64 de 64 (100 %) | 176,7 | 13,2 | 5 (5) | nada en el plan; simulado, 0,02 entregas tarde por día |
| Demanda alta (100 pedidos, hasta dos vueltas por camión) | Manual | 2.258 | 76 de 100 (76 %) | 321,3 | 21,8 | 6 (12) | 24 fuera de su ventana; 6 vueltas de recarga; 1 camión necesita 3 vueltas |
|  | Optimizado | 1.847 | 100 de 100 (100 %) | 252,2 | 19,7 | 6 (9) | nada |
| Sin solución (100 pedidos, una vuelta por camión) | Manual | 1.796 | 63 de 100 (63 %) | 254,9 | 19,8 | 6 (6) | 184 cajas de más; 27 pedidos no entran en el camión; 10 fuera de su ventana |
|  | Optimizado | 1.454 | 84 de 100 (84 %) | 202,7 | 16,3 | 6 (6) | 16 pedidos fuera del plan |

El plan manual de demanda alta reparte 722 cajas en zonas que suman 184 cajas más de las que entran en una vuelta: vuelve a cargar 6 veces (1 camión hace 3 vueltas, porque su zona no entra en 2), entrega 24 pedidos fuera de su ventana y no pasa de las 16:00: se rompe por los horarios, no por las horas. El optimizado entrega 100 de 100 a tiempo con 9 vueltas.

![Costo y entregas a tiempo por día](../docs/img/escenarios.png)

### Sin solución factible con la flota de hoy

Con una vuelta por camión, la flota lleva 540 cajas y el día trae 722: faltan 182 cajas, que son al menos 16 pedidos (sacando primero los más grandes). El optimizado con disyunciones deja fuera 16 pedidos, todos por capacidad:

| Cliente | Cajas | Ventana | Por qué |
|---:|---:|---|---|
| 13 | 12 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 14 | 11 | 10:00–13:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 18 | 12 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 19 | 11 | 08:00–11:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 21 | 11 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 24 | 12 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 32 | 12 | 08:00–11:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 41 | 11 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 42 | 12 | 08:00–11:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 65 | 12 | 08:00–11:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 74 | 12 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 75 | 10 | 10:00–13:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 81 | 9 | 08:00–16:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 82 | 12 | 08:00–11:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 86 | 12 | 10:00–13:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |
| 91 | 12 | 10:00–13:00 | capacidad: con los pedidos del plan no entra en la flota, se repartan como se repartan |

Salidas:

| Salida | Costo (Bs/día) | A tiempo | km | Camiones | ¿Cumple? |
|---|---:|---:|---:|---:|---|
| **Segunda vuelta de la flota propia** (recomendada) | **1.847** | 100 % | 252,2 | 6 | sí |
| Alquilar 3 camiones | 3.541 | 100 % | 242,9 | 9 | sí |
| Pasar 16 pedidos al día siguiente | 1.920 | 84 % | 278,6 | 6 | no: deja pedidos para mañana |
| Ensanchar las ventanas de los clientes | (1.380) | 65 % | 188,5 | 6 | no recupera |

- **Alquilar 3 camiones.** Con 3 camiones más, la flota lleva 810 cajas en una vuelta. Uno solo no alcanza: 7 camiones llevan 630 cajas y el día trae 722.
- **Segunda vuelta de la flota propia.** 3 de 6 camiones vuelven a cargar y salen otra vez; el último vuelve a las 13:22.
- **Pasar 16 pedidos al día siguiente.** Los postergados (16 pedidos) suman 183 cajas y se entregan al día siguiente en rutas propias (3 camiones): una cota alta del costo, porque mañana podrían compartir ruta. Pero un día normal deja 110 cajas libres: si mañana es normal, tampoco entran sin otra vuelta.
- **Ensanchar las ventanas de los clientes.** Aun con las 63 ventanas restringidas abiertas de 08:00 a 16:00 quedan fuera 16 pedidos (184 cajas), todos por capacidad: el faltante es de cajas, y abrir ventanas no agrega lugar en los camiones.

Con otros precios (los planes no cambian; solo se valorizan de nuevo; entre paréntesis, la salida que no recupera):

| Precios | Alquilar 3 camiones | Segunda vuelta de la flota propia | Pasar 16 pedidos al día siguiente | Ensanchar las ventanas de los clientes | Recomendada |
|---|---:|---:|---:|---:|---|
| supuestos de base | 3.541 | 1.847 | 1.920 | (1.380) | Segunda vuelta de la flota propia |
| diésel 25 % más caro | 3.766 | 2.080 | 2.177 | (1.554) | Segunda vuelta de la flota propia |
| diésel 25 % más barato | 3.316 | 1.613 | 1.662 | (1.205) | Segunda vuelta de la flota propia |
| tripulación al doble | 4.384 | 2.761 | 2.808 | (2.062) | Segunda vuelta de la flota propia |
| tripulación a la mitad | 3.120 | 1.391 | 1.476 | (1.039) | Segunda vuelta de la flota propia |
| alquiler a la mitad | 2.641 | 1.847 | 1.920 | (1.380) | Segunda vuelta de la flota propia |
| alquiler gratis | 1.741 | 1.847 | 1.920 | (1.380) | Alquilar 3 camiones |

![Costo de cada salida](../docs/img/recuperacion.png)

## Calidad del plan, robustez y control CUSUM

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

**Límites de estas cifras.**

- **Optimizado, como mucho a 7,6 % del óptimo.** Es la distancia del plan recomendado a la cota inferior del manejo (el plan sin holgura, 8,7 %). La cota no mira las ventanas y su búsqueda de cortes es heurística: el óptimo está entre la cota y el plan, así que la distancia real es como mucho esa. El 4,3 % es del CVRP sin ventanas, que incumple 10 horarios: no vale para un plan que los cumple.
- **La holgura sale gratis solo porque la búsqueda no es exacta.** El plan con 30 minutos de holgura recorre 176,7 km contra 176,2 del plan sin holgura, y sus rutas duran 13,2 h contra 13,3 (objetivo de la búsqueda: 792,77 min contra 796,45). Que dure menos dice que la búsqueda, cortada en 5.000 soluciones, no es exacta: todo plan que cumple las ventanas recortadas cumple también las originales, así que con una búsqueda exacta el plan con holgura nunca duraría menos. Con otro día, otra semilla u otro límite de soluciones la holgura puede costar algo; se mide igual.
- **La holgura y la simulación son solo del día normal.** Los planes del día de demanda alta (la segunda vuelta y las demás salidas) se resolvieron sin holgura y no se simularon con tiempos variables.
- **Robustez con tiempos supuestos.** El tráfico y la atención se simulan con triangulares elegidas a mano; con el GPS de la flota se miden por tramo y por hora. El chofer de la simulación no reordena la ruta si viene atrasado. La holgura de 30 minutos se eligió mirando estos mismos días simulados: no hay una muestra aparte que la confirme. El plan por zonas no se simuló: la comparación de tardanzas es entre planes optimizados.
- **El CUSUM avisa más y acierta menos.** Ve alzas de 5 % que el z casi no ve, y a cambio, en la flota simulada, da 11 falsas alarmas en lugar de 4 (10,3 cada 1.000 días-camión en lugar de 3,8), y la precisión (alertas que eran anomalías) pasa de 83 % a 67 %. No separa un desperfecto de un cambio legítimo de carga o de ruta.
- **Sin ventana móvil en el detector.** Cada camión se compara con toda su historia anterior sin alertas. Si su consumo cambia de nivel por una razón legítima (otra ruta, más carga, la temporada de lluvias), el detector sigue comparando con la historia vieja hasta que alguien la reinicia a mano. Una ventana móvil lo haría sola; no se implementó, porque la flota simulada no tiene cambios legítimos de nivel contra los que medir cuántos días tendría que abarcar.
- **La línea base no usa la misma regla los dos días.** El día normal el plan manual no vuelve a cargar: sale con 19 cajas de más y 3 pedidos no entran en el camión. El día de demanda alta, el chofer vuelve al depósito cuando el próximo pedido ya no le entra. Con esa regla también el día normal, el plan manual entregaría 64 de 64 pedidos (62 a tiempo) con 7 vueltas, 235,7 km y Bs 1.533, y el ahorro del plan recomendado sería de Bs 311 por día (20 %) en lugar de Bs 242 (17 %). La cifra principal usa la línea base sin recarga, que cuesta menos porque deja pedidos sin entregar: el ahorro publicado es el menor de los dos. Es un dato de sensibilidad (`linea_base_con_recarga` en `outputs/calidad.json`): la línea base no cambia.

![metodos](../docs/img/metodos.png)

![gantt](../docs/img/gantt.png)

![robustez](../docs/img/robustez.png)

![control_cusum](../docs/img/control_cusum.png)

![deteccion_por_tamano](../docs/img/deteccion_por_tamano.png)
