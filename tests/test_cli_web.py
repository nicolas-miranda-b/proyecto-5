"""De punta a punta con la línea de comandos: determinismo, reporte y JSON de la página."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ruteo import robustez as rb
from ruteo.cli import main
from ruteo.galeria import BLOQUES, marcas
from ruteo.reporte import MARCA_FIN, MARCA_INICIO
from ruteo.web import diferencias, esquema, rompe, ruteo_web

ESQUEMA_WEB = Path(__file__).parent / "datos" / "esquema_web.json"

#: Límite de soluciones para las pruebas: alcanza para escenarios de una docena de clientes.
LIMITE_PRUEBAS = 300
CHICO = [
    "--clientes",
    "12",
    "--camiones",
    "4",
    "--capacidad",
    "30",
    "--limite-soluciones",
    str(LIMITE_PRUEBAS),
    "--clientes-demanda-alta",
    "20",
    "--limite-soluciones-demanda",
    str(LIMITE_PRUEBAS),
    "--dias-robustez",
    "100",
    "--replicas-validacion",
    "5",
]

#: Claves que ``ruteo.json`` suma a las de la página publicada.
CLAVES_NUEVAS = ("escenarios", "recuperacion", "metodos", "robustez", "dia_en_el_tiempo", "recomendado")

#: Claves que ``combustible.json`` suma a las de la página publicada.
CLAVES_NUEVAS_COMBUSTIBLE = ("cusum", "validacion")


def _build(vias: Path, salidas: Path) -> None:
    assert main(["build", "--vias", str(vias), "--salidas", str(salidas), *CHICO]) == 0


@pytest.fixture(scope="module")
def salidas(archivo_vias: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    carpeta = tmp_path_factory.mktemp("outputs")
    _build(archivo_vias, carpeta)
    return carpeta


def _leer(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def test_build_escribe_las_salidas(salidas: Path) -> None:
    esperados = {
        "rutas_antes.geojson",
        "rutas_despues.geojson",
        "rutas_despues_ventanas.geojson",
        "rutas_recomendado.geojson",
        "comparacion.json",
        "resumen.json",
        "combustible_diario.csv",
        "combustible_alertas.csv",
        "combustible_sensibilidad.csv",
        "escenarios.json",
        "escenarios.csv",
        "recuperacion.csv",
        "pedidos_fuera.csv",
        "calidad.json",
        "linea_tiempo.json",
        "combustible_control.json",
    }
    assert esperados <= {p.name for p in salidas.iterdir()}
    geo = _leer(salidas / "rutas_despues.geojson")
    clientes = [f for f in geo["features"] if f["properties"]["tipo"] == "cliente"]
    assert len(clientes) == 12
    assert all(
        f["geometry"]["type"] == "LineString" for f in geo["features"] if f["properties"]["tipo"] == "ruta"
    )


def test_dos_corridas_dan_los_mismos_archivos(
    salidas: Path, archivo_vias: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    otra = tmp_path_factory.mktemp("outputs_otra")
    _build(archivo_vias, otra)
    for archivo in sorted(salidas.glob("*.*")):
        assert archivo.read_bytes() == (otra / archivo.name).read_bytes(), archivo.name


def test_report_dibuja_las_figuras(salidas: Path, archivo_vias: Path, tmp_path: Path) -> None:
    imagenes = tmp_path / "img"
    assert (
        main(["report", "--salidas", str(salidas), "--vias", str(archivo_vias), "--imagenes", str(imagenes)])
        == 0
    )
    nombres = {p.name for p in imagenes.iterdir()}
    assert {
        "mapa_rutas.png",
        "comparacion_barras.png",
        "sensibilidad_umbral.png",
        "escenarios.png",
        "recuperacion.png",
    } <= nombres
    assert any(n.startswith("consumo_U-") for n in nombres)
    reporte = (salidas / "reporte.md").read_text(encoding="utf-8")
    assert "simulados" in reporte
    assert "OpenStreetMap" in reporte
    assert "Sin solución factible con la flota de hoy" in reporte


def test_report_regenera_el_bloque_del_readme(salidas: Path, archivo_vias: Path, tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text(f"# Arriba\n\n{MARCA_INICIO}\ncifras viejas\n{MARCA_FIN}\n\nAbajo\n", encoding="utf-8")
    comun = ["--salidas", str(salidas), "--vias", str(archivo_vias), "--imagenes", str(tmp_path / "img")]
    assert main(["report", *comun, "--readme", str(readme)]) == 0
    texto = readme.read_text(encoding="utf-8")
    assert texto.startswith("# Arriba\n\n" + MARCA_INICIO + "\n")
    assert texto.endswith(MARCA_FIN + "\n\nAbajo\n")
    assert "cifras viejas" not in texto
    assert "Recomendada:" in texto
    # Dos veces da lo mismo, y sin marcas no se toca nada.
    assert main(["report", *comun, "--readme", str(readme)]) == 0
    assert readme.read_text(encoding="utf-8") == texto
    sin_marcas = tmp_path / "OTRO.md"
    sin_marcas.write_text("nada que tocar\n", encoding="utf-8")
    assert main(["report", *comun, "--readme", str(sin_marcas)]) == 0
    assert sin_marcas.read_text(encoding="utf-8") == "nada que tocar\n"


def test_report_escribe_los_bloques_del_plan_recomendado(
    salidas: Path, archivo_vias: Path, tmp_path: Path
) -> None:
    # El titular, la recomendación, las tablas de calidad y los límites salen de ``outputs/``.
    readme = tmp_path / "README.md"
    cuerpo = "\n\n".join(
        f"{inicio}\nviejo {nombre}\n{fin}" for nombre in BLOQUES for inicio, fin in [marcas(nombre)]
    )
    readme.write_text(f"# Arriba\n\n{cuerpo}\n\nAbajo\n", encoding="utf-8")
    comun = ["--salidas", str(salidas), "--vias", str(archivo_vias), "--imagenes", str(tmp_path / "img")]
    assert main(["report", *comun, "--readme", str(readme)]) == 0
    texto = readme.read_text(encoding="utf-8")
    assert texto.startswith("# Arriba\n\n") and texto.endswith("\n\nAbajo\n")
    assert "viejo" not in texto
    for nombre in BLOQUES:
        inicio, fin = marcas(nombre)
        assert texto.count(inicio) == texto.count(fin) == 1
    rec = _leer(salidas / "calidad.json")["recomendado"]
    holgura = rec["holgura_min"]
    assert f"**{holgura} minutos de holgura**" in texto  # el titular dice cuál es el plan
    assert f"Optimizado con {holgura} min de holgura (el recomendado)" in texto
    assert "Optimizado sin holgura (el paso anterior)" in texto
    assert "> **In English.**" in texto
    assert "como mucho" in texto and "a lo sumo" not in texto
    assert "Sin ventana móvil en el detector" in texto
    assert "La línea base no usa la misma regla los dos días" in texto
    assert "Alertas que eran anomalías (flota)" in texto
    assert {"metodos.png", "gantt.png", "robustez.png"} <= {p.name for p in (tmp_path / "img").iterdir()}
    # El reporte lleva las mismas tablas y los mismos límites.
    reporte = (salidas / "reporte.md").read_text(encoding="utf-8")
    assert f"{holgura} min de holgura (el recomendado)" in reporte
    assert "Límites de estas cifras" in reporte
    # Dos veces da lo mismo.
    assert main(["report", *comun, "--readme", str(readme)]) == 0
    assert readme.read_text(encoding="utf-8") == texto


def test_export_web_tiene_las_claves_de_la_pagina(salidas: Path, tmp_path: Path) -> None:
    destino = tmp_path / "web"
    assert main(["export-web", "--salidas", str(salidas), "--destino", str(destino)]) == 0
    esperado = _leer(ESQUEMA_WEB)
    for nombre in ("ruteo.json", "combustible.json"):
        assert diferencias(esperado[nombre], esquema(_leer(destino / nombre))) == [], nombre
    # Frente a la página publicada (el esquema sin las claves nuevas), solo se agregan claves.
    publicada = {k: v for k, v in esperado["ruteo.json"].items() if k not in CLAVES_NUEVAS}
    cambios = diferencias(publicada, esquema(_leer(destino / "ruteo.json")))
    assert cambios == [f"$.{k}: sobra" for k in CLAVES_NUEVAS]
    assert not any(rompe(c) for c in cambios)
    publicada = {k: v for k, v in esperado["combustible.json"].items() if k not in CLAVES_NUEVAS_COMBUSTIBLE}
    cambios = diferencias(publicada, esquema(_leer(destino / "combustible.json")))
    assert cambios == [f"$.{k}: sobra" for k in CLAVES_NUEVAS_COMBUSTIBLE]

    ruteo = _leer(destino / "ruteo.json")
    for plan in ("antes", "despues"):
        paradas = sorted(p for r in ruteo[plan]["rutas"] for p in r["paradas"])
        assert paradas == list(range(1, len(ruteo["clientes"]) + 1))  # índices 1..n, como lee la página
        assert ruteo[plan]["vehiculos"] == len(ruteo[plan]["rutas"])
    assert all(isinstance(r["min"], int) for r in ruteo["despues"]["rutas"])
    # «Después» es el optimizado con ventanas sin holgura (el paso anterior), y el ahorro es contra
    # él: la página de hoy lee las dos claves. El plan recomendado va aparte, en ``recomendado``.
    con = _leer(salidas / "comparacion.json")["con_ventanas"]
    assert ruteo["despues"]["km"] == con["despues"]["km"]
    assert ruteo["despues"]["horas"] == con["despues"]["horas"]
    assert [r["paradas"] for r in ruteo["despues"]["rutas"]] == [
        r["paradas"] for r in con["despues"]["rutas"]
    ]
    assert ruteo["ahorro"] == {k: con["ahorro"][k] for k in ("km", "km_pct", "horas", "horas_pct")}
    geo = _leer(salidas / "rutas_despues_ventanas.geojson")
    lineas = [f["geometry"]["coordinates"] for f in geo["features"] if f["properties"]["tipo"] == "ruta"]
    assert [r["linea"] for r in ruteo["despues"]["rutas"]] == lineas
    comb = _leer(destino / "combustible.json")
    assert len(comb["unidades"]) == 14
    assert all(len(u["l100"]) == comb["dias"] for u in comb["unidades"])

    assert list(ruteo["escenarios"]) == ["normal", "demanda_alta", "sin_solucion"]
    for dia in ruteo["escenarios"].values():
        for plan in ("manual", "optimizado"):
            cifras = dia[plan]
            assert cifras["a_tiempo"] <= cifras["entregados"] <= dia["pedidos"]
            assert cifras["entregados"] + cifras["no_entregados"] == dia["pedidos"]
    rec = ruteo["recuperacion"]
    assert [s["clave"] for s in rec["salidas"]] == ["alquiler", "segunda_vuelta", "postergar", "ventanas"]
    elegida = next(s for s in rec["salidas"] if s["clave"] == rec["recomendada"])
    assert elegida["cumple"]
    assert elegida["costo_bs"] == min(s["costo_bs"] for s in rec["salidas"] if s["cumple"])


def test_export_web_publica_el_plan_recomendado(salidas: Path, tmp_path: Path) -> None:
    destino = tmp_path / "web"
    assert main(["export-web", "--salidas", str(salidas), "--destino", str(destino)]) == 0
    ruteo = _leer(destino / "ruteo.json")
    rec, despues = ruteo["recomendado"], ruteo["despues"]
    calidad = _leer(salidas / "calidad.json")
    planes = {p["holgura_min"]: p for p in calidad["robustez"]["planes"]}
    # Es el plan con la holgura recomendada, con la forma de ``despues``.
    assert rec["holgura_min"] == rb.HOLGURA_RECOMENDADA_MIN
    con_holgura = planes[rec["holgura_min"]]
    assert set(despues) <= set(rec)
    assert all(set(r) == set(despues["rutas"][0]) for r in rec["rutas"])
    assert sorted(p for r in rec["rutas"] for p in r["paradas"]) == list(range(1, len(ruteo["clientes"]) + 1))
    assert rec["vehiculos"] == len(rec["rutas"]) == con_holgura["camiones"]
    assert all(r["carga"] <= ruteo["capacidad"] for r in rec["rutas"])
    geo = _leer(salidas / "rutas_recomendado.geojson")
    lineas = [f["geometry"]["coordinates"] for f in geo["features"] if f["properties"]["tipo"] == "ruta"]
    assert [r["linea"] for r in rec["rutas"]] == lineas
    # Sus cifras son las de la fila de esa holgura en la tabla de robustez.
    for clave in ("km", "horas", "costo_bs", "tardias_media", "p_alguna_tarde_pct", "tardias_p90"):
        assert rec[clave] == con_holgura[clave], clave
        assert rec["sin_holgura"][clave] == planes[0][clave], clave
    assert rec["histograma_tardias"] == con_holgura["histograma_tardias"]
    assert sum(rec["histograma_tardias"]) == rec["dias_simulados"]
    assert rec["sin_holgura"]["km"] == despues["km"]  # el paso anterior es el plan de ``despues``
    # En el plan cumple todas las ventanas que pidió el cliente, con la holgura de margen.
    assert rec["a_tiempo"] == rec["pedidos"] == len(ruteo["clientes"])
    ventana = {c["cliente"]: c["ventana_min"] for c in _leer(salidas / "comparacion.json")["clientes"]}
    for p in rec["paradas"]:
        abre, cierra = ventana[p["cliente"]]
        assert p["margen_min"] >= min(rec["holgura_min"], cierra - abre) - 0.11
    assert [p["cliente"] for p in rec["paradas"]] == [c for r in rec["rutas"] for c in r["paradas"]]
    # El ahorro es ``antes`` menos este plan, en km y en Bs.
    assert rec["ahorro"]["km"] == round(ruteo["antes"]["km"] - rec["km"], 1)
    manual = ruteo["escenarios"]["normal"]["manual"]["costo_bs"]
    assert rec["ahorro"]["costo_bs"] == manual - rec["costo_bs"]
    # Su horario es el de sus rutas, con las ventanas del cliente.
    horario = rec["dia_en_el_tiempo"]["horario"]
    assert [[p["cliente"] for p in c["paradas"]] for c in horario] == [r["paradas"] for r in rec["rutas"]]
    assert all(p["ventana_min"] == ventana[p["cliente"]] for c in horario for p in c["paradas"])
    assert len(rec["dia_en_el_tiempo"]["animacion"]["camiones"]) == rec["vehiculos"]
    # La distancia a la cota se calcula como la de los demás métodos.
    cota = ruteo["metodos"]["cota_manejo_min"]
    assert rec["sobre_cota_pct"] == round(100 * (rec["manejo_min"] / cota - 1), 1)
    assert rec["manejo_min"] >= cota


def test_el_plan_recomendado_no_cambia_las_claves_de_antes(salidas: Path, tmp_path: Path) -> None:
    # Las claves que la página ya lee salen idénticas, se calcule o no el plan recomendado.
    con = ruteo_web(salidas)
    sin_recomendado = tmp_path / "outputs"
    sin_recomendado.mkdir()
    for archivo in salidas.glob("*.*"):
        (sin_recomendado / archivo.name).write_bytes(archivo.read_bytes())
    calidad = _leer(sin_recomendado / "calidad.json")
    del calidad["recomendado"]
    (sin_recomendado / "calidad.json").write_text(json.dumps(calidad), encoding="utf-8")
    sin = ruteo_web(sin_recomendado)
    assert "recomendado" not in sin
    assert list(con) == [*sin, "recomendado"]
    assert {k: v for k, v in con.items() if k != "recomendado"} == sin


def test_export_web_sin_ventanas_publica_el_cvrp(archivo_vias: Path, tmp_path: Path) -> None:
    # Con ``build --sin-ventanas`` no hay CVRPTW: la página recibe el CVRP, con la misma estructura.
    salidas, destino = tmp_path / "outputs", tmp_path / "web"
    args = ["build", "--vias", str(archivo_vias), "--salidas", str(salidas), *CHICO]
    assert main([*args, "--sin-ventanas", "--sin-demanda", "--sin-calidad"]) == 0
    assert main(["export-web", "--salidas", str(salidas), "--destino", str(destino)]) == 0
    ruteo = _leer(destino / "ruteo.json")
    sin = _leer(salidas / "comparacion.json")["sin_ventanas"]
    assert ruteo["despues"]["km"] == sin["despues"]["km"]
    assert ruteo["ahorro"]["km"] == sin["ahorro"]["km"]
    assert "recomendado" not in ruteo  # sin CVRPTW no hay plan con holgura que recomendar
    publicada = {k: v for k, v in _leer(ESQUEMA_WEB)["ruteo.json"].items() if k not in CLAVES_NUEVAS}
    assert diferencias(publicada, esquema(ruteo)) == []


def test_export_web_compara_con_otra_copia(salidas: Path, tmp_path: Path) -> None:
    destino = tmp_path / "web"
    assert (
        main(["export-web", "--salidas", str(salidas), "--destino", str(destino), "--comparar", str(destino)])
        == 0
    )
    # La página de hoy, sin las claves nuevas, lo lee igual: una clave de más no rompe nada.
    hoy = tmp_path / "hoy"
    hoy.mkdir()
    ruteo = _leer(destino / "ruteo.json")
    for clave in CLAVES_NUEVAS:
        del ruteo[clave]
    comb = _leer(destino / "combustible.json")
    for clave in CLAVES_NUEVAS_COMBUSTIBLE:
        del comb[clave]
    (hoy / "ruteo.json").write_text(json.dumps(ruteo), encoding="utf-8")
    (hoy / "combustible.json").write_text(json.dumps(comb), encoding="utf-8")
    assert (
        main(["export-web", "--salidas", str(salidas), "--destino", str(destino), "--comparar", str(hoy)])
        == 0
    )
    # Una página que espera una clave que no está, o de otro tipo, sí se rompe.
    roto = tmp_path / "roto"
    roto.mkdir()
    ruteo["ahorro"]["km_por_dia"] = 1.0
    (roto / "ruteo.json").write_text(json.dumps(ruteo), encoding="utf-8")
    (roto / "combustible.json").write_text((destino / "combustible.json").read_text(encoding="utf-8"))
    assert (
        main(["export-web", "--salidas", str(salidas), "--destino", str(destino), "--comparar", str(roto)])
        == 1
    )


def test_diferencias_de_estructura() -> None:
    a = esquema({"x": 1, "y": [{"z": "a"}], "n": None})
    assert diferencias(a, esquema({"x": 1, "y": [{"z": "a"}], "n": 3})) == []  # nulo admite número
    assert diferencias(a, esquema({"x": "1", "y": [{"z": "a"}], "n": None})) == [
        "$.x: se esperaba 'número' y hay 'texto'"
    ]
    assert diferencias(a, esquema({"y": [{"z": "a", "w": 1}], "n": None})) == ["$.x: falta", "$.y[].w: sobra"]
    # Un campo que a veces es nulo toma la forma de los demás; formas distintas quedan «mixta».
    assert esquema([{"p": None, "q": [1]}, {"p": 2.5, "q": []}]) == [{"p": "número", "q": ["número"]}]
    assert esquema([{"p": 1}, {"p": "uno"}]) == ["mixta"]
