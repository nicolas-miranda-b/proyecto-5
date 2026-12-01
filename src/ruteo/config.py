"""Constantes del proyecto: semilla, lugares, velocidades y supuestos de costo.

Cada supuesto dice de dónde sale. Los que no tienen fuente son supuestos del modelo y se
reemplazan por lo medido cuando hay datos de un cliente.
"""

from __future__ import annotations

from pathlib import Path

#: Semilla de todo lo simulado. El ruteo usa ``SEMILLA`` y el combustible ``SEMILLA + 1``.
SEMILLA = 20261128

#: Semillas de las simulaciones de validación: los días con tiempos variables (robustez del plan) y
#: las series con anomalías sembradas (control de combustible).
SEMILLA_ROBUSTEZ = SEMILLA + 2
SEMILLA_CONTROL = SEMILLA + 3

#: Plaza 24 de Septiembre (lat, lon): centro de la ciudad.
CENTRO = (-17.7833, -63.1821)

#: Zona del Parque Industrial (lat, lon): donde se ubica el depósito simulado.
PARQUE_INDUSTRIAL = (-17.7702, -63.1415)

#: Velocidad media de un camión de reparto por clase de vía, en km/h. Supuesto del modelo:
#: no hay datos de tráfico por hora. Con GPS de la flota se calibran por tramo y franja.
VELOCIDAD_KMH: dict[str, float] = {"trunk": 45.0, "primary": 35.0, "secondary": 28.0, "tertiary": 22.0}

#: Precio del diésel en Bolivia desde el 24 de noviembre de 2026, en Bs por litro.
#: Fuente: Agenda Minera, «Fencomin exige abrogar decreto que elevó el diésel a Bs 20,57».
PRECIO_DIESEL_BS = 20.57
FUENTE_PRECIO_DIESEL = (
    "https://www.agendaminera.com/portal-agenda-minera/noticias-mineras/"
    "fencomin-exige-abrogar-decreto-que-elevo-el-diesel-a-bs-2057-y-advierte-riesgo-de-desempleo/"
)

#: Rendimiento de un camión liviano de reparto urbano, en litros cada 100 km. Supuesto: se
#: reemplaza por el rendimiento medido de la flota del cliente.
CONSUMO_REPARTO_L100 = 18.0

#: Días de reparto al año para anualizar el ahorro. Supuesto (seis días por semana).
DIAS_REPARTO_ANIO = 300

# --------------------------------------------------------------------------- #
# Costo diario del reparto (supuestos del modelo, en bolivianos)
# --------------------------------------------------------------------------- #

#: Costo de una hora de chofer y de una hora de ayudante, en Bs, con cargas sociales.
#: **Supuesto sin fuente**: un sueldo mensual de unos Bs 4.000 (chofer) y Bs 2.900 (ayudante),
#: más alrededor de 30 % de aportes y beneficios, dividido por las 208 horas de un mes de 48 horas
#: por semana. Se reemplaza por la planilla del distribuidor. Se paga el tiempo de reparto: desde
#: que cada camión sale del depósito hasta que vuelve por última vez (manejo, atención, esperas y
#: recargas); el resto de la jornada no se le carga al reparto.
COSTO_HORA_CHOFER_BS = 25.0
COSTO_HORA_AYUDANTE_BS = 18.0

#: Recargo de la hora de reparto pasada el fin de la jornada (16:00). **Supuesto**: se paga doble;
#: se confirma con la planilla del distribuidor y la norma laboral vigente.
RECARGO_HORA_EXTRA = 2.0

#: Alquiler de un camión de 90 cajas por un día, sin chofer ni combustible, en Bs. **Supuesto
#: sin fuente**; se reemplaza por una cotización. Su chofer y su ayudante se pagan por hora como
#: los de la flota propia, y su diésel con el mismo rendimiento.
ALQUILER_CAMION_DIA_BS = 600.0

#: Minutos para volver a cargar un camión en el depósito entre dos vueltas. **Supuesto**.
RECARGA_MIN = 30.0

#: Pedidos del día de demanda alta: 100, unas 1,6 veces los 64 de un día normal (simulados con
#: la misma semilla y repartidos con la misma flota de 6 camiones).
CLIENTES_DEMANDA_ALTA = 100

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "data"
VIAS = DATOS / "scz_vias.json"
SALIDAS = RAIZ / "outputs"
IMAGENES = RAIZ / "docs" / "img"

DEMO_URL = "https://nicolas-miranda-b.github.io/proyectos/ruteo/"
