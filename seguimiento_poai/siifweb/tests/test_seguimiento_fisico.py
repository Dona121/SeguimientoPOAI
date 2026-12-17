"""El seguimiento fisico de los proyectos de SIIFWEB (17/12/2026, la misma pantalla de regalias): cada mes, el avance
acumulado de los indicadores programados, con sus evidencias. Los casos de borde de la logica los cubren las pruebas de
regalias (regalias/tests/test_seguimiento_fisico.py y test_revision_de_codigo.py); aqui, que funcione con los modelos,
permisos, plazo y direcciones de SIIFWEB."""
from datetime import timedelta
from decimal import Decimal
from importlib import import_module

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import RestrictedError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from regalias.models import PlazoModificacion
from siifweb.models import (AvanceIndicador, EvidenciaSeguimiento, IndicadorCatalogo, ProductoCatalogo,
                            ProgramacionIndicador, Proyecto, SeguimientoFisico)

from .fabricas import proyecto

MODELOS = ("seguimientofisico", "evidenciaseguimiento")


def indicador(codigo, nombre):
    producto = ProductoCatalogo.objects.get_or_create(codigo=codigo[:7], defaults={"nombre": "Producto"})[0]
    return IndicadorCatalogo.objects.create(codigo=codigo, producto=producto, nombre=nombre)


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.persona = get_user_model().objects.create_user("reporta", "r@example.com", "clave", is_staff=True)
        cls.persona.user_permissions.set(Permission.objects.filter(codename__in=[
            "view_proyecto", *(f"{a}_{m}" for a in ("add", "change", "delete", "view") for m in MODELOS)]))
        cls.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "clave")
        cls.proy = proyecto()
        cls.km = indicador("999010100", "Vía terciaria construida")
        cls.programado = ProgramacionIndicador.objects.create(proyecto=cls.proy, indicador=cls.km, acumula=True,
                                                              formulado=True, meta_total=Decimal(10))
        cls.programado.vigencias.create(vigencia=2026, valor=Decimal(10))

    def setUp(self):
        self.client.force_login(self.persona)
        self.url = reverse("admin:siifweb_proyecto_seguimiento_fisico", args=(self.proy.pk,))

    def agregar(self, avance="2.5", mes=3, archivos=()):
        datos = {"accion": "agregar", "nuevo-vigencia": 2026, "nuevo-mes": mes, "nuevo-vigencia_programada": 2026,
                 f"nuevo-avance_{self.km.pk}": avance, "nuevo-ev-TOTAL_FORMS": len(archivos) or 1,
                 "nuevo-ev-INITIAL_FORMS": 0}
        for i, nombre in enumerate(archivos):
            datos.update({f"nuevo-ev-{i}-descripcion": "Acta",
                          f"nuevo-ev-{i}-evidencia": SimpleUploadedFile(nombre, b"contenido")})
        return self.client.post(self.url, datos, follow=True)


class LaPantalla(Base):
    def test_agregar_con_evidencia(self):
        respuesta = self.agregar(archivos=["acta.pdf"])
        self.assertContains(respuesta, "Seguimiento de Marzo 2026 (programada 2026) agregado con 1 evidencia.")
        s = self.proy.seguimientos_fisicos.get()
        self.assertEqual((s.usuario, s.mes, s.avances.get().avance_fisico), (self.persona, 3, Decimal("2.5")))
        e = s.evidencias.get()
        self.assertTrue(e.evidencia.name.startswith(f"proyectos/{self.proy.bpin}/seguimiento/2026-03/"))
        self.assertTrue(e.evidencia.storage.exists(e.evidencia.name))
        self.assertContains(respuesta, "acta.pdf")

    def test_cambiar_borrar_la_evidencia_y_borrar_el_seguimiento(self):
        self.agregar(archivos=["acta.pdf"])
        s = self.proy.seguimientos_fisicos.get()
        self.client.post(self.url, {"accion": "cambiar", "id": s.pk, f"s{s.pk}-vigencia": 2026, f"s{s.pk}-mes": 4,
                                    f"s{s.pk}-vigencia_programada": 2026, f"s{s.pk}-avance_{self.km.pk}": "3"})
        s.refresh_from_db()
        self.assertEqual((s.mes, s.avances.get().avance_fisico), (4, Decimal(3)))
        self.client.post(self.url, {"accion": "borrar", "id": s.pk})
        self.assertTrue(SeguimientoFisico.objects.exists())              # con evidencias no se borra
        e = s.evidencias.get()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.url, {"accion": "borrar_evidencia", "id": e.pk})
        self.assertFalse(e.evidencia.storage.exists(e.evidencia.name))
        self.client.post(self.url, {"accion": "borrar", "id": s.pk})
        self.assertFalse(SeguimientoFisico.objects.exists())
        self.assertEqual(self.client.post(self.url, {"accion": "borrar", "id": s.pk}).status_code, 404)

    def test_un_solo_avance_por_indicador_en_el_mes(self):
        self.agregar()
        self.agregar("3")
        self.assertEqual(AvanceIndicador.objects.count(), 1)

    def test_sin_programacion_fisica_no_se_agrega(self):
        self.programado.delete()
        self.agregar()
        self.assertFalse(SeguimientoFisico.objects.exists())

    def test_un_proyecto_sin_bpin(self):
        p = Proyecto.objects.create(nombre="Sin código")
        respuesta = self.client.get(reverse("admin:siifweb_proyecto_seguimiento_fisico", args=(p.pk,)))
        self.assertContains(respuesta, "Sin BPIN - Sin código")
        self.assertNotContains(respuesta, "None")

    def test_un_indicador_con_avances_no_se_quita_de_la_programacion(self):
        self.agregar()
        with self.assertRaises(RestrictedError):
            self.programado.delete()
        self.client.force_login(self.admin)
        respuesta = self.client.post(reverse("admin:siifweb_proyecto_pf_guardar", args=(self.proy.pk,)),
                                     {"panel": "fisica", "vigencias": [2026]})
        self.assertContains(respuesta, "tiene avances en el seguimiento físico y no se puede quitar.")
        self.assertTrue(self.proy.indicadores_programados.exists())
        self.proy.delete()                                                # pero con el proyecto se va todo
        self.assertFalse(AvanceIndicador.objects.exists())


class PermisosYPlazo(Base):
    def test_el_boton_y_la_pantalla_piden_el_permiso(self):
        detalle = reverse("admin:siifweb_proyecto_change", args=(self.proy.pk,))
        self.assertContains(self.client.get(detalle), self.url)
        self.persona.user_permissions.remove(Permission.objects.get(codename="view_seguimientofisico"))
        self.client.force_login(self.persona)
        self.assertNotContains(self.client.get(detalle), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_los_permisos_de_regalias_no_sirven_aqui(self):
        u = get_user_model().objects.create_user("regalias", password="clave", is_staff=True)
        u.groups.add(Group.objects.get(name="Regalías"))
        u.user_permissions.add(Permission.objects.get(codename="view_proyecto"))
        self.client.force_login(u)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_quien_solo_ve_no_agrega(self):
        self.persona.user_permissions.remove(Permission.objects.get(codename="add_seguimientofisico"))
        self.client.force_login(self.persona)
        self.assertEqual(self.agregar().status_code, 403)

    def test_tiene_su_propio_plazo(self):
        """Cinco dias, aparte del de regalias: cambiar uno no cambia el otro."""
        plazo = PlazoModificacion.objects.get(reporte="seguimiento_fisico_siifweb")
        self.assertEqual(plazo.dias, 5)
        self.agregar()
        s = self.proy.seguimientos_fisicos.get()
        SeguimientoFisico.objects.filter(pk=s.pk).update(fecha_creacion=timezone.now() - timedelta(days=7))
        PlazoModificacion.objects.filter(reporte="seguimiento_fisico").update(dias=30)
        self.client.post(self.url, {"accion": "borrar", "id": s.pk})
        self.assertTrue(SeguimientoFisico.objects.exists())
        PlazoModificacion.objects.filter(pk=plazo.pk).update(dias=10)
        self.client.post(self.url, {"accion": "borrar", "id": s.pk})
        self.assertFalse(SeguimientoFisico.objects.exists())


class LaMigracion(TestCase):
    def test_quien_programaba_la_fisica_recibe_los_permisos_del_indicador(self):
        migracion = import_module("siifweb.migrations.0043_datos_indicador_programado")
        grupo = Group.objects.create(name="Programadores de prueba")
        grupo.permissions.set(Permission.objects.filter(codename__in=["view_programacionfisica", "change_programacionfisica"]))

        class Editor:
            class connection:
                alias = "default"
        migracion.dar_permisos(apps, Editor)
        self.assertEqual(set(grupo.permissions.filter(codename__contains="programacionindicador")
                             .values_list("codename", flat=True)),
                         {"view_programacionindicador", "change_programacionindicador"})
        self.assertFalse(EvidenciaSeguimiento.objects.exists())
