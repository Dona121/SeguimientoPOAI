"""Carga la programacion fisica de los proyectos de SIIFWEB desde la tabla InfoGeneral del reporte (hoja
IndicadoresPIIP de ReporteSIIFWEB_20261219.xlsx). Pedido del usuario, 22/12/2026.

La tabla trae una fila por vigencia, con la meta total repetida. Se agrupa por BPIN, indicador y meta total: cada
grupo es un indicador programado (meta total de MetaTotalIndicador, Acumula como viene, formulado en Si y sin metas
PDD) y sus filas son las vigencias (MetaVigencia, el cero incluido). La meta no se calcula sumando las vigencias:
en un indicador que no acumula la inflaria.

- Un proyecto que no esta registrado se omite y se informa; no se crea. Cuando se registre, se vuelve a correr.
- Un indicador que el proyecto ya tiene no se toca, ni sus vigencias: puede haberlo digitado el equipo.
- Los que no cuadran con su meta (lo que revisa el boton Verificar) se cargan como vienen y se informan.

    uv run python herramientas/cargar_programacion_fisica.py ARCHIVO.xlsx                         # muestra lo que haria
    uv run python herramientas/cargar_programacion_fisica.py ARCHIVO.xlsx --aplicar               # escribe
    uv run python herramientas/cargar_programacion_fisica.py ARCHIVO.xlsx --informe INFORME.xlsx  # el detalle, en Excel

Sin USAR_PRODUCCION=si va contra la sqlite local. Sin --aplicar hace todo dentro de una transaccion y la deshace, asi
que lo que muestra es lo que escribiria. El informe lleva el id de cada indicador creado, para poder deshacer solo esos.
"""
import os
import sys
from decimal import Decimal, InvalidOperation

HOJA, TABLA = "IndicadoresPIIP", "InfoGeneral"
COLUMNAS = ("BPIN", "NombreProyecto", "CodigoIndicador", "Indicador", "Acumula", "MetaTotalIndicador", "Vigencia",
            "MetaVigencia")
ACUMULA = {"si": True, "sí": True, "no": False}
MAXIMO = Decimal(10) ** 15          # 15 enteros, como el campo


def leer(ruta):
    """Las filas de la tabla InfoGeneral, como diccionarios con las COLUMNAS."""
    import openpyxl

    hoja = openpyxl.load_workbook(ruta, data_only=True)[HOJA]
    filas = [[c.value for c in fila] for fila in hoja[hoja.tables[TABLA].ref]]
    faltan = [c for c in COLUMNAS if c not in filas[0]]
    if faltan:
        raise ValueError(f"A la tabla {TABLA} le faltan columnas: {', '.join(faltan)}")
    posicion = {c: filas[0].index(c) for c in COLUMNAS}
    return [{c: fila[i] for c, i in posicion.items()} for fila in filas[1:]]


def _texto(valor):
    return "" if valor is None else str(valor).strip()


def _numero(valor):
    """El valor con los 5 decimales de la base, o None si no es un numero que quepa en ella."""
    try:
        numero = Decimal(_texto(valor)).quantize(Decimal("0.00001"))
    except InvalidOperation:
        return None
    return numero if 0 <= numero < MAXIMO else None


def agrupar(filas):
    """(grupos, omitidas). Un grupo por BPIN, indicador y meta total, con sus vigencias; omitidas, [(bpin, codigo,
    nombre del proyecto, motivo)]. Lo que la base no admite, o seria escoger entre dos valores, se omite entero."""
    grupos, problemas, nombres = {}, {}, {}
    for f in filas:
        bpin, codigo = _texto(f["BPIN"]), _texto(f["CodigoIndicador"])
        clave = (bpin, codigo)
        nombres.setdefault(clave, _texto(f["NombreProyecto"]))
        if not codigo:
            problemas[clave] = "La fila no trae indicador"
            continue
        meta, valor = _numero(f["MetaTotalIndicador"]), _numero(f["MetaVigencia"])
        acumula = ACUMULA.get(_texto(f["Acumula"]).lower())
        vigencia = f["Vigencia"]
        if not meta or valor is None or acumula is None or not isinstance(vigencia, int):
            problemas[clave] = "Meta total, vigencia, valor o Acumula vacíos o no válidos"
            continue
        grupo = grupos.setdefault((bpin, codigo, meta), {"bpin": bpin, "codigo": codigo, "meta": meta,
                                                         "acumula": acumula, "vigencias": {}})
        # El mismo indicador en dos objetivos del proyecto trae la vigencia repetida: es una sola
        if grupo["vigencias"].setdefault(vigencia, valor) != valor:
            problemas[clave] = f"La vigencia {vigencia} trae dos valores distintos"
        if grupo["acumula"] != acumula:
            problemas[clave] = "Acumula trae Si y No para el mismo indicador"
    vistos = set()
    for bpin, codigo, _meta in grupos:
        if (bpin, codigo) in vistos:
            problemas[bpin, codigo] = "El indicador trae dos metas totales distintas"
        vistos.add((bpin, codigo))
    validos = [g for g in grupos.values() if (g["bpin"], g["codigo"]) not in problemas]
    return validos, [(b, c, nombres[b, c], motivo) for (b, c), motivo in problemas.items()]


def cargar(filas, aplicar=False):
    """Carga las filas de leer(). Devuelve {"creados": [grupo, con "id" y "cuadra"], "existentes": [grupo],
    "omitidas": [(bpin, codigo, nombre del proyecto, motivo)]}."""
    from django.db import transaction

    from siifweb.models import (IndicadorCatalogo, ProgramacionFisica, ProgramacionIndicador, Proyecto,
                                listado_vigencias)

    grupos, omitidas = agrupar(filas)
    nombres = {_texto(f["BPIN"]): _texto(f["NombreProyecto"]) for f in filas}
    admitidas = {v for v, _ in listado_vigencias()}
    creados, existentes = [], []
    with transaction.atomic():
        proyectos = dict(Proyecto.objects.filter(bpin__in={g["bpin"] for g in grupos}).values_list("bpin", "pk"))
        indicadores = dict(IndicadorCatalogo.objects.filter(codigo__in={g["codigo"] for g in grupos})
                           .values_list("codigo", "pk"))
        guardados = set(ProgramacionIndicador.objects.values_list("proyecto_id", "indicador_id"))
        for g in grupos:
            proyecto, indicador = proyectos.get(g["bpin"]), indicadores.get(g["codigo"])
            motivo = ("El proyecto no está registrado" if proyecto is None
                      else "El indicador no está en el catálogo" if indicador is None
                      else "Tiene vigencias que el sistema no admite" if set(g["vigencias"]) - admitidas else "")
            if motivo:
                omitidas.append((g["bpin"], g["codigo"], nombres[g["bpin"]], motivo))
            elif (proyecto, indicador) in guardados:
                existentes.append(g)
            else:
                creados.append({**g, "objeto": ProgramacionIndicador(
                    proyecto_id=proyecto, indicador_id=indicador, acumula=g["acumula"], meta_total=g["meta"],
                    formulado=True)})
        ProgramacionIndicador.objects.bulk_create([g["objeto"] for g in creados])
        ProgramacionFisica.objects.bulk_create([
            ProgramacionFisica(indicador_programado=g["objeto"], vigencia=v, valor=valor)
            for g in creados for v, valor in sorted(g["vigencias"].items())])
        for g in creados:
            objeto = g.pop("objeto")
            g["id"], g["cuadra"] = objeto.pk, objeto.cuadra(g["vigencias"].values())
        if not aplicar:
            transaction.set_rollback(True)
    return {"creados": creados, "existentes": existentes, "omitidas": omitidas}


def _vigencias(grupo):
    return " - ".join(f"{v}: {valor.normalize():f}" for v, valor in sorted(grupo["vigencias"].items()))


def escribir_informe(resultado, ruta):
    import openpyxl

    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    encabezado = ("id", "BPIN", "Indicador", "Acumula", "Meta total", "Vigencias")

    def fila(g):
        return (g.get("id"), g["bpin"], g["codigo"], "Si" if g["acumula"] else "No", g["meta"], _vigencias(g))

    for titulo, columnas, filas in (
            ("Cargados", encabezado, [fila(g) for g in resultado["creados"]]),
            ("No cuadran", encabezado, [fila(g) for g in resultado["creados"] if not g["cuadra"]]),
            ("Ya estaban", encabezado, [fila(g) for g in resultado["existentes"]]),
            ("Omitidos", ("BPIN", "Indicador", "Proyecto", "Motivo"), resultado["omitidas"])):
        hoja = libro.create_sheet(titulo)
        hoja.append(columnas)
        for f in filas:
            hoja.append(f)
        hoja.freeze_panes = "A2"
        for letra in "ABCDEF":
            hoja.column_dimensions[letra].width = 24
    libro.save(ruta)


def main():
    import argparse
    from collections import Counter

    import django

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("archivo", help="el ReporteSIIFWEB en Excel")
    parser.add_argument("--aplicar", action="store_true", help="escribe los cambios (sin esto solo los muestra)")
    parser.add_argument("--informe", help="Excel donde queda el detalle")
    args = parser.parse_args()

    # La carpeta de la app, para importar config
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("SECRET_KEY", "solo-local")
    django.setup()

    from django.conf import settings

    base = settings.DATABASES["default"]
    print(f"Base: {base.get('HOST') or base['NAME']}")
    r = cargar(leer(args.archivo), aplicar=args.aplicar)
    creados = r["creados"]
    print(f"Proyectos: {len({g['bpin'] for g in creados})}")
    print(f"Indicadores: {len(creados)}")
    print(f"Vigencias: {sum(len(g['vigencias']) for g in creados)}")
    print(f"Ya estaban y no se tocan: {len(r['existentes'])}")
    for motivo, n in Counter(o[3] for o in r["omitidas"]).items():
        print(f"Omitidos - {motivo}: {n}")
    print("\nNo cuadran con su meta total:")
    for g in creados:
        if not g["cuadra"]:
            print(f"  {g['bpin']} {g['codigo']} - acumula {'Si' if g['acumula'] else 'No'} - meta {g['meta'].normalize():f} - "
                  f"{_vigencias(g)}")
    if args.informe:
        escribir_informe(r, args.informe)
        print(f"\nInforme: {args.informe}")
    print("\nCambios escritos." if args.aplicar else "\nNo se escribio nada: para escribir, --aplicar.")


if __name__ == "__main__":
    main()
