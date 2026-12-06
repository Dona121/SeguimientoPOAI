"""El script que registra los municipios de otros departamentos y los vincula a los proyectos de regalias
(herramientas/registrar_municipios_dane.py, 6/12/2026)."""
import importlib.util
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from siifweb.models import Departamento, Municipio

from regalias.models import CambioProyectoRegalias
from regalias.tests import fabricas

RUTA = Path(__file__).resolve().parents[2] / "herramientas" / "registrar_municipios_dane.py"
_spec = importlib.util.spec_from_file_location("registrar_municipios_dane", RUTA)
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)

TOTAL = sum(len(lista) for lista in script.MUNICIPIOS.values())


class RegistrarMunicipios(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Como en produccion: los tres de fuera con Sucre de departamento, y un nombre con "De"
        cls.sucre = Departamento.objects.get(nombre="Sucre")
        cls.barranquilla = Municipio.objects.create(nombre="Barranquilla", departamento=cls.sucre)
        cls.betulia = Municipio.objects.get(nombre="San Juan de Betulia")
        cls.betulia.nombre = "San Juan De Betulia"
        cls.betulia.save()
        cls.guaranda = Municipio.objects.get(nombre="Guaranda")
        cls.corozal = Municipio.objects.get(nombre="Corozal")
        cls.proyecto = fabricas.proyecto("2021000100052", fabricas.MUNICIPIO)
        cls.proyecto.municipios.set([cls.guaranda, cls.corozal])

    def test_sin_aplicar_muestra_y_no_escribe(self):
        antes = (Municipio.objects.count(), Departamento.objects.count(), self.proyecto.municipios.count())
        informe = script.registrar()
        self.assertIn("Municipio nuevo: Cartagena de Indias (Bolívar)", informe)
        self.assertEqual((Municipio.objects.count(), Departamento.objects.count(), self.proyecto.municipios.count()),
                         antes)
        self.assertFalse(CambioProyectoRegalias.objects.exists())

    def test_crea_los_departamentos_y_los_municipios_del_listado(self):
        script.registrar(aplicar=True)
        self.assertEqual(Departamento.objects.count(), len(script.DEPARTAMENTOS))
        self.assertEqual(Municipio.objects.count(), TOTAL)
        for depto, lista in script.MUNICIPIOS.items():
            for _codigo, nombre in lista:
                self.assertEqual(Municipio.objects.get(nombre=nombre).departamento.nombre, depto, nombre)
        self.assertEqual(Departamento.objects.get(nombre="Huila").region, "Centro Sur")

    def test_corrige_el_departamento_y_el_nombre_de_los_que_estaban(self):
        script.registrar(aplicar=True)
        self.barranquilla.refresh_from_db()
        self.assertEqual(self.barranquilla.departamento.nombre, "Atlántico")
        self.betulia.refresh_from_db()
        self.assertEqual(self.betulia.nombre, "San Juan de Betulia")

    def test_reconoce_los_nombres_de_las_migraciones_sin_duplicarlos(self):
        palmito = Municipio.objects.get(nombre="San Antonio de Palmito")
        script.registrar(aplicar=True)
        palmito.refresh_from_db()
        self.assertEqual(palmito.nombre, "Palmito")
        for viejo, nuevo in (("Toluviejo", "San José de Toluviejo"), ("Todo el departamento",
                                                                     "Todo el departamento de Sucre")):
            self.assertFalse(Municipio.objects.filter(nombre=viejo).exists())
            self.assertEqual(Municipio.objects.filter(nombre=nuevo).count(), 1)

    def test_agrega_los_de_la_matriz_sin_quitar_los_que_tenia(self):
        script.registrar(aplicar=True)
        nombres = set(self.proyecto.municipios.values_list("nombre", flat=True))
        self.assertEqual(nombres, set(script.PROYECTOS["2021000100052"]) | {"Corozal"})
        cambio = CambioProyectoRegalias.objects.get(proyecto=self.proyecto)
        self.assertEqual((cambio.campo, cambio.origen), ("Municipios", CambioProyectoRegalias.Origen.EDICION))
        self.assertIn("Montería", cambio.valor_nuevo)
        self.assertNotIn("Montería", cambio.valor_anterior)

    def test_el_historial_queda_a_nombre_de_quien_lo_corre(self):
        persona = get_user_model().objects.create_user("quien", "quien@sucre.gov.co", "clave")
        script.registrar(aplicar=True, usuario=persona)
        self.assertEqual(CambioProyectoRegalias.objects.get(proyecto=self.proyecto).usuario, persona)

    def test_los_proyectos_que_no_estan_se_avisan(self):
        informe = script.registrar(aplicar=True)
        self.assertIn("Aviso: el proyecto 2019000100011 no esta; no se vincula", informe)

    def test_se_puede_repetir_sin_cambios(self):
        script.registrar(aplicar=True)
        self.assertEqual([linea for linea in script.registrar(aplicar=True) if not linea.startswith("Aviso")], [])
        self.assertEqual(CambioProyectoRegalias.objects.count(), 1)

    def test_un_municipio_fuera_del_listado_no_se_toca(self):
        otro = Municipio.objects.create(nombre="Ciénaga de Oro")
        informe = script.registrar(aplicar=True)
        self.assertIn("Aviso: Ciénaga de Oro esta en el catalogo y no en el listado; no se toca", informe)
        otro.refresh_from_db()
        self.assertIsNone(otro.departamento)

    def test_cada_municipio_de_los_proyectos_esta_en_el_listado(self):
        listado = {nombre for lista in script.MUNICIPIOS.values() for _codigo, nombre in lista}
        for bpin, nombres in script.PROYECTOS.items():
            self.assertLessEqual(set(nombres), listado, bpin)


class ElDepartamentoEsObligatorioEnElAdmin(TestCase):
    def test_no_se_guarda_un_municipio_sin_departamento(self):
        admin = get_user_model().objects.create_superuser("admin", "admin@sucre.gov.co", "clave")
        self.client.force_login(admin)
        respuesta = self.client.post(reverse("admin:siifweb_municipio_add"), {"nombre": "Ciénaga de Oro"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Municipio.objects.filter(nombre="Ciénaga de Oro").exists())
        departamento = Departamento.objects.get(nombre="Sucre")
        self.client.post(reverse("admin:siifweb_municipio_add"), {"nombre": "Ciénaga de Oro",
                                                                   "departamento": departamento.pk})
        self.assertEqual(Municipio.objects.get(nombre="Ciénaga de Oro").departamento, departamento)
