"""Los hallazgos de la revision de codigo de la programacion y del seguimiento fisico (17/12/2026), cada uno con el
caso que lo reprodujo. La logica es la misma en SIIFWEB (siifweb/tests/test_seguimiento_fisico.py)."""
import re
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse

from regalias import programacion
from regalias.models import (EvidenciaSeguimientoRegalias, ProgramacionFisicaRegalias, ProgramacionIndicadorRegalias,
                             ProyectoRegalias, SeguimientoFisicoRegalias)
from siifweb import seguimiento_fisico

from . import test_programacion as prog
from . import test_seguimiento_fisico as seg
from .fabricas import MUNICIPIO, proyecto


def huella_de(respuesta):
    return re.search(r'name="huella" value="([^"]+)"', respuesta.content.decode())[1]


class LaProgramacion(prog.Base):
    def enviar(self, valores, huella="", vigencia=2026):
        """La pestana Fisica como la envia el navegador, con su huella."""
        datos = {"panel": "fisica", "huella": huella, "vigencias": [vigencia], "indicadores": [i.pk for i in valores]}
        for i, texto in valores.items():
            datos.update({f"v-{vigencia}-{i.pk}": texto, f"acumula-{i.pk}": "1", f"formulado-{i.pk}": "1",
                          f"meta-{i.pk}": "5"})
        return self.client.post(self.url("pf_guardar"), datos)

    def test_guardar_desde_una_pagina_vieja_no_borra_lo_de_otra_persona(self):
        self.guardar_fisica({self.km: "5"})
        huella = huella_de(self.client.get(self.url("programacion"), {"panel": "fisica"}))
        self.guardar_fisica({self.km: "5", self.puentes: "3"})
        respuesta = self.enviar({self.km: "6"}, huella)
        self.assertContains(respuesta, "No se guardó nada: otra persona cambió esta programación")
        self.assertEqual(self.proy.indicadores_programados.count(), 2)
        self.assertEqual(huella_de(respuesta), huella)          # sigue siendo la pagina vieja

    def test_la_huella_cambia_con_cada_dato_de_la_fisica(self):
        self.guardar_fisica({self.km: "5"})
        programado = self.proy.indicadores_programados.get()
        huellas = {programacion.huella(self.proy, True)}
        for campo, valor in (("acumula", False), ("formulado", False), ("meta_total", 9)):
            setattr(programado, campo, valor)
            programado.save()
            huellas.add(programacion.huella(ProyectoRegalias.objects.get(pk=self.proy.pk), True))
        programado.vigencias.update(valor=1)
        huellas.add(programacion.huella(ProyectoRegalias.objects.get(pk=self.proy.pk), True))
        self.assertEqual(len(huellas), 5)

    def test_tras_un_error_al_guardar_la_pagina_sabe_que_hay_cambios(self):
        """Sin la marca se salia de la pagina sin la confirmacion del navegador y se perdia lo digitado."""
        respuesta = self.enviar({self.km: "5x"})
        self.assertContains(respuesta, "casilla con error")
        self.assertRegex(respuesta.content.decode(), r'id="pf-pendiente"[^>]*data-pendiente')
        self.assertNotContains(self.enviar({self.km: "5"}), "data-pendiente")

    def test_guardar_no_devuelve_el_proyecto_a_sus_datos_de_antes(self):
        """Otro proceso (la carga de regalias) cambia el proyecto mientras el guardado espera su turno."""
        ProyectoRegalias.objects.filter(pk=self.proy.pk).update(avance_fisico=60)

        def mientras_espera(_proyecto):
            ProyectoRegalias.objects.filter(pk=self.proy.pk).update(avance_fisico=80)
        with mock.patch("siifweb.programacion_admin.bloquear", side_effect=mientras_espera):
            self.assertContains(self.guardar_fisica({self.km: "5"}), "Guardado: 1 nuevos.")
        self.proy.refresh_from_db()
        self.assertEqual(self.proy.avance_fisico, 80)
        self.assertFalse(self.proy.cambios.filter(campo="avance_fisico").exists())

    def test_verificar_no_cuadra_con_una_casilla_que_no_se_puede_leer(self):
        datos = {"panel": "fisica", "verificar": "1", "vigencias": [2025, 2026], "indicadores": [self.km.pk],
                 f"v-2025-{self.km.pk}": "5", f"v-2026-{self.km.pk}": "3..5x", f"acumula-{self.km.pk}": "1",
                 f"formulado-{self.km.pk}": "1", f"meta-{self.km.pk}": "5"}
        respuesta = self.client.post(self.url("pf_matriz"), datos)
        self.assertNotContains(respuesta, "Las vigencias cuadran")
        self.assertContains(respuesta, "1 casilla con error (en rojo). Corríjala para verificar.")
        self.assertContains(respuesta, 'value="3..5x"')

    def test_la_lista_muestra_los_indicadores_sin_vigencias(self):
        programado = ProgramacionIndicadorRegalias.objects.create(proyecto=self.proy, indicador=self.km, acumula=True,
                                                                  formulado=True, meta_total=10)
        lista = reverse("admin:regalias_proyectodepartamento_changelist")
        self.assertContains(self.client.get(lista), "<div>Sin vigencias programadas</div>", count=1)
        ProgramacionFisicaRegalias.objects.create(indicador_programado=programado, vigencia=2026, valor=10)
        self.assertNotContains(self.client.get(lista), "<div>Sin vigencias programadas</div>")

    def test_los_botones_envian_por_post(self):
        """Con muchas casillas, por GET la direccion pasaba los 4.094 bytes que acepta gunicorn."""
        self.guardar_fisica({self.km: "5"})
        self.guardar_financiera({self.regional: "100"})
        for panel in ("fisica", "financiera"):
            respuesta = self.client.get(self.url("programacion"), {"panel": panel})
            html = respuesta.content.decode()
            self.assertNotIn("hx-get", html[html.index('id="pf-matriz"'):html.index("</form>", html.index('id="pf-matriz"'))])
            self.assertContains(respuesta, "X-CSRFToken")
        vigencias = range(2000, 2060)
        datos = {"panel": "fisica", "indicadores": [self.km.pk], "vigencias": list(vigencias), "verificar": "1",
                 **{f"v-{v}-{self.km.pk}": "1" * 12 for v in vigencias}}
        self.assertEqual(self.client.post(self.url("pf_matriz"), datos).status_code, 200)

    def test_las_listas_generales_solo_muestran_las_hojas_del_usuario(self):
        otro = proyecto("2025000099999", MUNICIPIO)
        for p in (self.proy, otro):
            programado = ProgramacionIndicadorRegalias.objects.create(proyecto=p, indicador=self.km, acumula=True,
                                                                      formulado=True, meta_total=10)
            ProgramacionFisicaRegalias.objects.create(indicador_programado=programado, vigencia=2026, valor=10)
            p.programacion_financiera.create(vigencia=2026, entidad_aportante=self.entidad, fuente=self.regional, valor=1)
        modelos = ("programacionindicadorregalias", "programacionfisicaregalias", "programacionfinancieraregalias")
        u = get_user_model().objects.create_user("solo_mun", password="clave", is_staff=True)
        u.user_permissions.set(Permission.objects.filter(
            codename__in=["view_proyectomunicipio", *(f"view_{m}" for m in modelos)]))
        self.client.force_login(u)
        for modelo in modelos:
            with self.subTest(modelo=modelo):
                respuesta = self.client.get(reverse(f"admin:regalias_{modelo}_changelist"))
                self.assertContains(respuesta, otro.bpin)
                self.assertNotContains(respuesta, self.proy.bpin)


class ElSeguimientoBorradoMientrasTanto(seg.ConElRol):
    """Lo que se borra mientras otra pestana guarda no vuelve a aparecer."""

    def enviar_mientras_se_borra(self, s, datos):
        def borrar(_proyecto):
            SeguimientoFisicoRegalias.objects.filter(pk=s.pk).delete()
        with mock.patch.object(seguimiento_fisico, "bloquear", side_effect=borrar):
            return self.post(datos)

    def test_ni_al_cambiarlo_ni_al_cargarle_evidencias(self):
        for accion in ("cambiar", "evidencias", "borrar"):
            with self.subTest(accion=accion):
                s = seg.seguimiento(self.proyecto, avances={self.via: "5"}, usuario=self.usuario)
                datos = {
                    "cambiar": {"accion": "cambiar", "id": s.pk, f"s{s.pk}-vigencia": 2026, f"s{s.pk}-mes": 9,
                                f"s{s.pk}-vigencia_programada": 2026, f"s{s.pk}-avance_{self.via.pk}": "6"},
                    "evidencias": seg.cargar(s, ("Acta", seg.archivo())),
                    "borrar": {"accion": "borrar", "id": s.pk}}[accion]
                self.assertEqual(self.enviar_mientras_se_borra(s, datos).status_code, 404)
                # El borrado del ejemplo va en la misma transaccion y se deshace con ella; nada nuevo queda guardado
                self.assertFalse(EvidenciaSeguimientoRegalias.objects.exists())
                self.assertFalse(s.avances.filter(avance_fisico=6).exists())


class SiFallaLaSubida(seg.ConElRol):
    """El almacenamiento falla en el segundo de tres archivos: no queda ninguno, ni el que alcanzo a subir."""

    def setUp(self):
        super().setUp()
        self.almacenamiento = EvidenciaSeguimientoRegalias._meta.get_field("evidencia").storage
        self.archivos = [("uno", seg.archivo("a.pdf")), ("dos", seg.archivo("b.pdf")), ("tres", seg.archivo("c.pdf"))]

    def enviar(self, datos):
        real, subidos = self.almacenamiento.save, []

        def guardar(nombre, contenido, max_length=None):
            if len(subidos) == 1:
                raise OSError("almacenamiento sin respuesta")
            subidos.append(real(nombre, contenido, max_length=max_length))
            return subidos[-1]
        with mock.patch.object(self.almacenamiento, "save", guardar), self.assertLogs(
                "siifweb.seguimiento_fisico", "ERROR"):
            respuesta = self.client.post(seg.url(self.proyecto), datos)
        self.assertEqual(len(subidos), 1)
        self.assertFalse(self.almacenamiento.exists(subidos[0]))
        self.assertFalse(EvidenciaSeguimientoRegalias.objects.exists())
        self.assertContains(respuesta, "No se pudieron cargar los archivos y no se guardó nada.")
        return respuesta

    def test_al_cargar_evidencias(self):
        s = seg.seguimiento(self.proyecto, avances={self.via: "5"}, usuario=self.usuario)
        respuesta = self.enviar(seg.cargar(s, *self.archivos))
        self.assertEqual(respuesta.context["abierto"], s.pk)            # vuelve con la ventana abierta

    def test_al_agregar_el_seguimiento(self):
        self.enviar(seg.agregar(mes=3, avances={self.via: "5"}, evidencias=self.archivos))
        self.assertFalse(SeguimientoFisicoRegalias.objects.exists())
