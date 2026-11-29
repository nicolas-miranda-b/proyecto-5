# Datos

## `scz_vias.json`: red vial de Santa Cruz de la Sierra (dato real)

- **Fuente:** [OpenStreetMap](https://www.openstreetmap.org/), descargado con la
  [Overpass API](https://overpass-api.de/) (`out geom`) en noviembre de 2026.
- **Licencia:** [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
  © colaboradores de OpenStreetMap. Si redistribuyes este archivo o algo derivado de él (por
  ejemplo, las rutas en GeoJSON de `outputs/`), mantén esta atribución y la misma licencia. La
  licencia MIT del repositorio cubre el código, no estos datos.
- **Qué contiene:** 3.935 vías de las clases `trunk` (466), `primary` (618), `secondary` (1.511) y
  `tertiary` (1.340), con sus enlaces (`*_link`) incluidos en la clase de la vía. No incluye calles
  residenciales. 28.476 puntos en el recuadro de longitud −63,305 a −63,079 y latitud −17,884 a
  −17,678.
- **Formato:** una lista JSON de vías, cada una con `clase`, `nombre` (vacío si OSM no lo tiene) y
  `puntos`, una lista de `[lon, lat]` redondeados a 5 decimales (alrededor de un metro).
- **Qué se perdió al reducirlo:** el sentido de circulación (`oneway`), los giros prohibidos, las
  velocidades máximas y el resto de etiquetas de OSM. Por eso el grafo es no dirigido y las
  velocidades son supuestas por clase de vía (ver `src/ruteo/config.py`).

Este archivo es el mismo que usa la demo de la página
([nicolas-miranda-b.github.io/proyectos/ruteo](https://nicolas-miranda-b.github.io/proyectos/ruteo/)).

## Lo que no está aquí: los datos simulados

El depósito, los clientes, las cajas de cada pedido, las ventanas horarias, la flota y sus
consumos de combustible **no son datos de ninguna empresa**: se generan con semilla fija
(`20261128` para el ruteo, el día normal de 64 pedidos y el de demanda alta de 100, y `20261129`
para el combustible) cada vez que se corre `python -m ruteo build`. Los costos de chofer, ayudante,
horas extra y alquiler de camiones son supuestos con nombre en `src/ruteo/config.py`. No hay datos
personales ni de clientes en este repositorio.
