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

from django.conf import settings
from django.test import SimpleTestCase

from regalias import excel
from regalias.models import ClasificacionRegalias, EstadoProyectoRegalias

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
            salida += ["META PROGRAMADA", "AVANCE META", "CÓDIGO META PDD"]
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
