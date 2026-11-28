"""La pantalla Contratos de cada proyecto (ProyectoRegaliasAdmin.contratos).

Se abre con la carpeta de la lista o con el boton del formulario; muestra los contratos del
proyecto, el principal primero, y deja agregar uno. Un contrato nuevo pone al dia los datos de
contrato del proyecto, igual que el admin de contratos.
"""
from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from regalias.models import CambioProyectoRegalias, ContratoRegalias

from .fabricas import DEPARTAMENTO, MUNICIPIO, proyecto, usuario_de

ROL = "Regalías"


def url(p, hoja="proyectodepartamento"):
    return reverse(f"admin:regalias_{hoja}_contratos", args=[p.pk])


def contrato(p, numero, **campos):
    return ContratoRegalias.objects.create(proyecto=p, numero=numero, **campos)


class VerContratos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de(ROL, "regalias")
        cls.proyecto = proyecto("2025000040001", DEPARTAMENTO)
        cls.otro = proyecto("2025000040002", DEPARTAMENTO)
        contrato(cls.proyecto, "CPS-001-2025", tipo="Prestación de servicios", valor_fuentes_sgr=Decimal("9000000"),
                 fecha_suscripcion=date(2025, 1, 10))
        contrato(cls.proyecto, "LP-002-2025", tipo="Obra pública", valor_fuentes_sgr=Decimal("19692001937"),
                 fecha_suscripcion=date(2025, 3, 5), plazo=Decimal("8.27"), unidad_plazo="Meses",
                 objeto="Construcción de la vía")
        contrato(cls.otro, "CPS-999-2025")
        ContratoRegalias.objects.filter(numero="LP-002-2025").update(es_principal=True)

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_muestra_los_contratos_del_proyecto_con_el_principal_primero(self):
        respuesta = self.client.get(url(self.proyecto))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual([c.numero for c in respuesta.context["contratos"]], ["LP-002-2025", "CPS-001-2025"])
        self.assertContains(respuesta, "Principal")
        self.assertContains(respuesta, "Construcción de la vía")
        self.assertContains(respuesta, "8.27")
        self.assertContains(respuesta, "$ 19.692.001.937")
        self.assertContains(respuesta, "8.27 Meses")
        self.assertNotContains(respuesta, "CPS-999-2025")

    def test_cada_contrato_abre_su_ventana_sin_los_campos_vacios(self):
        respuesta = self.client.get(url(self.proyecto))
        principal = ContratoRegalias.objects.get(numero="LP-002-2025")
        self.assertContains(respuesta, f'<dialog class="ct-modal" id="ct-{principal.pk}"')
        self.assertContains(respuesta, f"document.getElementById('ct-{principal.pk}').showModal()")
        self.assertContains(respuesta, "Contrato principal")
        secciones = {c.numero: [t for t, _, _ in c.secciones] for c in respuesta.context["contratos"]}
        self.assertEqual(secciones["LP-002-2025"], ["Valores", "Fechas y plazo"])
        self.assertNotContains(respuesta, "Modalidad de contratación</div>")

    def test_la_lista_tiene_la_carpeta_de_contratos(self):
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_changelist"))
        self.assertContains(respuesta, f'href="{url(self.proyecto)}"')
        self.assertContains(respuesta, "folder_open")

    def test_el_formulario_del_proyecto_tiene_el_boton_contratos(self):
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_change", args=[self.proyecto.pk]))
        self.assertContains(respuesta, url(self.proyecto))

    def test_un_proyecto_de_otra_hoja_no_se_abre_desde_esta(self):
        municipio = proyecto("2025000040003", MUNICIPIO)
        self.assertEqual(self.client.get(url(municipio)).status_code, 404)
        self.assertEqual(self.client.get(url(municipio, "proyectomunicipio")).status_code, 200)


class AgregarContrato(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = usuario_de(ROL, "regalias")
        cls.proyecto = proyecto("2025000040011", DEPARTAMENTO)

    def setUp(self):
        self.client.force_login(self.usuario)

    def datos(self, **campos):
        return {"numero": "LP-010-2025", "tipo": "Obra pública", "estado": "En ejecución",
                "valor_fuentes_sgr": "1500000.50", "fecha_suscripcion": "2025-04-02", "fecha_inicial": "2025-04-20",
                "fecha_acto_apertura": "2025-02-01", "plazo": "6.5", **campos}

    def test_agrega_el_contrato_y_actualiza_el_proyecto(self):
        respuesta = self.client.post(url(self.proyecto), self.datos())
        self.assertRedirects(respuesta, url(self.proyecto), fetch_redirect_response=False)
        nuevo = ContratoRegalias.objects.get(proyecto=self.proyecto)
        self.assertEqual(nuevo.valor_fuentes_sgr, Decimal("1500000.50"))
        self.assertEqual(nuevo.plazo, Decimal("6.5"))
        self.assertTrue(nuevo.es_principal)
        self.proyecto.refresh_from_db()
        self.assertEqual(self.proyecto.estado_contrato, "En ejecución")
        self.assertEqual(self.proyecto.fecha_acta_inicio, date(2025, 4, 20))
        self.assertEqual(self.proyecto.fecha_suscripcion_primer_contrato, date(2025, 4, 2))
        cambio = CambioProyectoRegalias.objects.filter(proyecto=self.proyecto, campo="Estado del contrato").get()
        self.assertEqual((cambio.usuario, cambio.origen), (self.usuario, CambioProyectoRegalias.Origen.EDICION))
        mensajes = [str(m) for m in self.client.get(url(self.proyecto)).context["messages"]]
        self.assertIn("Contrato LP-010-2025 agregado.", mensajes)

    def test_sin_numero_no_se_agrega(self):
        respuesta = self.client.post(url(self.proyecto), self.datos(numero=""))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors["numero"])
        self.assertFalse(ContratoRegalias.objects.exists())

    def test_los_decimales_van_con_punto(self):
        respuesta = self.client.post(url(self.proyecto), self.datos(valor_fuentes_sgr="1.500.000,50"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("valor_fuentes_sgr", respuesta.context["form"].errors)
        self.assertFalse(ContratoRegalias.objects.exists())

    def test_en_el_departamento_avisa_que_la_carga_reemplaza_los_contratos(self):
        self.assertContains(self.client.get(url(self.proyecto)), "se reemplazan por los del reporte")
        municipio = proyecto("2025000040012", MUNICIPIO)
        self.assertNotContains(self.client.get(url(municipio, "proyectomunicipio")), "se reemplazan")


class SinPermisos(TestCase):
    """Solo ver los contratos: la pantalla abre sin formulario y no deja agregar. Sin ver los
    contratos, ni la pantalla ni la carpeta."""

    @classmethod
    def setUpTestData(cls):
        cls.proyecto = proyecto("2025000040021", DEPARTAMENTO)
        persona = get_user_model().objects
        cls.consulta = persona.create_user("consulta", "consulta@sucre.gov.co", "clave", is_staff=True)
        cls.sin_contratos = persona.create_user("sin_contratos", "sin@sucre.gov.co", "clave", is_staff=True)
        ver_proyectos = Permission.objects.get(content_type__app_label="regalias", codename="view_proyectodepartamento")
        ver_contratos = Permission.objects.get(content_type__app_label="regalias", codename="view_contratoregalias")
        cls.consulta.user_permissions.add(ver_proyectos, ver_contratos)
        cls.sin_contratos.user_permissions.add(ver_proyectos)

    def test_quien_solo_ve_no_tiene_formulario_ni_puede_agregar(self):
        self.client.force_login(self.consulta)
        respuesta = self.client.get(url(self.proyecto))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIsNone(respuesta.context["form"])
        self.assertNotContains(respuesta, "Agregar contrato")
        self.assertEqual(self.client.post(url(self.proyecto), {"numero": "X-1"}).status_code, 403)
        self.assertFalse(ContratoRegalias.objects.exists())

    def test_sin_ver_contratos_no_hay_pantalla_ni_carpeta(self):
        self.client.force_login(self.sin_contratos)
        self.assertEqual(self.client.get(url(self.proyecto)).status_code, 403)
        respuesta = self.client.get(reverse("admin:regalias_proyectodepartamento_changelist"))
        self.assertNotContains(respuesta, url(self.proyecto))
