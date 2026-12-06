"""Los reportes de la pagina Reportes: cada uno con su ruta, su permiso, sus filtros, sus columnas y su
constructor (revision de codigo, 5/12/2026).

Hasta el 5/12/2026 los cinco eran diccionarios con funciones anonimas dentro de un metodo de ProyectoAdmin,
incluidos los dos de regalias: cambiar un reporte de regalias pedia tocar el admin de SIIFWEB, y los filtros
de un reporte no se podian probar por separado. Ahora cada reporte es una clase en el modulo de su app; el
admin recorre la lista REPORTES para armar las URL, el indice y la pagina (siifweb.admin.ProyectoAdmin).

Agregar un reporte: una subclase de Reporte en el modulo de su app, con su constructor, y su ruta en
REPORTES. El orden de la lista es el del indice.
"""
from django.utils.functional import cached_property
from django.utils.module_loading import import_string

REPORTES = [
    "siifweb.registro_reportes.ReporteFinanciero",
    "siifweb.registro_reportes.PlanIndicativo",
    "siifweb.registro_reportes.ProyectosProgramados",
    "regalias.reporte_seguimiento.Reporte",
    "regalias.reporte_indicadores.Reporte",
]

AYUDA_BPIN = "Uno o varios, separados por coma o espacio"


def clases():
    return [import_string(ruta) for ruta in REPORTES]


def disponibles(request):
    """Los reportes que el usuario puede abrir, en el orden del indice."""
    return [r for r in (clase(request) for clase in clases()) if r.permiso()]


class Reporte:
    clave = ""             # la de la pagina; el nombre de la URL es siifweb_proyecto_reporte_<clave>
    ruta = ""              # reporte-<ruta>/ bajo /admin/siifweb/proyecto/
    titulo = ""
    archivo = ""           # el nombre del Excel, con la fecha de la descarga
    archivo_con_hora = False
    excel = {}             # los argumentos de reportes.a_excel: hoja, tabla, anchos, como_tabla

    def __init__(self, request):
        self.request = request
        self.usuario = request.user

    @property
    def url(self):
        return f"admin:siifweb_proyecto_reporte_{self.clave}"

    def permiso(self):
        raise NotImplementedError

    def filtros(self):
        raise NotImplementedError

    def columnas(self):
        raise NotImplementedError

    def construir(self):
        raise NotImplementedError

    # Lo que llega en la solicitud

    def lista(self, nombre):
        return [x.strip() for x in self.request.GET.get(nombre, "").replace(",", " ").split() if x.strip()]

    def entero(self, nombre):
        valor = self.request.GET.get(nombre, "")
        return int(valor) if valor.isdecimal() else None

    def nombre(self):
        return self.request.GET.get("nombre", "").strip()

    def vigencias(self, disponibles):
        """Solo las que el selector ofrece: una que no esta (un enlace viejo, ?vigencia=2019 sin CDP de 2019)
        filtraba el reporte mientras el selector decia "Todas" (revision de codigo, 5/12/2026)."""
        return [int(x) for x in self.request.GET.getlist("vigencia") if x.isdecimal() and int(x) in disponibles]

    # Los campos de la pagina

    def texto(self, nombre, etiqueta, ayuda):
        return {"tipo": "texto", "nombre": nombre, "etiqueta": etiqueta, "ayuda": ayuda,
                "valor": self.request.GET.get(nombre, "")}

    def opciones(self, nombre, etiqueta, queryset):
        return {"tipo": "lista", "nombre": nombre, "etiqueta": etiqueta,
                "valor": self.entero(nombre), "opciones": [(o.pk, str(o)) for o in queryset]}

    def selector_de_vigencias(self, disponibles, etiqueta="Vigencia"):
        """Desplegable con casillas, varias a la vez (pedido del usuario, 2/12/2026)."""
        elegidas = set(self.vigencias(disponibles))
        return {"tipo": "vigencias", "nombre": "vigencia", "etiqueta": etiqueta,
                "opciones": disponibles, "valor": [v for v in disponibles if v in elegidas]}

    def bpin_y_nombre(self):
        return [self.texto("bpin", "BPIN", AYUDA_BPIN),
                self.texto("nombre", "Nombre del proyecto", "Parte del nombre...")]


class ReporteFinanciero(Reporte):
    clave, ruta, titulo, archivo = "financiero", "financiero", "Reporte Financiero del proyecto", "reporte_financiero"

    @cached_property
    def disponibles(self):
        from .models import Cdp
        return sorted(Cdp.objects.values_list("vigencia", flat=True).distinct())

    def permiso(self):
        # El de ver la lista de proyectos de SIIFWEB (ModelAdmin.has_view_permission)
        return self.usuario.has_perm("siifweb.view_proyecto") or self.usuario.has_perm("siifweb.change_proyecto")

    def filtros(self):
        return [self.selector_de_vigencias(self.disponibles), *self.bpin_y_nombre()]

    def columnas(self):
        from . import reportes
        return reportes.COLUMNAS

    def construir(self):
        from . import reportes
        return reportes.construir(vigencias=self.vigencias(self.disponibles), bpines=self.lista("bpin"),
                                  nombre=self.nombre())


class DeLaMeta(Reporte):
    """Los dos reportes del plan: filtran por la meta (MT, linea, sector y dependencia)."""

    def filtros_de_la_meta(self):
        from .models import DependenciaResponsable, LineaEstrategica, SectorPDD
        return [
            self.texto("mt", "MT", "Una o varias, separadas por coma o espacio"),
            self.opciones("linea", "Línea estratégica", LineaEstrategica.objects.order_by("descripcion")),
            self.opciones("sector", "Sector PDD", SectorPDD.objects.order_by("descripcion")),
            self.opciones("dependencia", "Dependencia responsable",
                          DependenciaResponsable.objects.filter(metaindicador__isnull=False).distinct()),
        ]

    def de_la_meta(self):
        return {"mts": self.lista("mt"), "linea": self.entero("linea"), "sector": self.entero("sector"),
                "dependencia": self.entero("dependencia")}


class PlanIndicativo(DeLaMeta):
    clave, ruta, titulo, archivo = "plan", "plan-indicativo", "Plan indicativo", "plan_indicativo"
    excel = {"hoja": "Plan indicativo", "tabla": "PlanIndicativo", "anchos_col": {}}

    def permiso(self):
        return self.usuario.has_perm("siifweb.view_metaindicador")

    def filtros(self):
        return self.filtros_de_la_meta()

    def columnas(self):
        from . import reportes
        return reportes.columnas_plan()

    def construir(self):
        from . import reportes
        return reportes.construir_plan(**self.de_la_meta())


class ProyectosProgramados(DeLaMeta):
    clave, ruta, titulo, archivo = ("proyectos", "proyectos-programados", "Proyectos programados",
                                    "proyectos_programados")
    excel = {"hoja": "Proyectos programados", "tabla": "ProyectosProgramados", "anchos_col": {"nombre_proyecto": 60}}

    @cached_property
    def disponibles(self):
        from .models import ProgramacionMeta
        # order_by() vacio: el orden por defecto incluye meta__codigo y con el el distinct repetiria cada año
        # una vez por meta
        return sorted(v for v in ProgramacionMeta.objects.order_by().values_list("vigencia", flat=True).distinct()
                      if v)

    def permiso(self):
        return self.usuario.has_perm("siifweb.view_programacionproyectos")

    def filtros(self):
        from .models import TipoBanco
        return [self.selector_de_vigencias(self.disponibles), *self.filtros_de_la_meta(),
                self.opciones("tipo_banco", "Tipo de banco", TipoBanco.objects.all()), *self.bpin_y_nombre()]

    def columnas(self):
        from . import reportes
        return reportes.columnas_proyectos()

    def construir(self):
        from . import reportes
        return reportes.construir_proyectos(
            **self.de_la_meta(), vigencias=self.vigencias(self.disponibles), tipo_banco=self.entero("tipo_banco"),
            bpines=self.lista("bpin"), nombre=self.nombre())
