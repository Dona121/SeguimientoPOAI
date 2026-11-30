"""Catalogo PIIP: el catalogo MGA completo de las versiones 2021, 2025 y 2026 (29/11/2026).

Los datos estan en datos/catalogo_mga_consolidado.json.gz, que genera
modelos-metas/generar_datos_catalogo_consolidado.py desde
"ConsolidadoCatalogoMGA2021-2025-2026_20261129.xlsx"; no se editan a mano.

Hasta ahora el catalogo PIIP solo tenia los productos e indicadores de los proyectos. Desde esta
migracion tiene todos, para cubrir los proyectos viejos formulados con productos que ya no estan
en la version actual:
  - Cruza por codigo. Lo que ya estaba se actualiza en su lugar (mismo id: las formulaciones, la
    programacion de regalias y la homologacion no se tocan) y lo demas se crea.
  - Cada indicador queda con las versiones en que esta y si es el principal de su producto.
  - La descripcion del producto va por version (DescripcionProductoCatalogo): cambia entre una
    version y otra. Solo las que tienen texto.
  - "Medido a traves de" y la unidad se comparten con el plan: se comparan sin mayusculas ni
    tildes, se usa el que ya este y se crean los que falten.
  - Los indicadores sin homologar se homologan con el del plan de su mismo codigo, como siempre.
Al revertir no se borran los productos ni los indicadores (no se sabe cuales trajo esta).
"""
import gzip
import json
import unicodedata
from pathlib import Path

from django.db import migrations

APP = "siifweb"
ARCHIVO = Path(__file__).resolve().parent / "datos" / "catalogo_mga_consolidado.json.gz"
LOTE = 1000


def _normal(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto.strip().casefold())
                   if unicodedata.category(c) != "Mn")


def _por_nombre(modelo, nombres):
    """{nombre: id}, creando los que falten. Uno que ya este, aunque cambie en mayusculas o
    tildes, se usa tal como esta."""
    ids = {_normal(nombre): pk for pk, nombre in modelo.objects.values_list("pk", "nombre")}
    nuevos = {_normal(n): n for n in nombres if _normal(n) not in ids}
    modelo.objects.bulk_create([modelo(nombre=n) for n in nuevos.values()], batch_size=LOTE)
    ids = {_normal(nombre): pk for pk, nombre in modelo.objects.values_list("pk", "nombre")}
    return {n: ids[_normal(n)] for n in nombres}


def _crear_o_actualizar(modelo, filas, campos):
    """filas: {codigo: {campo: valor}}. Crea las que faltan y actualiza las que cambian."""
    existentes = {o.codigo: o for o in modelo.objects.all()}
    crear, cambiar = [], []
    for codigo, valores in filas.items():
        objeto = existentes.get(codigo)
        if objeto is None:
            crear.append(modelo(codigo=codigo, **valores))
        elif any(getattr(objeto, c) != v for c, v in valores.items()):
            for c, v in valores.items():
                setattr(objeto, c, v)
            cambiar.append(objeto)
    modelo.objects.bulk_create(crear, batch_size=LOTE)
    modelo.objects.bulk_update(cambiar, campos, batch_size=LOTE)
    return dict(modelo.objects.values_list("codigo", "pk"))


def cargar(apps, schema_editor):
    m = {nombre: apps.get_model(APP, nombre) for nombre in (
        "VersionCatalogoMGA", "MedidoATravesDe", "UnidadMedida", "ProductoCatalogo", "IndicadorCatalogo",
        "DescripcionProductoCatalogo", "IndicadorMGA")}
    datos = json.loads(gzip.decompress(ARCHIVO.read_bytes()))

    versiones = [m["VersionCatalogoMGA"].objects.get_or_create(nombre=n, defaults={"fecha": f})[0].pk
                 for n, f in datos["versiones"]]
    medido = _por_nombre(m["MedidoATravesDe"], {p[2] for p in datos["productos"]})
    unidad = _por_nombre(m["UnidadMedida"], {i[3] for i in datos["indicadores"]})

    productos = _crear_o_actualizar(
        m["ProductoCatalogo"],
        {codigo: {"nombre": nombre, "medido_a_traves_de_id": medido[med]} for codigo, nombre, med in datos["productos"]},
        ["nombre", "medido_a_traves_de"])
    indicadores = _crear_o_actualizar(
        m["IndicadorCatalogo"],
        {codigo: {"producto_id": productos[prod], "nombre": nombre, "unidad_medida_id": unidad[uni],
                  "principal": principal}
         for codigo, prod, nombre, uni, principal, _ in datos["indicadores"]},
        ["producto", "nombre", "unidad_medida", "principal"])

    Version = m["IndicadorCatalogo"].versiones.through
    Version.objects.bulk_create(
        [Version(indicadorcatalogo_id=indicadores[codigo], versioncatalogomga_id=versiones[v])
         for codigo, _, _, _, _, indices in datos["indicadores"] for v in indices],
        batch_size=LOTE, ignore_conflicts=True)
    m["DescripcionProductoCatalogo"].objects.bulk_create(
        [m["DescripcionProductoCatalogo"](producto_id=productos[codigo], version_id=versiones[v], descripcion=texto)
         for codigo, v, texto in datos["descripciones"]],
        batch_size=LOTE, ignore_conflicts=True)

    # La homologacion de siempre: solo por codigo y solo los que no la tienen
    del_plan = dict(m["IndicadorMGA"].objects.exclude(codigo=None).values_list("codigo", "pk"))
    sin = list(m["IndicadorCatalogo"].objects.filter(indicador_pdd__isnull=True, codigo__in=list(del_plan)))
    for indicador in sin:
        indicador.indicador_pdd_id, indicador.homologado_por_codigo = del_plan[indicador.codigo], True
    m["IndicadorCatalogo"].objects.bulk_update(sin, ["indicador_pdd", "homologado_por_codigo"], batch_size=LOTE)


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0030_catalogo_mga_por_version"),
    ]

    operations = [
        migrations.RunPython(cargar, migrations.RunPython.noop),
    ]
