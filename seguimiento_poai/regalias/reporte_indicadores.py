"""Reporte Indicadores proyectos regalias (pedido del usuario, 5/12/2026), en la pagina Reportes.

Una fila por indicador programado de cada proyecto de regalias: el proyecto, su entidad o secretaria y su
entidad ejecutora (en columnas aparte desde el 6/12/2026, pedido del usuario; antes una sola, Responsable, con
la ejecutora cuando faltaba la secretaria), el producto, el indicador, el tipo de acumulacion y la meta total. Desde el 5/12/2026 (pedido del usuario) dice si el indicador es el principal del producto (Si) o
uno secundario (No). Desde el 8/12/2026 (pedido del usuario), si el proyecto se formulo con el indicador o se agrego
aparte (Indicador de la Formulación: Sí o No). Desde el 11/12/2026 (pedido del usuario), los municipios del proyecto
separados por coma y espacio ("Corozal, Sincelejo"), en el orden del catalogo, como la columna MUNICIPIOS de la matriz.

Desde el 6/12/2026 salen todos los proyectos (pedido del usuario: le sirve para revisar cuales no tienen
indicadores). El que no tiene indicadores programados sale en una fila con los datos del proyecto y las
columnas del producto y del indicador vacias.

Como el de seguimiento fisico (reporte_seguimiento): solo las hojas de la matriz que el usuario ve, y en
Excel como rango, sin formato de tabla.
"""
from django.db.models import Prefetch
from django.utils.functional import cached_property

from siifweb import registro_reportes

from .models import ProgramacionIndicadorRegalias, ProyectoRegalias
from .reporte_seguimiento import (ACUMULACION, FORMULADO, clasificaciones_visibles, codigo_meta_pdd, datos_del_proyecto,
                                  opciones_de_clasificacion, responsables)

G = "Indicadores"
COLUMNAS = [
    ("bpin",             "BPIN",                     "texto",  G),
    ("nombre_proyecto",  "Nombre del Proyecto",      "texto",  G),
    ("entidad",          "Entidad o Secretaría",     "texto",  G),
    ("entidad_ejecutora", "Entidad Ejecutora",       "texto",  G),
    ("municipios",       "Municipios",               "texto",  G),
    ("codigo_producto",  "Código Producto",          "texto",  G),
    ("producto",         "Producto",                 "texto",  G),
    ("codigo_indicador", "Código Indicador",         "texto",  G),
    ("indicador",        "Indicador",                "texto",  G),
    ("principal",        "Indicador Principal",      "texto",  G),
    ("formulado",        "Indicador de la Formulación", "texto", G),
    ("tipo_acumulacion", "Tipo de Acumulación",      "texto",  G),
    # La meta del plan de desarrollo que el equipo eligio para el indicador (pedido del usuario, 7/12/2026)
    ("codigo_meta_pdd",  "Código Meta PDD",          "texto",  G),
    ("meta_total",       "Meta Total del Indicador", "numero", G),
]
ANCHOS = {"nombre_proyecto": 60, "producto": 50, "indicador": 50}


def construir(clasificaciones, bpines=None, nombre=None, entidad=None, clasificacion=None):
    """Las filas del reporte, ordenadas por BPIN, producto e indicador: una por indicador programado y una sola,
    sin indicador, para el proyecto que no tiene. `clasificaciones`: los codigos que el usuario puede ver;
    `clasificacion`: la que eligio en el filtro; `entidad`: la secretaria responsable."""
    qs = (ProyectoRegalias.objects
          .filter(clasificacion__codigo__in=clasificaciones)
          .select_related("dependencia", "entidad_ejecutora")
          .prefetch_related("municipios", Prefetch(
              "indicadores_programados",
              queryset=ProgramacionIndicadorRegalias.objects.select_related("indicador__producto").prefetch_related("metas_pdd")
                                                    .order_by("indicador__producto__codigo", "indicador__codigo"))))
    if clasificacion:
        qs = qs.filter(clasificacion_id=clasificacion)
    if bpines:
        qs = qs.filter(bpin__in=bpines)
    if nombre:
        qs = qs.filter(nombre__icontains=nombre)
    if entidad:
        qs = qs.filter(dependencia_id=entidad)

    filas = []
    for proyecto in qs.order_by("bpin"):
        del_proyecto = {**dict.fromkeys(c[0] for c in COLUMNAS), **datos_del_proyecto(proyecto),
                        "municipios": ", ".join(m.nombre for m in proyecto.municipios.all()) or None}
        programados = proyecto.indicadores_programados.all()
        if not programados:
            filas.append(del_proyecto)
        for p in programados:
            indicador = p.indicador
            filas.append({
                **del_proyecto,
                "codigo_producto": indicador.producto.codigo, "producto": indicador.producto.nombre,
                "codigo_indicador": indicador.codigo, "indicador": indicador.nombre,
                "principal": "Sí" if indicador.principal else "No", "formulado": FORMULADO[p.formulado],
                "tipo_acumulacion": ACUMULACION[p.acumula], "codigo_meta_pdd": codigo_meta_pdd(p),
                "meta_total": p.meta_total,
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
            self.opciones("entidad", "Entidad o secretaría", responsables()),
            *self.bpin_y_nombre(),
        ]

    def columnas(self):
        return COLUMNAS

    def construir(self):
        return construir(self.hojas, bpines=self.lista("bpin"), nombre=self.nombre(), entidad=self.entero("entidad"),
                         clasificacion=self.entero("clasificacion"))
