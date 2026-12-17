"""Las vistas de regalias para Excel (sql/vista_regalias_*.sql, pedido del usuario, 2/12/2026) siguen las hojas
de la matriz (regalias/excel.py): las mismas columnas en el mismo orden, sin las de formula (el equipo las pone
en Excel), con META PROGRAMADA, AVANCE META y CÓDIGO META PDD (7/12/2026) despues de SECTOR (en el
departamento, en lugar del INDICADOR DE PRODUCTO MGA). Si la matriz cambia una columna y la vista no, esta prueba falla: hay que actualizar el script y
volver a crear la vista en Supabase (sql/README.md, "Vistas de regalias").

No corren el SQL (es de Postgres): leen los nombres. Que la consulta de lo mismo que la matriz se comprobo en
produccion, en solo lectura, al crearlas.
"""
import re
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.test import SimpleTestCase

from regalias import excel, reporte_indicadores, reporte_seguimiento
from regalias.models import ClasificacionRegalias, EstadoProyectoRegalias
from siifweb.models import Mes

CARPETA = Path(settings.BASE_DIR).parent / "sql"
# Con el nombre de la matriz pasa de 63 bytes y Postgres lo corta
DIAS_CORTO = "DIAS DESDE LA SUSCRIPCIÓN HASTA LA FECHA DEL ACTA DE INICIO"


def columnas_esperadas(columnas, departamento, con_formulas=True):
    formulas = set(excel.formulas(columnas, 3, departamento)) if con_formulas else set()
    salida = []
    for columna in columnas:
        if columna in formulas or columna == "INDICADOR DE PRODUCTO MGA":
            continue
        salida.append(DIAS_CORTO if columna == excel.DIAS[2] else columna)
        if columna == "SECTOR":
            salida += ["META PROGRAMADA", "AVANCE META", "CÓDIGO META PDD", "INDICADORES NO FORMULADOS"]
    return salida


def leer(vista):
    texto = re.sub(r"--[^\n]*", "", (CARPETA / f"vista_{vista}.sql").read_text(encoding="utf-8"))
    return texto, re.findall(r'\bas\s+"([^"]+)"', texto)


class LasVistasSiguenLaMatriz(SimpleTestCase):
    def setUp(self):
        if not CARPETA.exists():
            self.skipTest("No esta la carpeta sql/")

    def test_departamento(self):
        texto, nombres = leer("regalias_departamento")
        self.assertEqual(nombres, columnas_esperadas(
            [*excel.H1_GENERALES, *excel.H1_CALIFICACION, *excel.H1_EVALUACION], departamento=True))
        self.assertNotIn("CALIFICACIÓN INFORMACIÓN A TIEMPO", nombres)     # en el departamento es formula
        self.assertIn(f"rcl.codigo = '{ClasificacionRegalias.DEPARTAMENTO}'", texto)
        self.assertIn(f"('{EstadoProyectoRegalias.CERRADO}', '{EstadoProyectoRegalias.DESAPROBADO}')", texto)

    def test_descentralizadas(self):
        texto, nombres = leer("regalias_descentralizadas")
        self.assertEqual(nombres, columnas_esperadas(
            [*excel.DESC_GENERALES, *excel.DESC_CALIFICACION, *excel.DESC_EVALUACION], departamento=False))
        self.assertIn("CALIFICACIÓN INFORMACIÓN A TIEMPO", nombres)        # aqui se digita
        self.assertIn(f"rcl.codigo = '{ClasificacionRegalias.DESCENTRALIZADA}'", texto)

    def test_municipios(self):
        texto, nombres = leer("regalias_municipios")
        self.assertEqual(nombres, columnas_esperadas(excel.MUN, departamento=False, con_formulas=False))
        self.assertIn(f"rcl.codigo = '{ClasificacionRegalias.MUNICIPIO}'", texto)

    def test_sin_columnas_de_formula(self):
        formulas = {"DESEMPEÑO EN EL CRONOGRAMA", "DESEMPEÑO EN EL COSTO", "COLUMNA APOYO", "COLUMNA APOYO 2",
                    "BRECHA FISICO - FINANCIERA", "CALIFICACIÓN EJECUCIÓN DEL PROYECTO"}
        for vista in ("regalias_departamento", "regalias_descentralizadas", "regalias_municipios"):
            with self.subTest(vista=vista):
                self.assertEqual(formulas & set(leer(vista)[1]), set())

    def test_la_nota_de_importacion_es_la_de_la_matriz(self):
        for vista in ("regalias_departamento", "regalias_descentralizadas", "regalias_municipios"):
            with self.subTest(vista=vista):
                self.assertIn(f"not like '{excel.NOTA_DE_IMPORTACION}%'", leer(vista)[0])


class LasVistasSiguenLosReportes(SimpleTestCase):
    """reportes.regalias_indicadores y reportes.regalias_seguimiento_fisico (pedido del usuario, 7/12/2026): los
    reportes "Indicadores proyectos regalias" y "Seguimiento fisico de regalias" como vistas, con sus columnas en
    el mismo orden y "Clasificación" al final. Que den las mismas filas se comprobo en la sqlite local al crearlas
    (el SQL corre igual en sqlite y en Postgres)."""

    def setUp(self):
        if not CARPETA.exists():
            self.skipTest("No esta la carpeta sql/")

    def revisar(self, vista, columnas):
        texto, nombres = leer(vista)
        self.assertEqual(nombres, [c[1] for c in columnas] + ["Clasificación"])
        clasificaciones = (ClasificacionRegalias.DEPARTAMENTO, ClasificacionRegalias.DESCENTRALIZADA,
                           ClasificacionRegalias.MUNICIPIO)
        self.assertIn("rcl.codigo in (%s)" % ", ".join(f"'{c}'" for c in clasificaciones), texto)
        for texto_fijo in reporte_seguimiento.ACUMULACION.values():
            self.assertIn(f"'{texto_fijo}'", texto)
        return texto

    def test_indicadores(self):
        self.revisar("regalias_indicadores", reporte_indicadores.COLUMNAS)

    def test_seguimiento_fisico(self):
        texto = self.revisar("regalias_seguimiento_fisico", reporte_seguimiento.COLUMNAS)
        for numero, mes in enumerate((m.label for m in Mes), start=1):
            self.assertIn(f"when {numero} then '{mes}'", texto)


class LaVistaDeProyectosEIndicadores(SimpleTestCase):
    """reportes.regalias_proyectos_indicadores (pedido del usuario, 7/12/2026): una fila por proyecto, con sus
    productos, indicadores, programacion y avances en lineas, cuantos y cuales indicadores coinciden con el
    indicador MGA de su meta PDD y cuantos y cuales no, y si tiene evidencias. Que de lo mismo que los modelos se comprobo en la sqlite local al crearla (dandole a sqlite chr y
    trim_scale, que son de Postgres)."""

    def setUp(self):
        if not CARPETA.exists():
            self.skipTest("No esta la carpeta sql/")

    def test_columnas_y_textos(self):
        texto, nombres = leer("regalias_proyectos_indicadores")
        self.assertEqual(nombres, [
            "BPIN", "Nombre del Proyecto", "Entidad o Secretaría", "Entidad Ejecutora", "Municipios", "Clasificación",
            "Estado del Proyecto", "Avance Físico", "Avance Financiero", "Productos", "Indicadores",
            "Cuántos Coinciden MGA - PDD", "Cuáles Coinciden MGA - PDD", "Cuántos No Coinciden MGA - PDD",
            "Cuáles No Coinciden MGA - PDD", "Programación de los Indicadores", "Avance de los Indicadores",
            "Tiene Evidencias", "Enlaces de las Evidencias"])
        clasificaciones = (ClasificacionRegalias.DEPARTAMENTO, ClasificacionRegalias.DESCENTRALIZADA,
                           ClasificacionRegalias.MUNICIPIO)
        self.assertIn("rcl.codigo in (%s)" % ", ".join(f"'{c}'" for c in clasificaciones), texto)
        for texto_fijo in [*reporte_seguimiento.ACUMULACION.values(), "Principal", "Secundario", "Formulado",
                           "No formulado"]:
            self.assertIn(f"'{texto_fijo}'", texto)
        for numero, mes in enumerate((m.label for m in Mes), start=1):
            self.assertIn(f"when {numero} then '{mes}'", texto)

    def test_el_enlace_de_las_evidencias_es_el_del_bucket(self):
        """El enlace publico se arma con el proyecto de Supabase y el bucket de settings (sin prefijo: location "")."""
        texto, _ = leer("regalias_proyectos_indicadores")
        proyecto = urlparse(settings.AWS_S3_ENDPOINT_URL).netloc.split(".")[0]
        self.assertIn(f"'https://{proyecto}.supabase.co/storage/v1/object/public/{settings.AWS_STORAGE_BUCKET_NAME}/', "
                      "rev.evidencia", texto)
