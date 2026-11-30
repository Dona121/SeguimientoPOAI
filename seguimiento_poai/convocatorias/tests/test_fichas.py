"""Las fichas de la convocatoria y del proyecto (30/11/2026): lo diligenciado en el formulario en solo
lectura, como la ficha de ejecucion de SIIFWEB, con los proyectos de la convocatoria en una ventana y
la programacion y los comentarios del proyecto."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse

from convocatorias.models import (Aliado, BeneficiarioProyecto, ComentarioConvocatoria, ComentarioProyectoConvocatoria,
                                  FuenteProyectoConvocatoria, MetaProyectoConvocatoria, TipoBeneficiario)
from convocatorias.tests.test_convocatorias import ROL, Datos
from siifweb.models import Municipio


class LasFichas(Datos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.abierta.convocantes.add(Aliado.objects.create(nombre="Minciencias"))
        cls.municipio = Municipio.objects.order_by("nombre").first()
        cls.proyecto.municipios.add(cls.municipio)
        BeneficiarioProyecto.objects.create(proyecto=cls.proyecto, tipo=TipoBeneficiario.objects.create(nombre="Familias"),
                                            numero=1250)
        MetaProyectoConvocatoria.objects.create(proyecto=cls.proyecto, vigencia=2026, meta=cls.meta, valor=Decimal("3.5"))
        FuenteProyectoConvocatoria.objects.create(proyecto=cls.proyecto, vigencia=2026, fuente=cls.fuente,
                                                  valor_comprometido=Decimal("200000"), moneda="COP")
        ComentarioConvocatoria.objects.create(convocatoria=cls.abierta, texto="Fila de la matriz: ID 7")
        ComentarioProyectoConvocatoria.objects.create(proyecto=cls.proyecto, texto="Falta la carta de aval",
                                                      usuario=cls.admin)
        cls.url_convocatoria = reverse("admin:convocatorias_convocatoria_ficha", args=(cls.abierta.pk,))
        cls.url_proyecto = reverse("admin:convocatorias_proyectoconvocatoria_ficha", args=(cls.proyecto.pk,))

    def setUp(self):
        self.client.force_login(self.admin)

    def test_la_carpeta_de_las_listas(self):
        """Cada fila de las listas abre su ficha con la carpeta."""
        self.assertContains(self.client.get(reverse("admin:convocatorias_convocatoria_changelist")), self.url_convocatoria)
        self.assertContains(self.client.get(reverse("admin:convocatorias_proyectoconvocatoria_changelist")),
                            self.url_proyecto)

    def test_el_boton_esta_en_el_formulario(self):
        for modelo, objeto, url in (("convocatoria", self.abierta, self.url_convocatoria),
                                    ("proyectoconvocatoria", self.proyecto, self.url_proyecto)):
            formulario = self.client.get(reverse(f"admin:convocatorias_{modelo}_change", args=(objeto.pk,)))
            self.assertContains(formulario, url)

    def test_la_ficha_de_la_convocatoria(self):
        respuesta = self.client.get(self.url_convocatoria)
        for texto in ("Convocatoria de agua potable", "Convoca: Minciencias", "Información general", "Fechas", "Monto",
                      "Clasificación", "Detalles", "USD 1.500.000", "10 días para el cierre", "https://ejemplo.org/agua",
                      "Secretaría de Planeación", "Sector de prueba", "Colombia", "Volver a la convocatoria",
                      "Proyectos (1)", "Postulado", "Importado de la matriz", "Fila de la matriz: ID 7"):
            self.assertContains(respuesta, texto)
        self.assertContains(respuesta, "<tr><th>Correo de contacto</th><td>-</td></tr>", html=True)   # vacio
        # El proyecto abre su detalle en una ventana, con su programacion y los enlaces a su ficha y su formulario
        self.assertContains(respuesta, f'id="proyecto-{self.proyecto.pk}"')
        self.assertContains(respuesta, self.url_proyecto)
        self.assertContains(respuesta, reverse("admin:convocatorias_proyectoconvocatoria_change", args=(self.proyecto.pk,)))
        self.assertContains(respuesta, f"{self.meta.codigo}</b> - ")

    def test_la_ficha_del_proyecto(self):
        respuesta = self.client.get(self.url_proyecto)
        for texto in ("Acueducto veredal", "BPIN 2026000020001", "Convocatoria: Convocatoria de agua potable",
                      "Secretaría de Planeación", "Ana Pérez", self.municipio.nombre, "Trazabilidad", "Postulado",
                      "Beneficiarios (1)", "Familias", "1.250", "Indicadores MGA (1)", f"{self.meta.codigo}</b> - ",
                      "Fuentes de financiación (1)", "COP 200.000", "Comentarios (1)", "Falta la carta de aval",
                      "Volver al proyecto"):
            self.assertContains(respuesta, texto)
        self.assertContains(respuesta, self.url_convocatoria)            # la convocatoria lleva a su ficha

    def test_sin_permiso_de_ver_no_entra(self):
        sin_permiso = get_user_model().objects.create_user("sin", "s@b.co", "clave", is_staff=True)
        self.client.force_login(sin_permiso)
        self.assertEqual(self.client.get(self.url_convocatoria).status_code, 403)
        self.assertEqual(self.client.get(self.url_proyecto).status_code, 403)

    def test_el_rol_ve_las_fichas_completas(self):
        usuario = get_user_model().objects.create_user("equipo", "e@b.co", "clave", is_staff=True)
        usuario.groups.add(Group.objects.get(name=ROL))
        self.client.force_login(usuario)
        for url in (self.url_convocatoria, self.url_proyecto):
            respuesta = self.client.get(url)
            self.assertContains(respuesta, "Beneficiarios (1)")
            self.assertContains(respuesta, "Comentarios (1)")
