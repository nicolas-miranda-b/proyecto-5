"""De punta a punta con la línea de comandos: determinismo, reporte y JSON de la página."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ruteo.cli import main
from ruteo.reporte import MARCA_FIN, MARCA_INICIO
from ruteo.web import diferencias, esquema, rompe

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
CLAVES_NUEVAS = ("escenarios", "recuperacion", "metodos", "robustez", "dia_en_el_tiempo")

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
    # «Después» es el plan recomendado, el optimizado con ventanas, y el ahorro es contra él.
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
