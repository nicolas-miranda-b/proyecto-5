"""Línea de comandos: ``python -m ruteo {build, report, export-web}``.

* ``build`` corre el ruteo (el día normal, el de demanda alta y el sin solución, con sus salidas)
  y el combustible, y escribe ``outputs/``;
* ``report`` dibuja las figuras en ``docs/img/``, escribe ``outputs/reporte.md`` y regenera el bloque
  de cifras del ``README.md``;
* ``export-web`` escribe los JSON de la página con su misma estructura.

``report`` y ``export-web`` solo leen ``outputs/``: no vuelven a resolver el ruteo.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from ruteo import config, galeria
from ruteo.combustible import REPLICAS_VALIDACION, UMBRAL
from ruteo.demanda import LIMITE_SOLUCIONES_DEMANDA, Demanda, correr_demanda, dia_normal
from ruteo.planes import LIMITE_SOLUCIONES
from ruteo.red import cargar_vias, construir_grafo
from ruteo.reporte import generar
from ruteo.robustez import DIAS_SIMULADOS
from ruteo.salidas import Calidad, correr_calidad, correr_combustible, correr_ruteo, escribir
from ruteo.web import comparar_con, exportar, rompe


def _build(args: argparse.Namespace) -> int:
    inicio = time.perf_counter()
    grafo = construir_grafo(cargar_vias(args.vias))
    print(f"Red vial: {grafo.number_of_nodes()} nodos, {grafo.number_of_edges()} tramos.")
    ruteo = correr_ruteo(
        grafo,
        semilla=args.semilla,
        clientes=args.clientes,
        camiones=args.camiones,
        capacidad=args.capacidad,
        servicio_min=args.servicio_min,
        limite_soluciones=args.limite_soluciones,
        costo_fijo_min=args.costo_fijo_camion,
        con_ventanas=not args.sin_ventanas,
    )
    demanda: Demanda | None = None
    if not args.sin_demanda:
        optimizado = ruteo.despues_ventanas or ruteo.despues_sin_ventanas
        demanda = correr_demanda(
            grafo,
            dia_normal(ruteo.escenario, ruteo.antes_ventanas, optimizado),
            semilla=args.semilla,
            clientes=args.clientes_demanda_alta,
            limite_soluciones=args.limite_soluciones_demanda,
        )
    comb = correr_combustible(semilla=args.semilla + 1, umbral=args.umbral, replicas=args.replicas_validacion)
    calidad = (
        None
        if args.sin_calidad
        else correr_calidad(
            grafo,
            ruteo,
            limite_soluciones=args.limite_soluciones,
            costo_fijo_min=args.costo_fijo_camion,
            dias_robustez=args.dias_robustez,
        )
    )
    for plan in (ruteo.antes, ruteo.despues, ruteo.despues_ventanas):
        if plan is None:
            continue
        print(
            f"  {plan.nombre}: {plan.km:.1f} km, {plan.horas:.1f} h, {plan.camiones} camiones, "
            f"{plan.sobrecargadas} con sobrecarga"
        )
        if plan.solver.get("corte") == "tiempo":
            print("    Aviso: cortó el límite de tiempo, no el de soluciones; el plan puede variar.")
    if demanda is not None:
        _imprimir_demanda(demanda)
    ev = comb.evaluacion
    print(
        f"  combustible: {ev.faltantes_detectados} de {ev.faltantes} faltantes, ralentí al día "
        f"{ev.ralenti_dias_hasta_alerta}, {ev.falsas} falsas alarmas en {ev.dias_unidad} días-unidad"
    )
    if calidad is not None:
        _imprimir_calidad(calidad)
    for ruta in escribir(ruteo, comb, args.salidas, demanda, calidad):
        print(f"  {ruta}")
    print(f"Listo en {time.perf_counter() - inicio:.0f} s.")
    return 0


def _imprimir_calidad(calidad: Calidad) -> None:
    print(f"  cota inferior del manejo: {calidad.cota.manejo_min:.1f} min ({calidad.cota.cortes} cortes)")
    for m in calidad.metodos:
        print(
            f"    {m.nombre}: {m.plan.km:.1f} km, {m.manejo_min:.1f} min de manejo,"
            f" {m.plan.camiones} camiones, Bs {m.costo_bs}, {m.a_tiempo} de {m.pedidos} a tiempo"
        )
    for minutos, r in calidad.robustez.items():
        print(
            f"    holgura {minutos} min: {r.tardias_media:.2f} entregas tarde por día,"
            f" {100 * r.p_alguna_tarde:.0f} % de días con alguna"
        )
    if calidad.recomendado is not None:
        rec = calidad.recomendado
        print(
            f"  recomendado: {rec.holgura_min} min de holgura, {rec.plan.km:.1f} km,"
            f" {rec.plan.horas:.1f} h, {rec.plan.camiones} camiones"
        )


def _imprimir_demanda(demanda: Demanda) -> None:
    for dia in demanda.dias[1:]:
        print(f"  {dia.nombre}, {dia.regla}:")
        for nombre, m in (("manual", dia.manual), ("optimizado", dia.optimizado)):
            print(
                f"    {nombre}: {m.plan.km:.1f} km, {m.plan.camiones} camiones, {m.plan.vueltas} vueltas,"
                f" Bs {m.costo.total_bs:.0f}, {m.entregas.a_tiempo} de {m.entregas.pedidos} a tiempo,"
                f" {m.costo.horas_extra:.1f} h extra, {m.plan.cajas_de_mas} cajas de más"
            )
            if m.plan.solver.get("corte") == "tiempo":
                print("    Aviso: cortó el límite de tiempo, no el de soluciones; el plan puede variar.")
    for o in demanda.opciones:
        marca = "recomendada" if o.clave == demanda.recomendada else ("cumple" if o.cumple else "no cumple")
        print(
            f"    salida {o.clave}: Bs {o.costo.total_bs:.0f},"
            f" {o.hoy.entregas.a_tiempo_pct:.0f} % a tiempo ({marca})"
        )


def _report(args: argparse.Namespace) -> int:
    # El README del repositorio se regenera solo con las salidas de siempre: un ``report`` sobre
    # otra carpeta (las pruebas, otro escenario) no le pisa las cifras publicadas.
    readme = args.readme
    if readme is None and not args.sin_readme and args.salidas.resolve() == config.SALIDAS.resolve():
        readme = config.RAIZ / "README.md"
    readme = None if args.sin_readme else readme
    for ruta in [
        *generar(args.salidas, args.imagenes, args.vias, args.unidad, readme),
        *galeria.generar(args.salidas, args.imagenes, readme),
    ]:
        print(f"  {ruta}")
    return 0


def _export_web(args: argparse.Namespace) -> int:
    destino = args.destino or args.salidas / "web"
    datos = exportar(args.salidas, destino)
    for nombre in datos:
        print(f"  {destino / nombre}: {(destino / nombre).stat().st_size / 1024:.0f} KB")
    if args.comparar is None:
        return 0
    faltan = [n for n in datos if not (args.comparar / n).exists()]
    if faltan:
        print(f"No están en {args.comparar}: {', '.join(faltan)}", file=sys.stderr)
        return 2
    resultado = comparar_con(datos, args.comparar)
    for nombre, cambios in resultado.items():
        rotas = [c for c in cambios if rompe(c)]
        nuevas = [c for c in cambios if not rompe(c)]
        if rotas:
            print(f"{nombre}: {len(rotas)} diferencias de estructura con {args.comparar}")
            for cambio in rotas:
                print(f"    {cambio}")
        else:
            print(f"{nombre}: la página de {args.comparar} lo puede leer (tiene todas sus claves)")
        if nuevas:
            print(f"{nombre}: {len(nuevas)} claves nuevas, que la página de hoy no lee")
            for cambio in nuevas:
                print(f"    {cambio}")
    return 1 if any(rompe(c) for cambios in resultado.values() for c in cambios) else 0


def parser() -> argparse.ArgumentParser:
    raiz = argparse.ArgumentParser(prog="python -m ruteo", description=__doc__.splitlines()[0])
    sub = raiz.add_subparsers(dest="comando", required=True)

    comun = argparse.ArgumentParser(add_help=False)
    comun.add_argument("--salidas", type=Path, default=config.SALIDAS, help="carpeta de salidas (outputs/)")
    comun.add_argument("--vias", type=Path, default=config.VIAS, help="red vial de OpenStreetMap (JSON)")

    b = sub.add_parser("build", parents=[comun], help="corre el ruteo y el combustible y escribe outputs/")
    b.add_argument(
        "--semilla", type=int, default=config.SEMILLA, help="ruteo; el combustible usa semilla + 1"
    )
    b.add_argument("--clientes", type=int, default=64)
    b.add_argument("--camiones", type=int, default=6)
    b.add_argument("--capacidad", type=int, default=90, help="cajas por camión")
    b.add_argument("--servicio-min", type=float, default=7.0, help="minutos de atención por cliente")
    b.add_argument(
        "--limite-soluciones", type=int, default=LIMITE_SOLUCIONES, help="corte de la búsqueda local"
    )
    b.add_argument(
        "--costo-fijo-camion", type=float, default=0.0, help="minutos equivalentes por camión usado"
    )
    b.add_argument("--sin-ventanas", action="store_true", help="no resuelve la variante con ventanas")
    b.add_argument(
        "--clientes-demanda-alta",
        type=int,
        default=config.CLIENTES_DEMANDA_ALTA,
        help="pedidos del día de demanda alta (misma semilla y flota)",
    )
    b.add_argument(
        "--limite-soluciones-demanda",
        type=int,
        default=LIMITE_SOLUCIONES_DEMANDA,
        help="corte de la búsqueda local en los días de demanda alta",
    )
    b.add_argument(
        "--sin-demanda", action="store_true", help="no corre el día de demanda alta ni el sin solución"
    )
    b.add_argument("--umbral", type=float, default=UMBRAL, help="umbral del z robusto (combustible)")
    b.add_argument(
        "--sin-calidad",
        action="store_true",
        help="no compara heurísticas ni calcula la cota, la robustez y el horario",
    )
    b.add_argument(
        "--dias-robustez", type=int, default=DIAS_SIMULADOS, help="días simulados por plan (robustez)"
    )
    b.add_argument(
        "--replicas-validacion",
        type=int,
        default=REPLICAS_VALIDACION,
        help="series por tamaño de anomalía en la validación del control de combustible",
    )
    b.set_defaults(func=_build)

    r = sub.add_parser("report", parents=[comun], help="figuras en docs/img/ y outputs/reporte.md")
    r.add_argument("--imagenes", type=Path, default=config.IMAGENES)
    r.add_argument(
        "--unidad", default=None, help="unidad de la serie de consumo (por defecto, la del ralentí)"
    )
    r.add_argument(
        "--readme",
        type=Path,
        default=None,
        help="README cuyo bloque de cifras se regenera (por defecto, el del repo si --salidas es outputs/)",
    )
    r.add_argument("--sin-readme", action="store_true", help="no toca ningún README")
    r.set_defaults(func=_report)

    w = sub.add_parser("export-web", parents=[comun], help="JSON de la página (ruteo y combustible)")
    w.add_argument("--destino", type=Path, default=None, help="carpeta de destino (outputs/web/)")
    w.add_argument(
        "--comparar", type=Path, default=None, help="carpeta con los JSON publicados (solo se leen)"
    )
    w.set_defaults(func=_export_web)
    return raiz


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    resultado: int = args.func(args)
    return resultado
