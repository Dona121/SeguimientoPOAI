"""El modulo de convocatorias (30/11/2026): convocatorias y proyectos que el departamento presenta.

Los modelos vienen de la app de convocatorias del equipo, con la dependencia, los sectores, los
municipios, las metas del plan y las fuentes de siifweb, y paises, participantes y publicos como
catalogos. Aqui: las reglas de los modelos, las listas propias, el formulario del proyecto con sus
pestanas y el rol Convocatorias.
"""
import importlib
from datetime import timedelta
from decimal import Decimal

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from convocatorias.models import (Aliado, BeneficiarioProyecto, ComentarioConvocatoria, ComentarioProyectoConvocatoria,
                                  Convocatoria,
                                  FuenteProyectoConvocatoria, MetaProyectoConvocatoria, Pais, Participante,
                                  ProyectoConvocatoria, Publico, Responsable, Segmento, TipoBeneficiario)
from siifweb.models import DependenciaResponsable, Fuente, MetaIndicador, Municipio, SectorMGA

ROL = "Convocatorias"
migracion_del_rol = importlib.import_module("convocatorias.migrations.0002_rol_convocatorias")
migracion_comentarios = importlib.import_module("convocatorias.migrations.0004_comentarios_de_la_convocatoria")
LISTA = reverse("admin:convocatorias_convocatoria_changelist")
PROYECTOS = reverse("admin:convocatorias_proyectoconvocatoria_changelist")


class Datos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ahora = timezone.now()
        cls.dependencia = DependenciaResponsable.objects.get_or_create(nombre="Secretaría de Planeación")[0]
        cls.sector = SectorMGA.objects.create(codigo="99", descripcion="Sector de prueba")
        cls.pais = Pais.objects.create(nombre="Colombia")
        cls.responsable = Responsable.objects.create(nombre="Ana Pérez")
        cls.abierta = Convocatoria.objects.create(
            nombre="Convocatoria de agua potable", fecha_apertura=cls.ahora - timedelta(days=5),
            fecha_cierre=cls.ahora + timedelta(days=10), estado_monto=Convocatoria.EstadoMonto.ESPECIFICA,
            monto=Decimal("1500000"), moneda="USD", enlace_convocatoria="https://ejemplo.org/agua")
        cls.abierta.dependencias.add(cls.dependencia)
        cls.abierta.sectores.add(cls.sector)
        cls.abierta.paises.add(cls.pais)
        cls.cerrada = Convocatoria.objects.create(nombre="Convocatoria de vías", fecha_apertura=cls.ahora - timedelta(days=60),
                                                  fecha_cierre=cls.ahora - timedelta(days=1))
        cls.proyecto = ProyectoConvocatoria.objects.create(
            convocatoria=cls.abierta, nombre="Acueducto veredal", bpin="2026000020001", dependencia=cls.dependencia,
            responsable=cls.responsable, fecha_postulacion=cls.ahora - timedelta(days=2))
        cls.meta = MetaIndicador.objects.filter(codigo__isnull=False).select_related("indicador_mga").first()
        cls.fuente = Fuente.objects.create(codigo="17", nombre="Ingresos corrientes de libre destinación")
        cls.admin = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")


class ReglasDelModelo(Datos):
    def test_el_monto_se_escribe_si_la_convocatoria_lo_especifica(self):
        sin_valor = Convocatoria(nombre="X", estado_monto=Convocatoria.EstadoMonto.ESPECIFICA)
        with self.assertRaises(ValidationError) as error:
            sin_valor.clean()
        self.assertIn("monto", error.exception.message_dict)
        no_especifica = Convocatoria(nombre="X", estado_monto=Convocatoria.EstadoMonto.NO_ESPECIFICA, monto=Decimal(5))
        no_especifica.clean()
        self.assertIsNone(no_especifica.monto)

    def test_las_monedas_de_la_matriz(self):
        """La Matriz de Convocatorias SDP trae montos en libras, dolares australianos, yenes y coronas noruegas."""
        for moneda in ("GBP", "AUD", "JPY", "NOK"):
            convocatoria = Convocatoria(nombre="X", estado_monto=Convocatoria.EstadoMonto.ESPECIFICA,
                                        monto=Decimal("150000"), moneda=moneda)
            convocatoria.full_clean()
            fuente = FuenteProyectoConvocatoria(proyecto=self.proyecto, vigencia=2026, fuente=self.fuente,
                                                valor_comprometido=Decimal(1), moneda=moneda)
            fuente.full_clean()

    def test_el_cierre_no_va_antes_de_la_apertura(self):
        mal = Convocatoria(nombre="X", fecha_apertura=self.ahora, fecha_cierre=self.ahora - timedelta(days=1))
        with self.assertRaises(ValidationError) as error:
            mal.clean()
        self.assertIn("fecha_cierre", error.exception.message_dict)

    def test_el_estado_sale_de_las_fechas(self):
        proxima = Convocatoria(nombre="X", fecha_apertura=self.ahora + timedelta(days=3),
                               fecha_cierre=self.ahora + timedelta(days=30))
        self.assertEqual([c.estado() for c in (self.abierta, self.cerrada, proxima, Convocatoria(nombre="X"))],
                         ["Abierta", "Cerrada", "Próxima", "Fechas incompletas"])
        self.assertEqual(self.abierta.dias_para_el_cierre(), 10)
        self.assertIsNone(self.cerrada.dias_para_el_cierre())

    def test_la_etapa_es_el_ultimo_paso_con_fecha(self):
        p = ProyectoConvocatoria(nombre="X")
        self.assertEqual(p.etapa, "Sin postular")
        p.fecha_postulacion = self.ahora
        self.assertEqual(p.etapa, "Postulado")
        p.fecha_solicitud_subsanacion = self.ahora
        self.assertEqual(p.etapa, "Subsanación solicitada")
        p.fecha_publicacion_resultados = self.ahora
        self.assertEqual(p.etapa, "Resultados publicados")

    def test_beneficiarios_metas_y_fuentes_no_se_repiten(self):
        tipo = TipoBeneficiario.objects.create(nombre="Familias")
        casos = (
            lambda: BeneficiarioProyecto.objects.create(proyecto=self.proyecto, tipo=tipo, numero=10),
            lambda: MetaProyectoConvocatoria.objects.create(proyecto=self.proyecto, vigencia=2026, meta=self.meta,
                                                            valor=Decimal(1)),
            lambda: FuenteProyectoConvocatoria.objects.create(proyecto=self.proyecto, vigencia=2026, fuente=self.fuente,
                                                              valor_comprometido=Decimal(5)),
        )
        for crear in casos:
            crear()
            with self.assertRaises(IntegrityError), transaction.atomic():
                crear()

    def test_una_convocatoria_con_proyectos_no_se_borra(self):
        from django.db.models import ProtectedError
        with self.assertRaises(ProtectedError):
            self.abierta.delete()


class LasListas(Datos):
    def setUp(self):
        self.client.force_login(self.admin)

    def fila(self, respuesta, objeto):
        return next(p for p in respuesta.context["proyectos"] if p.pk == objeto.pk)

    def test_la_lista_de_convocatorias(self):
        respuesta = self.client.get(LISTA)
        self.assertContains(respuesta, '<table class="lp result-list">')
        for texto in ("Convocatoria de agua potable", "Secretaría de Planeación", "Enlace de la convocatoria",
                      "USD 1.500.000", "10 días para el cierre", "1 proyecto - 1 postulado", "Acueducto veredal",
                      "No especifica", "Sin proyectos"):
            self.assertContains(respuesta, texto)
        abierta = self.fila(respuesta, self.abierta)
        self.assertEqual(abierta.clasificacion, [("Sectores", "Sector de prueba"), ("Países", "Colombia")])
        self.assertEqual(respuesta.context["conteos"], [("Abierta", 1), ("Cerrada", 1)])

    def test_el_filtro_de_estado(self):
        respuesta = self.client.get(LISTA, {"estado": "Cerrada"})
        self.assertEqual([c.pk for c in respuesta.context["proyectos"]], [self.cerrada.pk])

    def test_la_lista_de_proyectos(self):
        tipo = TipoBeneficiario.objects.create(nombre="Familias")
        BeneficiarioProyecto.objects.create(proyecto=self.proyecto, tipo=tipo, numero=1250)
        MetaProyectoConvocatoria.objects.create(proyecto=self.proyecto, vigencia=2026, meta=self.meta,
                                                valor=Decimal("3.5"))
        FuenteProyectoConvocatoria.objects.create(proyecto=self.proyecto, vigencia=2026, fuente=self.fuente,
                                                  valor_comprometido=Decimal("200000"), valor_pagado=Decimal("50000"))
        respuesta = self.client.get(PROYECTOS)
        for texto in ("2026000020001", "Acueducto veredal", "Convocatoria de agua potable", "Secretaría de Planeación",
                      "Ana Pérez", "Postulado", "Familias", "1.250", f"{self.meta.codigo} - ",
                      "2026 - comprometido COP 200.000 - pagado COP 50.000"):
            self.assertContains(respuesta, texto)
        self.assertEqual(respuesta.context["conteos"], [("Postulado", 1)])
        self.assertEqual([p.pk for p in self.client.get(PROYECTOS, {"etapa": "Sin postular"}).context["proyectos"]], [])

    def test_agregar_una_convocatoria(self):
        respuesta = self.client.post(reverse("admin:convocatorias_convocatoria_add"), {
            "nombre": "Convocatoria nueva", "estado_monto": "ES", "monto": "250000.50", "moneda": "COP",
            "dependencias": [self.dependencia.pk], "sectores": [self.sector.pk], "paises": [self.pais.pk],
            "fecha_apertura_0": "2026-12-01", "fecha_apertura_1": "08:00:00",
            "fecha_cierre_0": "2026-12-20", "fecha_cierre_1": "17:00:00"})
        self.assertEqual(respuesta.status_code, 302, respuesta.content.decode()[:3000])
        nueva = Convocatoria.objects.get(nombre="Convocatoria nueva")
        self.assertEqual((nueva.monto, list(nueva.paises.all())), (Decimal("250000.50"), [self.pais]))

    def test_los_comentarios_van_en_su_pantalla(self):
        """Como en regalias: agregar arriba, y solo su autor modifica o borra, durante 5 dias."""
        formulario = self.client.get(reverse("admin:convocatorias_proyectoconvocatoria_change", args=(self.proyecto.pk,)))
        url = reverse("admin:convocatorias_proyectoconvocatoria_comentarios", args=(self.proyecto.pk,))
        self.assertContains(formulario, url)
        self.assertNotContains(formulario, "comentarios-TOTAL_FORMS")               # ya no van en linea
        self.assertEqual(self.client.post(url, {"accion": "agregar", "texto": "Falta la carta de aval"}).status_code, 302)
        comentario = ComentarioProyectoConvocatoria.objects.get()
        self.assertEqual((comentario.texto, comentario.usuario), ("Falta la carta de aval", self.admin))
        pagina = self.client.get(url)
        self.assertContains(pagina, "Falta la carta de aval")
        self.assertContains(pagina, "Volver al proyecto")
        self.assertContains(pagina, "se puede modificar hasta el")
        self.client.post(url, {"accion": "editar", "id": comentario.pk, "texto": "Ya llegó la carta"})
        comentario.refresh_from_db()
        self.assertEqual(comentario.texto, "Ya llegó la carta")

    def test_los_comentarios_de_la_convocatoria(self):
        """La misma pantalla que los del proyecto; los importados de la matriz no tienen autor y nadie los cambia."""
        formulario = self.client.get(reverse("admin:convocatorias_convocatoria_change", args=(self.abierta.pk,)))
        url = reverse("admin:convocatorias_convocatoria_comentarios", args=(self.abierta.pk,))
        self.assertContains(formulario, url)
        self.assertEqual(self.client.post(url, {"accion": "agregar", "texto": "Revisar los términos"}).status_code, 302)
        comentario = ComentarioConvocatoria.objects.get()
        self.assertEqual((comentario.convocatoria, comentario.usuario), (self.abierta, self.admin))
        importado = ComentarioConvocatoria.objects.create(convocatoria=self.abierta, texto="Inscripción permanente")
        pagina = self.client.get(url)
        self.assertContains(pagina, "Volver a la convocatoria")
        self.assertContains(pagina, "Importado de la matriz")
        self.assertContains(pagina, "Revisar los términos")
        self.client.post(url, {"accion": "editar", "id": importado.pk, "texto": "Cambiado"})
        importado.refresh_from_db()
        self.assertEqual(importado.texto, "Inscripción permanente")

    def test_un_comentario_ajeno_o_viejo_no_se_cambia(self):
        url = reverse("admin:convocatorias_proyectoconvocatoria_comentarios", args=(self.proyecto.pk,))
        otra = get_user_model().objects.create_superuser("otra", "o@b.co", "clave")
        ajeno = ComentarioProyectoConvocatoria.objects.create(proyecto=self.proyecto, texto="De la otra", usuario=otra)
        self.client.post(url, {"accion": "borrar", "id": ajeno.pk})
        self.assertTrue(ComentarioProyectoConvocatoria.objects.filter(pk=ajeno.pk).exists())
        viejo = ComentarioProyectoConvocatoria.objects.create(proyecto=self.proyecto, texto="Viejo", usuario=self.admin)
        ComentarioProyectoConvocatoria.objects.filter(pk=viejo.pk).update(fecha_creacion=timezone.now() - timedelta(days=6))
        self.client.post(url, {"accion": "editar", "id": viejo.pk, "texto": "Cambiado"})
        viejo.refresh_from_db()
        self.assertEqual(viejo.texto, "Viejo")


class PantallaDelProyecto(Datos):
    """Beneficiarios, indicadores MGA y fuentes: una pantalla con pestanas, como la programacion de
    SIIFWEB y regalias (antes eran pestanas en linea del formulario)."""

    def setUp(self):
        self.client.force_login(self.admin)
        pk = self.proyecto.pk
        self.url = reverse("admin:convocatorias_proyectoconvocatoria_programacion", args=(pk,))
        self.matriz = reverse("admin:convocatorias_proyectoconvocatoria_pf_matriz", args=(pk,))
        self.guardar = reverse("admin:convocatorias_proyectoconvocatoria_pf_guardar", args=(pk,))
        self.elegir = reverse("admin:convocatorias_proyectoconvocatoria_pf_elegir", args=(pk,))
        self.familias = TipoBeneficiario.objects.create(nombre="Familias")

    def test_un_boton_programacion_con_tres_pestanas(self):
        formulario = self.client.get(reverse("admin:convocatorias_proyectoconvocatoria_change", args=(self.proyecto.pk,)))
        self.assertContains(formulario, self.url)
        self.assertContains(formulario, "Programación")
        self.assertNotContains(formulario, "beneficiarios-TOTAL_FORMS")             # ya no van en linea
        self.assertContains(self.client.get(self.url), 'name="panel" value="beneficiarios"')    # la primera
        for panel in ("beneficiarios", "metas", "fuentes"):
            with self.subTest(panel=panel):
                pagina = self.client.get(self.url, {"panel": panel})
                self.assertEqual(pagina.status_code, 200)
                self.assertContains(pagina, f'name="panel" value="{panel}"')
                self.assertContains(pagina, "Volver al proyecto")
                for titulo in ("Beneficiarios", "Indicadores MGA", "Fuentes de financiación"):
                    self.assertContains(pagina, titulo)

    def test_beneficiarios(self):
        agregado = self.client.get(self.matriz, {"panel": "beneficiarios", "agregar_tipo": self.familias.pk})
        self.assertContains(agregado, f'name="v-{self.familias.pk}"')
        self.assertFalse(BeneficiarioProyecto.objects.exists())                     # agregar no guarda
        datos = {"panel": "beneficiarios", "tipos": [self.familias.pk]}
        self.assertContains(self.client.post(self.guardar, {**datos, f"v-{self.familias.pk}": "1.250"}),
                            "1 casilla con error")
        self.assertContains(self.client.post(self.guardar, {**datos, f"v-{self.familias.pk}": "1250"}),
                            "Guardado: 1 nuevos.")
        self.assertEqual(BeneficiarioProyecto.objects.get().numero, 1250)
        self.assertContains(self.client.post(self.guardar, {**datos, f"v-{self.familias.pk}": ""}), "Guardado: 1 borrados.")

    def test_indicadores_mga_por_vigencia(self):
        nueva = self.client.get(self.matriz, {"panel": "metas", "agregar_vigencia": 2026})
        self.assertContains(nueva, "Vigencia 2026")
        con_meta = self.client.get(self.matriz, {"panel": "metas", "vigencias": [2026], "en": 2026,
                                                 "agregar_meta": self.meta.pk})
        self.assertContains(con_meta, f'name="v-2026-{self.meta.pk}"')
        datos = {"panel": "metas", "vigencias": [2026], "metas-2026": [self.meta.pk]}
        self.assertContains(self.client.post(self.guardar, {**datos, f"v-2026-{self.meta.pk}": "-1"}), "1 casilla con error")
        self.assertContains(self.client.post(self.guardar, {**datos, f"v-2026-{self.meta.pk}": "3.5"}), "Guardado: 1 nuevos.")
        self.assertEqual(MetaProyectoConvocatoria.objects.get().valor, Decimal("3.5"))
        abierta = self.client.get(self.url, {"panel": "metas"})
        self.assertContains(abierta, f'value="3.5"')

    def test_fuentes_con_moneda(self):
        datos = {"panel": "fuentes", "vigencias": [2026], "fuentes-2026": [self.fuente.pk]}
        f = self.fuente.pk
        respuesta = self.client.post(self.guardar, {**datos, f"c-2026-{f}": "200000", f"p-2026-{f}": "50000.5",
                                                    f"m-2026-{f}": "USD"})
        self.assertContains(respuesta, "Guardado: 1 nuevos.")
        fila = FuenteProyectoConvocatoria.objects.get()
        self.assertEqual((fila.valor_comprometido, fila.valor_pagado, fila.moneda), (Decimal(200000), Decimal("50000.5"), "USD"))
        self.assertContains(self.client.post(self.guardar, {**datos, f"c-2026-{f}": "1", f"m-2026-{f}": "XXX"}),
                            "1 casilla con error")
        self.assertContains(self.client.post(self.guardar, {**datos, f"m-2026-{f}": "USD"}), "Guardado: 1 borrados.")

    def test_la_ventana_de_agregar(self):
        metas = self.client.get(self.elegir, {"panel": "metas", "vigencias": [2026], "tipo": "meta", "en": 2026,
                                              "q": self.meta.codigo})
        self.assertContains(metas, "Agregar una meta del plan a 2026")
        self.assertContains(metas, f"<b>{self.meta.codigo}</b>")
        self.assertContains(metas, "agregar_meta")
        tipos = self.client.get(self.elegir, {"panel": "beneficiarios", "tipo": "tipo"})
        self.assertContains(tipos, "Familias")
        self.assertContains(tipos, reverse("admin:convocatorias_tipobeneficiario_add"))
        fuentes = self.client.get(self.elegir, {"panel": "fuentes", "vigencias": [2026], "tipo": "fuente", "en": 2026,
                                                "q": "libre destinación", "solo": "resultados"})
        self.assertContains(fuentes, "Ingresos corrientes de libre destinación")
        sin_vigencia = self.client.get(self.elegir, {"panel": "fuentes", "tipo": "fuente"})
        self.assertEqual(sin_vigencia.status_code, 400)


class ElRol(Datos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.usuario = get_user_model().objects.create_user("convocatorias", "c@b.co", "clave", is_staff=True)
        cls.usuario.groups.add(Group.objects.get(name=ROL))

    def setUp(self):
        self.client.force_login(self.usuario)

    def test_la_migracion_le_dio_sus_permisos(self):
        tiene = {(p.content_type.app_label, p.codename)
                 for p in Group.objects.get(name=ROL).permissions.select_related("content_type")}
        esperados = {(app, codigo) for app, codigos in migracion_del_rol.PERMISOS.items() for codigo in codigos}
        esperados |= {("convocatorias", codigo) for codigo in migracion_comentarios.CODIGOS}
        self.assertEqual(tiene, esperados)

    def test_abre_las_listas_y_agrega_pero_no_borra_convocatorias(self):
        for modelo in ("convocatoria", "proyectoconvocatoria", "pais", "participante", "publico", "segmento",
                       "aliado", "clasificacionaliado", "responsable", "tipobeneficiario"):
            with self.subTest(modelo=modelo):
                self.assertEqual(self.client.get(reverse(f"admin:convocatorias_{modelo}_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:convocatorias_convocatoria_add")).status_code, 200)
        borrar = reverse("admin:convocatorias_convocatoria_delete", args=(self.cerrada.pk,))
        self.assertEqual(self.client.get(borrar).status_code, 403)

    def test_el_autocompletado_de_lo_de_siifweb(self):
        for modelo, campo in (("convocatoria", "dependencias"), ("convocatoria", "sectores"),
                              ("proyectoconvocatoria", "municipios"), ("metaproyectoconvocatoria", "meta"),
                              ("fuenteproyectoconvocatoria", "fuente")):
            with self.subTest(campo=campo):
                respuesta = self.client.get(reverse("admin:autocomplete"), {
                    "app_label": "convocatorias", "model_name": modelo, "field_name": campo, "term": ""})
                self.assertEqual(respuesta.status_code, 200)

    def test_edita_beneficiarios_metas_y_fuentes(self):
        url = reverse("admin:convocatorias_proyectoconvocatoria_programacion", args=(self.proyecto.pk,))
        self.assertContains(self.client.get(url, {"panel": "metas"}), ">Guardar<")
        guardar = reverse("admin:convocatorias_proyectoconvocatoria_pf_guardar", args=(self.proyecto.pk,))
        respuesta = self.client.post(guardar, {"panel": "metas", "vigencias": [2026], "metas-2026": [self.meta.pk],
                                               f"v-2026-{self.meta.pk}": "2"})
        self.assertContains(respuesta, "Guardado: 1 nuevos.")

    def test_agrega_comentarios(self):
        url = reverse("admin:convocatorias_proyectoconvocatoria_comentarios", args=(self.proyecto.pk,))
        self.assertContains(self.client.get(url), "Nuevo comentario")
        self.client.post(url, {"accion": "agregar", "texto": "Revisado"})
        self.assertEqual(ComentarioProyectoConvocatoria.objects.get().usuario, self.usuario)

    def test_agrega_comentarios_de_la_convocatoria(self):
        url = reverse("admin:convocatorias_convocatoria_comentarios", args=(self.abierta.pk,))
        self.assertContains(self.client.get(url), "Nuevo comentario")
        self.client.post(url, {"accion": "agregar", "texto": "Revisada"})
        self.assertEqual(ComentarioConvocatoria.objects.get().usuario, self.usuario)

    def test_no_abre_siifweb_cuipo_ni_regalias(self):
        for nombre in ("admin:siifweb_proyecto_changelist", "admin:cuipo_corteejecuciongastos_changelist",
                       "admin:regalias_proyectodepartamento_changelist", "admin:auth_user_changelist"):
            with self.subTest(pagina=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 403)

    def test_el_menu(self):
        """Su seccion y Metas (consulta, para elegir la meta del proyecto); nada de las cargas."""
        peticion = RequestFactory().get("/admin/")
        peticion.user = self.usuario
        enlaces = [str(item["link"]) for grupo in admin.site.get_sidebar_list(peticion)
                   for item in grupo["items"] if item["has_permission"]]
        propios = [e for e in enlaces if "/convocatorias/" in e]
        self.assertEqual(len(propios), 10)
        self.assertEqual(set(enlaces) - set(propios), {reverse("admin:siifweb_metaindicador_changelist")})
