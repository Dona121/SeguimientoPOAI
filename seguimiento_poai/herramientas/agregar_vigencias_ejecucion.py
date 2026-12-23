"""Agrega al reporte de ejecucion de los indicadores que descarga el PIIP las columnas VigenciaReportada y
VigenciaProgramada, que pide su carga (tipo "Ejecucion de los indicadores de los proyectos en PIIP"). 23/12/2026.

La reportada es la Vigencia del reporte. La programada no la trae el PIIP: se llena con la programacion fisica del
aplicativo y queda en el archivo, para revisarla o corregirla antes de cargarlo:

- el reporte trae meta en el año: el mismo año. Si tambien habia meta en años anteriores, la nota pide revisarlo;
- meta 0 en el año y un solo año anterior con meta: ese año;
- meta 0 en el año y varios años anteriores con meta: vacia, hay que escribirla (sin ella la carga omite la fila);
- meta 0 en el año y sin años anteriores con meta: el mismo año, si esta programado aunque sea en cero.

La columna NotaVigencia dice el motivo cuando no es el mismo año o hay que revisar. Escribe una copia junto al original,
<nombre>_con_vigencias.xlsx, y no reemplaza una que ya exista: puede tener correcciones.

    uv run python herramientas/agregar_vigencias_ejecucion.py REPORTE.xlsx [OTRO.xlsx ...]

Solo lee la base. Sin USAR_PRODUCCION=si, la sqlite local.
"""
import os
import sys
from pathlib import Path

NUEVAS = ("VigenciaReportada", "VigenciaProgramada", "NotaVigencia")


def vigencia_programada(reportada, meta, programacion):
    """(vigencia o None, nota). meta: la del reporte; programacion: {vigencia: meta} del indicador, {} si no esta."""
    if not programacion:
        return (reportada if meta else None), "El indicador no está programado en el proyecto"
    anteriores = sorted(v for v, valor in programacion.items() if v < reportada and valor)
    lista = " y ".join(map(str, anteriores))
    if meta:
        return reportada, f"Revisar: también tiene meta en {lista}" if anteriores else ""
    if len(anteriores) == 1:
        return anteriores[0], f"Sin meta en {reportada}; programado en {lista}"
    if anteriores:
        return None, f"Escribir la vigencia programada: tiene meta en {lista}"
    if reportada in programacion:
        return reportada, ""
    return None, f"Escribir la vigencia programada: no tiene meta hasta {reportada}"


def agregar(ruta, destino):
    """Escribe en destino la copia con las columnas. Devuelve [(bpin, codigo, reportada, programada, nota)]."""
    import openpyxl
    from openpyxl.utils import get_column_letter

    from siifweb.cargas import cantidad_reportada, entero, texto
    from siifweb.models import ProgramacionFisica

    libro = openpyxl.load_workbook(ruta)
    hoja = libro.worksheets[0]
    encabezado = [texto(c.value) for c in hoja[1]]
    faltan = [c for c in ("Bpin", "CodigoIndicador", "Vigencia", "MetaVigencia") if c not in encabezado]
    if faltan or set(NUEVAS) & set(encabezado):
        raise ValueError(f"Al reporte le faltan columnas: {', '.join(faltan)}" if faltan
                         else "El reporte ya tiene las columnas de las vigencias")
    i_bpin, i_codigo, i_vigencia, i_meta = (encabezado.index(c) for c in ("Bpin", "CodigoIndicador", "Vigencia",
                                                                          "MetaVigencia"))
    filas = [[c.value for c in fila] for fila in hoja.iter_rows(min_row=2)]
    programacion = {}
    for bpin, codigo, vigencia, valor in ProgramacionFisica.objects.filter(
            indicador_programado__proyecto__bpin__in={texto(f[i_bpin]) for f in filas}).values_list(
            "indicador_programado__proyecto__bpin", "indicador_programado__indicador__codigo", "vigencia", "valor"):
        programacion.setdefault((bpin, codigo), {})[vigencia] = valor

    # Al lado de la Vigencia; los anchos no se corren solos
    desde, anchos = i_vigencia + 2, {i: hoja.column_dimensions[get_column_letter(i)].width
                                     for i in range(1, hoja.max_column + 1)}
    hoja.insert_cols(desde, len(NUEVAS))
    for i, ancho in anchos.items():
        hoja.column_dimensions[get_column_letter(i + len(NUEVAS) if i >= desde else i)].width = ancho
    for n, (nombre, ancho) in enumerate(zip(NUEVAS, (18, 19, 55))):
        hoja.cell(1, desde + n, nombre)._style = hoja.cell(1, i_vigencia + 1)._style
        hoja.column_dimensions[get_column_letter(desde + n)].width = ancho
    resultado = []
    for numero, f in enumerate(filas, start=2):
        bpin, codigo, reportada = texto(f[i_bpin]), texto(f[i_codigo]), entero(f[i_vigencia])
        if not bpin:
            continue
        programada, nota = vigencia_programada(reportada, cantidad_reportada(f[i_meta]),
                                               programacion.get((bpin, codigo), {}))
        for n, valor in enumerate((reportada, programada, nota or None)):
            hoja.cell(numero, desde + n, valor)
        resultado.append((bpin, codigo, reportada, programada, nota))
    if hoja.auto_filter.ref:
        hoja.auto_filter.ref = hoja.dimensions
    libro.save(destino)
    return resultado


def main():
    import argparse

    import django

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("archivos", nargs="+")
    args = parser.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("SECRET_KEY", "solo-local")
    django.setup()

    for ruta in map(Path, args.archivos):
        destino = ruta.with_name(f"{ruta.stem}_con_vigencias.xlsx")
        if destino.exists():
            print(f"{destino.name}: ya existe, no se reemplaza")
            continue
        filas = agregar(ruta, destino)
        print(f"{destino.name}: {len(filas)} filas")
        for bpin, codigo, _reportada, programada, nota in filas:
            if nota:
                print(f"  {bpin} {codigo}: {programada or 'vacía'} - {nota}")


if __name__ == "__main__":
    main()
