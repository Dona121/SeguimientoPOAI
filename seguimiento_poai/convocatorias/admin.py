"""El modulo de convocatorias en el admin (30/11/2026).

Convocatoria y proyecto tienen una Ficha (boton del detalle): lo diligenciado en el formulario en solo
lectura, como la ficha de ejecucion de SIIFWEB (convocatorias.ficha).

Convocatorias y proyectos con listas propias (convocatorias.lista), como los proyectos de SIIFWEB y
regalias; los catalogos, con la lista de Unfold. Del proyecto, los beneficiarios, indicadores MGA
(metas del plan) y fuentes van en una pantalla propia con pestanas, como la programacion de SIIFWEB
y regalias (convocatorias.detalle); los comentarios, en la pantalla de comentarios de regalias
(siifweb.comentarios_admin). El acceso es por
el rol Convocatorias (migracion 0002), que ve todo: la app original filtraba por las dependencias
del usuario.
"""
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from unfold.admin import ModelAdmin
from unfold.contrib.filters.admin import RelatedDropdownFilter
from unfold.decorators import action, display

from siifweb.comun import VariosFilter, datos_de_la_pestana
from siifweb.comentarios_admin import ComentariosDelProyectoMixin

from . import detalle
from . import ficha as fichas
from .lista import ListaDeConvocatorias, ListaDeProyectosConvocatoria
from .models import (Aliado, ClasificacionAliado, ComentarioConvocatoria, ComentarioProyectoConvocatoria, Convocatoria,
                     Pais, Participante, ProyectoConvocatoria, Publico, Responsable, Segmento, TipoBeneficiario)

# Los comentarios sin autor son los de la Matriz de Convocatorias SDP
SIN_AUTOR = "Importado de la matriz"


# ---------- Catalogos ----------

class CatalogoAdmin(ModelAdmin):
    compressed_fields = True
    list_display = ("nombre",)
    search_fields = ("nombre",)


for modelo in (Pais, Participante, Publico, Segmento, ClasificacionAliado, Responsable, TipoBeneficiario):
    admin.site.register(modelo, CatalogoAdmin)


@admin.register(Aliado)
class AliadoAdmin(CatalogoAdmin):
    list_display = ("nombre", "clasificacion")
    list_filter = (("clasificacion", RelatedDropdownFilter),)
    list_filter_submit = True
    list_select_related = ("clasificacion",)
    autocomplete_fields = ("clasificacion",)


# ---------- Convocatorias ----------

class ConvocantesFilter(VariosFilter):
    """Como VariosFilter, pero solo con los aliados que abren alguna convocatoria (no todos)."""

    def field_choices(self, field, request, model_admin):
        usados = model_admin.get_queryset(request).values_list(f"{self.field_path}__pk", flat=True)
        return field.get_choices(include_blank=False, limit_choices_to={"pk__in": usados},
                                 ordering=self.field_admin_ordering(field, request, model_admin))


class EstadoConvocatoria(admin.SimpleListFilter):
    """El estado sale de las fechas: no se guarda."""
    title = "estado"
    parameter_name = "estado"

    def lookups(self, request, model_admin):
        return [(e, e) for e in Convocatoria.ESTADOS]

    def queryset(self, request, queryset):
        ahora = timezone.now()
        con_fechas = Q(fecha_apertura__isnull=False, fecha_cierre__isnull=False)
        filtros = {
            Convocatoria.INCOMPLETA: ~con_fechas,
            Convocatoria.PROXIMA: con_fechas & Q(fecha_apertura__gt=ahora),
            Convocatoria.ABIERTA: con_fechas & Q(fecha_apertura__lte=ahora, fecha_cierre__gte=ahora),
            Convocatoria.CERRADA: con_fechas & Q(fecha_cierre__lt=ahora),
        }
        return queryset.filter(filtros[self.value()]) if self.value() in filtros else queryset


@admin.register(Convocatoria)
class ConvocatoriaAdmin(ListaDeConvocatorias, ComentariosDelProyectoMixin, ModelAdmin):
    compressed_fields = False
    list_per_page = 25
    list_display = ("nombre", "fecha_apertura", "fecha_cierre", "monto", "n_proyectos")
    list_filter = (EstadoConvocatoria, ("convocantes", ConvocantesFilter), ("dependencias", VariosFilter),
                   ("segmentos", VariosFilter), ("sectores", VariosFilter), ("paises", VariosFilter))
    list_filter_submit = True
    search_fields = ("nombre", "objetivo", "que_ofrece", "contacto", "convocantes__nombre")
    autocomplete_fields = ("convocantes", "dependencias", "aliados", "segmentos", "sectores", "paises", "quienes_pueden_participar",
                           "publico_priorizado")
    radio_fields = {"estado_monto": admin.HORIZONTAL}
    conditional_fields = {"monto": "estado_monto == 'ES'", "moneda": "estado_monto == 'ES'"}
    fieldsets = (
        ("Información general", {"fields": ("nombre", "convocantes", "objetivo", "contacto", "enlace_convocatoria",
                                            "enlace_del_actor")}),
        # Cada fecha en su renglon: el dia y la hora son dos casillas y dos por renglon se montaban sobre la etiqueta
        ("Fechas", {"fields": ("fecha_apertura", "fecha_cierre")}),
        ("Monto", {"fields": ("estado_monto", ("monto", "moneda"), "observaciones_monto")}),
        ("Clasificación", {"fields": ("dependencias", "aliados", "segmentos", "sectores", "paises")}),
        ("Detalles", {"fields": ("imagen", "que_ofrece", "quienes_pueden_participar", "publico_priorizado")}),
    )

    # Ficha y comentarios en su pantalla, como los del proyecto (30/11/2026)
    actions_detail = ("ficha", "comentarios")
    MODELO_COMENTARIOS = ComentarioConvocatoria
    CAMPO_DE_COMENTARIOS = "convocatoria"
    TEXTO_SIN_AUTOR = SIN_AUTOR
    TEXTO_VOLVER = "Volver a la convocatoria"

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(n_proyectos=Count("proyectos", distinct=True))

    @display(description="Proyectos", ordering="n_proyectos")
    def n_proyectos(self, obj):
        return obj.n_proyectos

    @action(description="Comentarios", url_path="comentarios", icon="chat", permissions=["ver_comentarios"])
    def comentarios(self, request, object_id):
        """Los comentarios de la convocatoria: solo su autor los modifica o borra, durante 5 dias."""
        return self.pagina_de_comentarios(request, object_id)

    @action(description="Ficha", url_path="ficha", icon="description", permissions=["view"])
    def ficha(self, request, object_id):
        """Lo diligenciado en el formulario, sus proyectos (el detalle de cada uno en una ventana) y sus
        comentarios, en solo lectura."""
        convocatoria = objeto_de_la_ficha(self, request, object_id)
        proyectos = self.admin_site._registry[ProyectoConvocatoria]
        ver = proyectos.ver_programacion(request)
        convocantes = ", ".join(a.nombre for a in convocatoria.convocantes.all())
        return pagina_de_la_ficha(self, request, convocatoria, {
            "tipo": "Convocatoria", "subtitulo": [(f"Convoca: {convocantes}", "")] if convocantes else [],
            "texto_volver": "Volver a la convocatoria", "ver": ver,
            **fichas.ficha_convocatoria(convocatoria, self.fieldsets, proyectos.fieldsets, ver)})


# ---------- Fichas ----------

def objeto_de_la_ficha(model_admin, request, object_id):
    """admin_view() solo pide estar autenticado como staff: el permiso de ver se revisa aqui."""
    if not model_admin.has_view_permission(request):
        raise PermissionDenied
    objeto = model_admin.get_object(request, str(object_id))
    if objeto is None:
        raise Http404("No hay un registro con ese id en esta lista.")
    return objeto


def pagina_de_la_ficha(model_admin, request, objeto, contexto):
    puede_comentarios = model_admin.has_ver_comentarios_permission(request)
    return TemplateResponse(request, "convocatorias/ficha.html", {
        **model_admin.admin_site.each_context(request), "title": f"Ficha - {objeto.nombre[:60]}",
        "opts": model_admin.model._meta, "objeto": objeto,
        "volver": reverse(f"admin:{model_admin.model._meta.app_label}_{model_admin.model._meta.model_name}_change",
                          args=(objeto.pk,)),
        "comentarios": fichas.comentarios(objeto, SIN_AUTOR) if puede_comentarios else None, **contexto})


# ---------- Proyectos ----------

class EtapaDelProyecto(admin.SimpleListFilter):
    """La etapa es el ultimo paso con fecha: no se guarda."""
    title = "etapa"
    parameter_name = "etapa"

    def lookups(self, request, model_admin):
        return [(e, e) for e in (ProyectoConvocatoria.SIN_POSTULAR,
                                 *(nombre for _, nombre in reversed(ProyectoConvocatoria.PASOS)))]

    def queryset(self, request, queryset):
        campos = [campo for campo, _ in ProyectoConvocatoria.PASOS]       # del ultimo paso al primero
        if self.value() == ProyectoConvocatoria.SIN_POSTULAR:
            return queryset.filter(**{f"{c}__isnull": True for c in campos})
        for i, (campo, nombre) in enumerate(ProyectoConvocatoria.PASOS):
            if self.value() == nombre:
                return queryset.filter(**{f"{campo}__isnull": False}, **{f"{c}__isnull": True for c in campos[:i]})
        return queryset


@admin.register(ProyectoConvocatoria)
class ProyectoConvocatoriaAdmin(ListaDeProyectosConvocatoria, ComentariosDelProyectoMixin, ModelAdmin):
    compressed_fields = False
    list_per_page = 25
    list_display = ("nombre", "bpin", "convocatoria", "fecha_postulacion")
    list_filter = (EtapaDelProyecto, ("convocatoria", RelatedDropdownFilter), ("dependencia", RelatedDropdownFilter),
                   ("responsable", RelatedDropdownFilter))
    list_filter_submit = True
    list_select_related = ("convocatoria", "dependencia", "responsable")
    search_fields = ("nombre", "bpin", "convocatoria__nombre")
    autocomplete_fields = ("convocatoria", "dependencia", "responsable", "municipios", "aliados")
    actions_detail = ("ficha", "programacion", "comentarios")
    MODELO_COMENTARIOS = ComentarioProyectoConvocatoria
    TEXTO_SIN_AUTOR = SIN_AUTOR
    fieldsets = (
        ("Información general", {"fields": ("nombre", "convocatoria", "bpin")}),
        ("Responsables", {"fields": (("dependencia", "responsable"),)}),
        ("Ubicación y aliados", {"fields": ("municipios", "aliados")}),
        ("Trazabilidad", {"fields": ("fecha_postulacion", "fecha_solicitud_subsanacion", "fecha_envio_subsanacion",
                                     "fecha_publicacion_resultados")}),
    )

    # -- Programacion: beneficiarios, indicadores MGA y fuentes en una pantalla con tres pestanas
    # (?panel=), a la que lleva el boton Programacion del detalle. Ver pide el permiso de ver de cada
    # modelo; editar, agregar, cambiar y borrar. Logica en convocatorias/detalle.py; la ventana de
    # agregar y los estilos son los de la programacion (por eso las URL se llaman pf_*).

    VISTAS = {"beneficiarios": detalle.vista_beneficiarios, "metas": detalle.vista_metas,
              "fuentes": detalle.vista_fuentes}
    GUARDAR = {"beneficiarios": detalle.guardar_beneficiarios, "metas": detalle.guardar_metas,
               "fuentes": detalle.guardar_fuentes}
    # Por tipo de la ventana de agregar: (titulo, texto del buscador); {en} es la vigencia
    VENTANAS = {"tipo": ("Agregar un tipo de beneficiario", "Buscar el tipo de beneficiario"),
                "vigencia": ("Agregar una vigencia", "Buscar el año"),
                "meta": ("Agregar una meta del plan a {en}", "Buscar por código de la meta, del indicador o por palabras"),
                "fuente": ("Agregar una fuente a {en}", "Buscar por código o nombre de la fuente")}

    def get_urls(self):
        info = (self.model._meta.app_label, self.model._meta.model_name)
        propias = [
            path("<int:pk>/detalle/matriz/", self.admin_site.admin_view(self.pf_matriz), name="%s_%s_pf_matriz" % info),
            path("<int:pk>/detalle/guardar/", self.admin_site.admin_view(self.pf_guardar),
                 name="%s_%s_pf_guardar" % info),
            path("<int:pk>/detalle/elegir/", self.admin_site.admin_view(self.pf_elegir), name="%s_%s_pf_elegir" % info),
        ]
        return propias + super().get_urls()

    def _paneles(self, request):
        """Las pestanas que el usuario puede ver: (clave, titulo)."""
        return [(clave, titulo) for clave, titulo, modelo in detalle.PANELES
                if request.user.has_perm(f"convocatorias.view_{modelo}")]

    def has_ver_detalle_permission(self, request, object_id=None):
        return bool(self._paneles(request))

    def ver_programacion(self, request):
        """{panel: si el usuario lo puede ver}, para la ficha."""
        return {clave: request.user.has_perm(f"convocatorias.view_{modelo}") for clave, _, modelo in detalle.PANELES}

    def _panel(self, request, datos, inicial=None):
        paneles = [clave for clave, _ in self._paneles(request)]
        if not paneles:
            raise PermissionDenied
        pedido = datos.get("panel") or inicial
        return pedido if pedido in paneles else paneles[0]

    def _editable(self, request, panel):
        modelo = {clave: modelo for clave, _, modelo in detalle.PANELES}[panel]
        return all(request.user.has_perm(f"convocatorias.{p}_{modelo}") for p in ("add", "change", "delete"))

    def _proyecto(self, request, object_id):
        if not self.has_ver_detalle_permission(request):
            raise PermissionDenied
        proyecto = self.get_object(request, str(object_id))
        if proyecto is None:
            raise Http404("No hay proyecto con ese id.")
        return proyecto

    def _contexto(self, request, proyecto, panel, mensaje="", estado=None, digitados=None, errores=None):
        return {"opts": self.model._meta, "proyecto": proyecto, "panel": panel,
                "titulo_panel": dict((c, t) for c, t, _ in detalle.PANELES)[panel],
                "m": self.VISTAS[panel](proyecto, estado, digitados, errores), "mensaje": mensaje,
                "editable": self._editable(request, panel), "plantilla_panel": f"convocatorias/_{panel}.html"}

    def _parcial(self, request, proyecto, panel, **kwargs):
        contexto = self._contexto(request, proyecto, panel, **kwargs)
        return HttpResponse(render_to_string(contexto["plantilla_panel"], contexto, request=request))

    def _pagina(self, request, object_id, inicial):
        proyecto = self._proyecto(request, object_id)
        panel = self._panel(request, request.GET, inicial)
        contexto = self._contexto(request, proyecto, panel)
        return TemplateResponse(request, "convocatorias/detalle_proyecto.html", {
            **self.admin_site.each_context(request), "title": f"{contexto['titulo_panel']} - {proyecto.nombre[:60]}",
            "paneles": self._paneles(request), **contexto})

    @action(description="Programación", url_path="programacion", icon="account_balance_wallet",
            permissions=["ver_detalle"])
    def programacion(self, request, object_id):
        """Beneficiarios, indicadores MGA y fuentes del proyecto, en pestanas."""
        return self._pagina(request, object_id, None)

    def pf_matriz(self, request, pk):
        """La pestana otra vez, sin guardar, con lo agregado o quitado y lo ya digitado."""
        proyecto = self._proyecto(request, pk)
        datos = datos_de_la_pestana(request)
        panel = self._panel(request, datos)
        estado = detalle.cambiar_estado(detalle.estado_de(datos, panel), datos, panel)
        return self._parcial(request, proyecto, panel, estado=estado, digitados=detalle.digitados_de(datos))

    def pf_guardar(self, request, pk):
        """Deja la pestana como se ve. Con un error en alguna casilla no guarda nada."""
        proyecto = self._proyecto(request, pk)
        if request.method != "POST":
            return HttpResponseBadRequest("Solo POST")
        panel = self._panel(request, request.POST)
        if not self._editable(request, panel):
            raise PermissionDenied
        estado = detalle.estado_de(request.POST, panel)
        digitados = detalle.digitados_de(request.POST)
        errores, mensaje = self.GUARDAR[panel](proyecto, estado, digitados)
        if errores:
            return self._parcial(request, proyecto, panel, estado=estado, digitados=digitados, errores=errores)
        return self._parcial(request, proyecto, panel, mensaje=mensaje, estado=estado)

    def pf_elegir(self, request, pk):
        """La ventana para agregar un tipo de beneficiario, una vigencia, o una meta o una fuente a
        una vigencia (en=). Con solo=resultados devuelve solo el listado."""
        proyecto = self._proyecto(request, pk)
        datos = datos_de_la_pestana(request)
        panel = self._panel(request, datos)
        validos = {"beneficiarios": ("tipo",), "metas": ("vigencia", "meta"), "fuentes": ("vigencia", "fuente")}[panel]
        tipo = datos.get("tipo") if datos.get("tipo") in validos else validos[0]
        estado = detalle.estado_de(datos, panel)
        en = datos.get("en", "")
        en = int(en) if en.isdecimal() and panel != "beneficiarios" and int(en) in estado else None
        if panel == "beneficiarios":
            presentes = estado
        elif tipo == "vigencia":
            presentes = list(estado)
        elif en is None:
            return HttpResponseBadRequest("Falta la vigencia")
        else:
            presentes = estado[en]
        texto = datos.get("q", "")
        titulo, placeholder = self.VENTANAS[tipo]
        enlace = None
        if tipo == "tipo" and request.user.has_perm("convocatorias.add_tipobeneficiario"):
            enlace = (reverse("admin:convocatorias_tipobeneficiario_add"), "Agregar tipo de beneficiario")
        contexto = {"opts": self.model._meta, "proyecto": proyecto, "tipo": tipo, "texto": texto, "en": en or "",
                    "entidad": "", "asignar": "", "accion": f"agregar_{tipo}", "titulo": titulo.format(en=en),
                    "placeholder": placeholder, "enlace_agregar": enlace,
                    **detalle.opciones(tipo, texto, presentes, datos.get("pagina", 1))}
        plantilla = "siifweb/_programacion_opciones.html" if datos.get("solo") == "resultados" \
            else "siifweb/_programacion_elegir.html"
        return HttpResponse(render_to_string(plantilla, contexto, request=request))

    @action(description="Comentarios", url_path="comentarios", icon="chat", permissions=["ver_comentarios"])
    def comentarios(self, request, object_id):
        """Los comentarios del proyecto: solo su autor los modifica o borra, durante 5 dias."""
        return self.pagina_de_comentarios(request, object_id)

    @action(description="Ficha", url_path="ficha", icon="description", permissions=["view"])
    def ficha(self, request, object_id):
        """Lo diligenciado en el formulario, la programacion y los comentarios, en solo lectura."""
        proyecto = objeto_de_la_ficha(self, request, object_id)
        ver = self.ver_programacion(request)
        url_convocatoria = reverse("admin:convocatorias_convocatoria_ficha", args=(proyecto.convocatoria_id,))
        return pagina_de_la_ficha(self, request, proyecto, {
            "tipo": "Proyecto de convocatoria",
            "subtitulo": [(f"Convocatoria: {proyecto.convocatoria.nombre}", url_convocatoria)],
            "texto_volver": "Volver al proyecto", "ver": ver, **fichas.ficha_proyecto(proyecto, self.fieldsets, ver)})
