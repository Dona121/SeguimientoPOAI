"""Reporte Indicadores proyectos regalias (pedido del usuario, 5/12/2026), en la pagina Reportes.

Una fila por indicador programado de cada proyecto de regalias: el proyecto, su responsable (la entidad o
secretaria; en municipios, la entidad ejecutora), el producto, el indicador, el tipo de acumulacion y la
meta total. Los proyectos sin indicadores programados no salen. Desde el 5/12/2026 (pedido del usuario) dice
si el indicador es el principal del producto (Si) o uno secundario (No).

Como el de seguimiento fisico (reporte_seguimiento): solo las hojas de la matriz que el usuario ve, y en
Excel como rango, sin formato de tabla.
"""
from django.utils.functional import cached_property

from siifweb import registro_reportes

from .models import ProgramacionIndicadorRegalias
from .reporte_seguimiento import ACUMULACION, clasificaciones_visibles, opciones_de_clasificacion, responsables

G = "Indicadores"
COLUMNAS = [
    ("bpin",             "BPIN",                     "texto",  G),
    ("nombre_proyecto",  "Nombre del Proyecto",      "texto",  G),
    ("responsable",      "Responsable",              "texto",  G),
    ("codigo_producto",  "Código Producto",          "texto",  G),
    ("producto",         "Producto",                 "texto",  G),
    ("codigo_indicador", "Código Indicador",         "texto",  G),
    ("indicador",        "Indicador",                "texto",  G),
    ("principal",        "Indicador Principal",      "texto",  G),
    ("tipo_acumulacion", "Tipo de Acumulación",      "texto",  G),
    ("meta_total",       "Meta Total del Indicador", "numero", G),
]
ANCHOS = {"nombre_proyecto": 60, "producto": 50, "indicador": 50}


def construir(clasificaciones, bpines=None, nombre=None, entidad=None, clasificacion=None):
    """Las filas del reporte, ordenadas por BPIN, producto e indicador. `clasificaciones`: los codigos que el
    usuario puede ver; `clasificacion`: la que eligio en el filtro; `entidad`: la secretaria responsable."""
    qs = (ProgramacionIndicadorRegalias.objects
          .filter(proyecto__clasificacion__codigo__in=clasificaciones)
          .select_related("proyecto__dependencia", "proyecto__entidad_ejecutora", "indicador__producto"))
    if clasificacion:
        qs = qs.filter(proyecto__clasificacion_id=clasificacion)
    if bpines:
        qs = qs.filter(proyecto__bpin__in=bpines)
    if nombre:
        qs = qs.filter(proyecto__nombre__icontains=nombre)
    if entidad:
        qs = qs.filter(proyecto__dependencia_id=entidad)

    filas = []
    for p in qs.order_by("proyecto__bpin", "indicador__producto__codigo", "indicador__codigo"):
        proyecto, indicador = p.proyecto, p.indicador
        responsable = proyecto.dependencia or proyecto.entidad_ejecutora
        filas.append({
            "bpin": proyecto.bpin, "nombre_proyecto": proyecto.nombre,
            "responsable": str(responsable) if responsable else None,
            "codigo_producto": indicador.producto.codigo, "producto": indicador.producto.nombre,
            "codigo_indicador": indicador.codigo, "indicador": indicador.nombre,
            "principal": "Sí" if indicador.principal else "No",
            "tipo_acumulacion": ACUMULACION[p.acumula], "meta_total": p.meta_total,
        })
    return filas


class Reporte(registro_reportes.Reporte):
    """En la pagina Reportes (siifweb/registro_reportes.py). Como el de seguimiento fisico: solo las hojas que el
    usuario ve y en rango de Excel. El archivo lleva la hora de la descarga (pedido del usuario, 5/12/2026)."""
    clave, ruta, titulo, archivo = ("regalias_indicadores", "indicadores-proyectos-regalias",
                                    "Indicadores proyectos regalías", "indicadores_proyectos_regalias")
    archivo_con_hora = True
    excel = {"hoja": "Indicadores", "como_tabla": False, "anchos_col": ANCHOS}

    @cached_property
    def hojas(self):
        return clasificaciones_visibles(self.usuario)

    def permiso(self):
        return bool(self.hojas) and self.usuario.has_perm("regalias.view_programacionindicadorregalias")

    def filtros(self):
        return [
            self.opciones("clasificacion", "Clasificación", opciones_de_clasificacion(self.hojas)),
            self.opciones("entidad", "Responsable", responsables()),
            *self.bpin_y_nombre(),
        ]

    def columnas(self):
        return COLUMNAS

    def construir(self):
        return construir(self.hojas, bpines=self.lista("bpin"), nombre=self.nombre(), entidad=self.entero("entidad"),
                         clasificacion=self.entero("clasificacion"))
