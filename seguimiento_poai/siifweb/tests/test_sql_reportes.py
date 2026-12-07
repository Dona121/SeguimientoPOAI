"""Los scripts de sql/ (reportes de Excel por ODBC) nombran tablas y columnas que existen.

No corren el SQL (es de Postgres y las pruebas usan sqlite): leen los nombres. Si un cambio de
modelos renombra o borra una tabla o columna que usa un script, esta prueba falla y hay que
actualizar el script (y, en produccion, volver a crear la vista: ver el encabezado de
sql/vista_seguimiento_proyectos.sql). Desde el 2/12/2026 tambien revisa las vistas de regalias
(sql/vista_regalias_*.sql) y sus tablas regalias_.
"""
import re
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.test import SimpleTestCase

CARPETA = Path(settings.BASE_DIR).parent / "sql"
PALABRAS = {"on", "where", "group", "join", "left", "inner", "order", "as", "and", "limit", "using"}
TABLA = r"(?:siifweb|regalias)_[a-z_]+"


def columnas_por_tabla():
    tablas = {}
    for modelo in apps.get_models(include_auto_created=True):
        # Union: los proxies (ProyectoDepartamento...) comparten la tabla y no tienen campos propios
        tablas.setdefault(modelo._meta.db_table, set()).update(f.column for f in modelo._meta.local_fields)
    return tablas


def sin_comentarios(texto):
    return re.sub(r"--[^\n]*", "", texto)


def nombres_de_columna(script):
    return re.findall(r'\bas\s+"([^"]+)"', sin_comentarios(script.read_text(encoding="utf-8")))


class ScriptsSql(SimpleTestCase):
    def setUp(self):
        self.scripts = sorted(CARPETA.glob("*.sql"))
        if not self.scripts:
            self.skipTest("No esta la carpeta sql/")
        self.tablas = columnas_por_tabla()

    def test_las_tablas_existen(self):
        for script in self.scripts:
            usadas = set(re.findall(rf"\b({TABLA})\b", sin_comentarios(script.read_text(encoding="utf-8"))))
            with self.subTest(script=script.name):
                self.assertTrue(usadas)
                self.assertEqual(usadas - set(self.tablas), set(), "tablas que ya no existen")

    def test_las_columnas_existen(self):
        for script in self.scripts:
            texto = sin_comentarios(script.read_text(encoding="utf-8"))
            alias = {}
            for tabla, nombre in re.findall(rf"\b({TABLA})\s+(?:as\s+)?([a-z_]+)\b", texto):
                if nombre not in PALABRAS:
                    alias.setdefault(nombre, set()).add(tabla)
            faltan = set()
            for nombre, columna in re.findall(r"\b([a-z_]+)\.([a-z_]+)\b", texto):
                if nombre in alias and not any(columna in self.tablas.get(t, set()) for t in alias[nombre]):
                    faltan.add(f"{nombre}.{columna}")
            with self.subTest(script=script.name):
                self.assertEqual(faltan, set(), "columnas que ya no existen")

    def test_las_vistas_no_repiten_nombres_ni_pasan_de_63_bytes(self):
        vistas = sorted(CARPETA.glob("vista_*.sql"))
        # seguimiento_proyectos, las tres de regalias y, desde el 7/12/2026, indicadores y seguimiento fisico
        self.assertGreaterEqual(len(vistas), 6)
        self.assertGreater(len(nombres_de_columna(CARPETA / "vista_seguimiento_proyectos.sql")), 50)
        for script in vistas:
            nombres = nombres_de_columna(script)
            with self.subTest(script=script.name):
                self.assertGreaterEqual(len(nombres), 10)     # la de indicadores de regalias tiene 13
                self.assertEqual(len(nombres), len(set(nombres)), "columnas repetidas")
                self.assertEqual([n for n in nombres if len(n.encode("utf-8")) > 63], [])
