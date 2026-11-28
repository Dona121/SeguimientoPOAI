"""La lista propia de las distribuciones por BPIN del CUIPO (28/11/2026), como las de proyectos de
SIIFWEB y regalias: la misma tabla y estilos (siifweb.lista_propia, siifweb/lista/), con sus
columnas en cuipo/distribuciones_lista.html. Se conserva lo de Unfold: busqueda, filtros,
paginas y las acciones con su casilla. Arriba, cuantas distribuciones hay en cada estado.
"""
from django.db.models import Count, prefetch_related_objects
from django.urls import reverse

from siifweb.lista_propia import ListaPropiaMixin

from . import distribucion
from .models import DistribucionBPIN

NOMBRE_DEL_PERIODO = {"10303": "Primer trimestre", "10606": "Segundo trimestre", "10909": "Tercer trimestre",
                      "11212": "Cuarto trimestre"}


class ListaDeDistribuciones(ListaPropiaMixin):
    change_list_template = "cuipo/distribuciones_lista.html"
    ORDEN_POR_COLUMNA = {
        "proyecto": (("bpin", "BPIN"),),
        "estado": (("estado", "Estado"), ("regla", "Regla")),
        "registros": (("n_filas", "Filas"), ("n_programados", "Programados")),
    }

    def datos_de_la_lista(self, request, cl, distribuciones):
        from siifweb.models import FormulacionProyecto
        nombres = dict(FormulacionProyecto.objects.filter(bpin__in={d.bpin for d in distribuciones})
                       .values_list("bpin", "nombre"))
        # Las lineas de toda la pagina de una vez: el cuadre y el numero de lineas salen de ahi
        prefetch_related_objects(distribuciones, "lineas", "validado_por")
        for d in distribuciones:
            d.url_distribuir = reverse("admin:cuipo_distribuir", args=(d.pk,))
            d.nombre = "Inversión sin proyecto" if d.bpin == "0" else nombres.get(d.bpin, "")
            d.regla_corta = d.get_regla_display().split(":")[0]
            d.periodo_texto = NOMBRE_DEL_PERIODO.get(d.periodo, d.periodo)
            d.n_lineas = len(d.lineas.all())
            d.filas_sin_cuadrar = sum(1 for f in distribucion.cuadre(d) if not f["cuadra"])
        return {}

    def conteos(self, filtradas):
        """Cuantas distribuciones hay en cada estado, en el orden del tramite."""
        cuantas = dict(DistribucionBPIN.objects.filter(pk__in=filtradas.values("pk")).order_by()
                       .values_list("estado").annotate(n=Count("pk")))
        return [(nombre, cuantas[valor]) for valor, nombre in DistribucionBPIN.Estado.choices if valor in cuantas]
