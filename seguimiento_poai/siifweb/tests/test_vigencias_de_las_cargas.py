"""Las cargas de los reportes de ejecucion (los de SIIFWEB y los cortes del CUIPO) ofrecen vigencias solo hasta
el año en curso (revision de codigo, 5/12/2026): la lista del sistema llega a once años adelante, y al elegir
un año futuro por error la carga guardaba toda la ejecucion en esa vigencia."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone


class LasCargasNoOfrecenAñosFuturos(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser("cargas", "c@sucre.gov.co", "clave"))
        self.año = timezone.localdate().year

    def vigencias(self, nombre):
        form = self.client.get(reverse(f"admin:{nombre}_add")).context["adminform"].form
        return [v for v, _ in form.fields["vigencia"].choices if v != ""]

    def test_reportes_de_siifweb(self):
        vigencias = self.vigencias("siifweb_cargareporte")
        self.assertEqual((min(vigencias), max(vigencias)), (2010, self.año))

    def test_cortes_del_cuipo(self):
        vigencias = self.vigencias("cuipo_corteejecuciongastos")
        self.assertEqual((min(vigencias), max(vigencias)), (2010, self.año))

    def test_un_año_futuro_no_pasa(self):
        respuesta = self.client.post(reverse("admin:siifweb_cargareporte_add"),
                                     {"tipo_reporte": "cdp", "vigencia": self.año + 1})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("vigencia", respuesta.context["adminform"].form.errors)
