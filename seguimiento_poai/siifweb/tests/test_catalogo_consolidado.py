"""El catalogo MGA consolidado de 2021, 2025 y 2026 en el catalogo PIIP (migraciones 0030 y 0031,
29/11/2026): versiones, indicador principal, descripcion del producto por version, unidades
unificadas, la pestana de descripciones del producto y la ventana con ellas en la Ficha PIIP."""
from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.test import TestCase
from django.urls import reverse

from siifweb.models import (DescripcionProductoCatalogo, IndicadorCatalogo, MedidoATravesDe, ProductoCatalogo,
                            UnidadMedida, VersionCatalogoMGA)

from .fabricas import cadena, proyecto
from .test_formulacion_piip import HOMOLOGADO, carga_piip, fila


class LoQueDejaLaMigracion(TestCase):
    def test_las_tres_versiones_con_sus_indicadores(self):
        # Con order_by: Django no aplica el orden del modelo en las consultas con agregados
        self.assertEqual(list(VersionCatalogoMGA.objects.annotate(n=Count("indicadores")).order_by("fecha")
                              .values_list("nombre", "n")),
                         [("Julio de 2021", 11189), ("Junio de 2025", 11110), ("Junio de 2026", 13687)])
        # Los que solo estan en 2021 tambien: cubren proyectos viejos
        solo_2021 = (IndicadorCatalogo.objects.annotate(n=Count("versiones"))
                     .filter(n=1, versiones__nombre="Julio de 2021").count())
        self.assertEqual(solo_2021, 1942)

    def test_cada_producto_tiene_un_indicador_principal(self):
        self.assertEqual(IndicadorCatalogo.objects.filter(principal=True).count(), ProductoCatalogo.objects.count())
        self.assertFalse(ProductoCatalogo.objects.annotate(n=Count("indicadores", filter=Q(indicadores__principal=True)))
                         .exclude(n=1).exists())

    def test_la_descripcion_va_por_producto_y_version_y_puede_cambiar(self):
        self.assertEqual(DescripcionProductoCatalogo.objects.count(), 14604)
        self.assertFalse(DescripcionProductoCatalogo.objects.filter(descripcion="").exists())
        cambia = (ProductoCatalogo.objects.annotate(n=Count("descripciones__descripcion", distinct=True))
                  .filter(n__gt=1).first())
        self.assertIsNotNone(cambia)
        versiones = [d.version.nombre for d in cambia.descripciones.all()]
        self.assertEqual(versiones, sorted(versiones, key=lambda n: VersionCatalogoMGA.objects.get(nombre=n).fecha))

    def test_unidades_y_medidos_unificados(self):
        unidades = set(UnidadMedida.objects.values_list("nombre", flat=True))
        self.assertIn("Hectáreas", unidades)
        self.assertIn("Volumen", unidades)
        self.assertFalse({"Héctareas", "Volúmen"} & unidades)
        medidos = set(MedidoATravesDe.objects.values_list("nombre", flat=True))
        self.assertIn("Número de proyectos", medidos)
        self.assertFalse({"Numero de proyectos", "número de pacientes"} & medidos)

    def test_los_que_ya_estaban_siguen_con_su_homologacion(self):
        i = IndicadorCatalogo.objects.select_related("indicador_pdd", "producto").get(codigo=HOMOLOGADO)
        self.assertEqual((i.indicador_pdd.codigo, i.homologado_por_codigo, i.producto.codigo),
                         (HOMOLOGADO, True, "4104020"))
        self.assertTrue(i.versiones.exists())


class LaVentanaDeLaFicha(TestCase):
    """En la Ficha PIIP del expediente, el nombre del producto abre una ventana con todas sus
    descripciones, una por version: ayudan con los proyectos viejos."""

    def test_el_producto_lleva_sus_descripciones_por_version(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@b.co", "clave"))
        proy = proyecto()
        cadena(proy)
        carga_piip([fila()])
        producto = ProductoCatalogo.objects.get(codigo="4104020")
        descripciones = list(producto.descripciones.select_related("version"))
        self.assertTrue(descripciones)
        url = reverse("admin:siifweb_proyecto_ficha_ejecucion", args=(proy.pk,)) + "?panel=piip"
        html = self.client.get(url).content.decode()
        indicador = IndicadorCatalogo.objects.get(codigo=HOMOLOGADO).en_proyectos.get()
        self.assertIn(f"document.getElementById('desc-{indicador.pk}').showModal()", html)
        self.assertIn(f'<dialog class="desc-modal" id="desc-{indicador.pk}"', html)
        for d in descripciones:
            self.assertIn(f'<div class="etiqueta">{d.version.nombre}</div>', html)


class LaPestanaDelProducto(TestCase):
    def test_las_descripciones_van_en_su_pestana(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", "a@b.co", "clave"))
        producto = ProductoCatalogo.objects.get(codigo="4104020")
        respuesta = self.client.get(reverse("admin:siifweb_productocatalogo_change", args=(producto.pk,)))
        self.assertEqual(respuesta.status_code, 200)
        [inline] = [i for i in respuesta.context["inline_admin_formsets"]
                    if i.formset.model is DescripcionProductoCatalogo]
        self.assertTrue(inline.opts.tab)
        self.assertEqual(len(inline.formset.forms) - inline.formset.extra, producto.descripciones.count())
