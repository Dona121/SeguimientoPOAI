"""El campo convocantes y la carga de la Matriz de Convocatorias SDP (migraciones 0005 y 0006, 30/11/2026).

La carga se prueba con datos pequenos (importar y deshacer reciben los datos); el archivo real se
revisa aparte: cuantos registros trae y que cumpla las decisiones del usuario.
"""
import importlib
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from convocatorias.models import (Aliado, ClasificacionAliado, ComentarioConvocatoria, ComentarioProyectoConvocatoria,
                                  Convocatoria, Pais, ProyectoConvocatoria, Responsable)
from siifweb.models import DependenciaResponsable, MetaIndicador, Municipio, SectorMGA

carga = importlib.import_module("convocatorias.migrations.0006_datos_matriz_de_convocatorias")
ARCHIVO = json.loads(carga.ARCHIVO.read_text(encoding="utf-8"))
BOGOTA = ZoneInfo("America/Bogota")
LISTA = reverse("admin:convocatorias_convocatoria_changelist")


class LaCarga(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dependencia = DependenciaResponsable.objects.get_or_create(nombre="Secretaría de Planeación")[0]
        cls.sector = SectorMGA.objects.create(codigo="99", descripcion="Sector de prueba")
        cls.municipio = Municipio.objects.order_by("nombre").first()
        cls.meta = MetaIndicador.objects.filter(codigo__isnull=False).first()

    def datos(self, **cambios):
        convocatoria = {
            "id": 7, "nombre": "Fondo para el agua", "objetivo": "Agua para todos",
            "convocantes": ["Agencia Atenea", "Embajada de Japón"], "pais": "Japón", "segmento": "Subvención",
            "apertura": "2026-01-01", "cierre": "2026-12-31", "estado_monto": "ES", "monto": "25000.5", "moneda": "USD",
            "observaciones_monto": "Hasta 25.000,5 USD", "que_ofrece": "", "sectores": ["99"],
            "dependencias": ["Secretaría de Planeación"], "participantes": ["Entidades territoriales"],
            "publicos": ["Mujeres"], "enlace_convocatoria": "https://ejemplo.org/agua",
            "enlace_del_actor": "https://ejemplo.org/", "comentario": "Fila de la matriz: ID 7\nObservaciones: en inglés"}
        proyecto = {
            "convocatoria": 7, "nombre": "Acueducto veredal", "dependencia": "Secretaría de Planeación",
            "responsable": "Alvaro Contreras", "municipios": [self.municipio.nombre],
            "aliados": ["Junta de Acción Comunal Pichilín"], "beneficiarios": [["Familias", 120]],
            "meta": self.meta.codigo, "valor_meta": "3", "vigencia": 2026, "postulacion": "2026-02-15",
            "comentario": "Estado: Subsanaciones"}
        convocatoria.update(cambios.pop("convocatoria", {}))
        proyecto.update(cambios.pop("proyecto", {}))
        return {"convocatorias": [convocatoria], "proyectos": [proyecto],
                "convocantes_de_digitadas": [{"nombre": "Convocatoria digitada", "convocantes": ["Agencia Atenea"]}]}

    def test_carga_la_convocatoria_y_su_proyecto(self):
        digitada = Convocatoria.objects.create(nombre="CONVOCATORIA DIGITADA")
        self.assertEqual(carga.importar(apps, self.datos()), (1, 1))
        c = Convocatoria.objects.get(nombre="Fondo para el agua")
        self.assertEqual((c.objetivo, c.estado_monto, str(c.monto), c.moneda, c.observaciones_monto),
                         ("Agua para todos", "ES", "25000.50000", "USD", "Hasta 25.000,5 USD"))
        self.assertEqual(c.fecha_apertura, datetime(2026, 1, 1, 0, 0, tzinfo=BOGOTA))
        self.assertEqual(c.fecha_cierre, datetime(2026, 12, 31, 23, 59, tzinfo=BOGOTA))
        self.assertEqual(sorted((a.nombre, a.clasificacion.nombre) for a in c.convocantes.all()),
                         [("Agencia Atenea", "Convocante"), ("Embajada de Japón", "Convocante")])
        self.assertEqual([p.nombre for p in c.paises.all()], ["Japón"])
        self.assertEqual([s.nombre for s in c.segmentos.all()], ["Subvención"])
        self.assertEqual((list(c.sectores.all()), list(c.dependencias.all())), ([self.sector], [self.dependencia]))
        self.assertEqual([x.nombre for x in c.quienes_pueden_participar.all()], ["Entidades territoriales"])
        self.assertEqual([x.nombre for x in c.publico_priorizado.all()], ["Mujeres"])
        comentario = ComentarioConvocatoria.objects.get(convocatoria=c)
        self.assertEqual((comentario.texto, comentario.usuario), ("Fila de la matriz: ID 7\nObservaciones: en inglés", None))

        p = ProyectoConvocatoria.objects.get(convocatoria=c)
        self.assertEqual((p.nombre, p.dependencia, p.responsable.nombre), ("Acueducto veredal", self.dependencia,
                                                                            "Alvaro Contreras"))
        self.assertEqual(p.fecha_postulacion, datetime(2026, 2, 15, tzinfo=BOGOTA))
        self.assertEqual((list(p.municipios.all()), [a.nombre for a in p.aliados.all()]),
                         ([self.municipio], ["Junta de Acción Comunal Pichilín"]))
        self.assertIsNone(p.aliados.get().clasificacion)                    # los del proyecto no son convocantes
        self.assertEqual([(b.tipo.nombre, b.numero) for b in p.beneficiarios.all()], [("Familias", 120)])
        self.assertEqual([(m.vigencia, m.meta, m.valor) for m in p.metas.all()], [(2026, self.meta, 3)])
        self.assertEqual([(x.texto, x.usuario) for x in ComentarioProyectoConvocatoria.objects.filter(proyecto=p)],
                         [("Estado: Subsanaciones", None)])
        self.assertEqual([a.nombre for a in digitada.convocantes.all()], ["Agencia Atenea"])

    def test_no_duplica_y_usa_lo_que_ya_esta(self):
        """La segunda vez no crea nada; un catalogo que ya esta, aunque cambie en mayusculas o tildes, se usa."""
        pais = Pais.objects.create(nombre="JAPON")
        atenea = Aliado.objects.create(nombre="agencia atenea")
        digitada = Convocatoria.objects.create(nombre="Convocatoria digitada")
        digitada.convocantes.add(Aliado.objects.create(nombre="Minciencias"))
        carga.importar(apps, self.datos())
        self.assertEqual(carga.importar(apps, self.datos()), (0, 0))
        c = Convocatoria.objects.get(nombre="Fondo para el agua")
        self.assertEqual(list(c.paises.all()), [pais])
        self.assertIn(atenea, c.convocantes.all())
        atenea.refresh_from_db()
        self.assertIsNone(atenea.clasificacion)                             # no se cambia lo que ya estaba
        self.assertEqual((Pais.objects.count(), Aliado.objects.filter(nombre__iexact="agencia atenea").count()), (1, 1))
        self.assertEqual([a.nombre for a in digitada.convocantes.all()], ["Minciencias"])
        self.assertEqual((ProyectoConvocatoria.objects.count(), ComentarioConvocatoria.objects.count()), (1, 1))

    def test_si_falta_una_referencia_no_carga_nada(self):
        datos = self.datos(proyecto={"dependencia": "Secretaría que no existe"}, convocatoria={"sectores": ["99", "00"]})
        with self.assertRaisesMessage(LookupError, "dependencias: Secretaría que no existe"):
            carga.importar(apps, datos)
        with self.assertRaisesMessage(LookupError, "sectores: 00"):
            carga.importar(apps, datos)
        self.assertFalse(Convocatoria.objects.exists())
        self.assertFalse(ClasificacionAliado.objects.exists())

    def test_sin_reportes_de_siifweb_no_carga(self):
        """La base de las pruebas no tiene reportes: la migracion no trae la matriz."""
        carga.cargar(apps, None)
        self.assertFalse(Convocatoria.objects.exists())

    def test_deshacer_borra_solo_lo_importado(self):
        digitada = Convocatoria.objects.create(nombre="Convocatoria del equipo")
        ProyectoConvocatoria.objects.create(convocatoria=digitada, nombre="Acueducto veredal")
        carga.importar(apps, self.datos())
        carga.deshacer(apps, self.datos())
        self.assertEqual(list(Convocatoria.objects.all()), [digitada])
        self.assertEqual(ProyectoConvocatoria.objects.get().convocatoria, digitada)
        self.assertTrue(Responsable.objects.filter(nombre="Alvaro Contreras").exists())     # los catalogos quedan


class ElArchivo(TestCase):
    """El JSON que carga la migracion, con las decisiones del usuario del 30/11/2026."""

    def test_cuanto_trae(self):
        self.assertEqual((len(ARCHIVO["convocatorias"]), len(ARCHIVO["proyectos"])), (117, 21))
        self.assertEqual(len({n for c in ARCHIVO["convocatorias"] for n in c["convocantes"]}), 83)
        self.assertEqual(len({c["pais"] for c in ARCHIVO["convocatorias"] if c["pais"]}), 13)

    def test_las_decisiones_del_usuario(self):
        proyectos = ARCHIVO["proyectos"]
        nombres = [p["nombre"].casefold() for p in proyectos]
        self.assertNotIn("iniciativa", nombres)
        for texto in ("no es con proyecto", "es con la inscripción", "apoyo por parte", "no aplica"):
            self.assertFalse([n for n in nombres if n.startswith(texto)], texto)
        self.assertTrue(all(p["meta"] is None or p["valor_meta"] for p in proyectos))
        self.assertEqual({p["responsable"] for p in proyectos} & {"Alvaro Contreras", "Alvaro Lopez"},
                         {"Alvaro Contreras"})
        sabanas = {"Buenavista", "Corozal", "Los Palmitos", "El Roble", "Galeras", "Sampués", "San Juan De Betulia",
                   "San Pedro", "San Luis De Sincé"}
        self.assertTrue(any(sabanas <= set(p["municipios"]) for p in proyectos))
        ids = {c["id"] for c in ARCHIVO["convocatorias"]}
        self.assertTrue(all(p["convocatoria"] in ids for p in proyectos))
        self.assertTrue(all(c["convocantes"] and c["comentario"].startswith(carga.MARCA) for c in ARCHIVO["convocatorias"]))


class LosConvocantes(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_superuser("admin", "a@b.co", "clave")
        cls.minciencias = Aliado.objects.create(nombre="Minciencias")
        cls.junta = Aliado.objects.create(nombre="Junta de Acción Comunal Pichilín")
        cls.agro = Convocatoria.objects.create(nombre="Agro por la vida")
        cls.agro.convocantes.add(cls.minciencias)
        cls.agro.aliados.add(cls.junta)
        cls.otra = Convocatoria.objects.create(nombre="Otra convocatoria")

    def setUp(self):
        self.client.force_login(self.admin)

    def test_en_la_lista_y_en_el_formulario(self):
        self.assertContains(self.client.get(LISTA), "Convoca: Minciencias")
        formulario = self.client.get(reverse("admin:convocatorias_convocatoria_change", args=(self.agro.pk,)))
        self.assertContains(formulario, 'name="convocantes"')

    def test_el_filtro_solo_ofrece_convocantes(self):
        respuesta = self.client.get(LISTA)
        filtro = next(f for f in respuesta.context["cl"].filter_specs if getattr(f, "field_path", "") == "convocantes")
        self.assertEqual([nombre for _, nombre in filtro.lookup_choices], ["Minciencias"])
        filtrada = self.client.get(LISTA, {"convocantes__id__exact": [self.minciencias.pk]})
        self.assertEqual([c.pk for c in filtrada.context["proyectos"]], [self.agro.pk])

    def test_se_busca_por_convocante(self):
        respuesta = self.client.get(LISTA, {"q": "minciencias"})
        self.assertEqual([c.pk for c in respuesta.context["proyectos"]], [self.agro.pk])
