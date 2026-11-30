"""El modulo de convocatorias en el admin (30/11/2026).

Convocatorias y proyectos con listas propias (convocatorias.lista), como los proyectos de SIIFWEB y
regalias; los catalogos, con la lista de Unfold. Del proyecto, los beneficiarios, indicadores MGA
(metas del plan) y fuentes van en una pantalla propia con pestanas, como la programacion de SIIFWEB
y regalias (convocatorias.detalle); los comentarios, en una pestana del formulario. El acceso es por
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
from unfold.admin import ModelAdmin, StackedInline
from unfold.contrib.filters.admin import RelatedDropdownFilter
from unfold.decorators import action, display

from siifweb.admin import VariosFilter

from . import detalle
from .lista import ListaDeConvocatorias, ListaDeProyectosConvocatoria
from .models import (Aliado, ClasificacionAliado, ComentarioProyectoConvocatoria, Convocatoria, Pais, Participante,
                     ProyectoConvocatoria, Publico, Responsable, Segmento, TipoBeneficiario)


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
class ConvocatoriaAdmin(ListaDeConvocatorias, ModelAdmin):
    compressed_fields = True
    list_per_page = 25
    list_display = ("nombre", "fecha_apertura", "fecha_cierre", "monto", "n_proyectos")
    list_filter = (EstadoConvocatoria, ("dependencias", VariosFilter), ("segmentos", VariosFilter),
                   ("sectores", VariosFilter), ("paises", VariosFilter))
    list_filter_submit = True
    search_fields = ("nombre", "objetivo", "que_ofrece", "contacto")
    autocomplete_fields = ("dependencias", "aliados", "segmentos", "sectores", "paises", "quienes_pueden_participar",
                           "publico_priorizado")
    radio_fields = {"estado_monto": admin.HORIZONTAL}
    conditional_fields = {"monto": "estado_monto == 'ES'", "moneda": "estado_monto == 'ES'"}
    fieldsets = (
        ("Información general", {"fields": ("nombre", "objetivo", "contacto", "enlace_convocatoria",
                                            "enlace_del_actor")}),
        # Cada fecha en su renglon: el dia y la hora son dos casillas y dos por renglon se montaban sobre la etiqueta
        ("Fechas", {"fields": ("fecha_apertura", "fecha_cierre")}),
        ("Monto", {"fields": ("estado_monto", ("monto", "moneda"), "observaciones_monto")}),
        ("Clasificación", {"fields": ("dependencias", "aliados", "segmentos", "sectores", "paises")}),
        ("Detalles", {"fields": ("imagen", "que_ofrece", "quienes_pueden_participar", "publico_priorizado")}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(n_proyectos=Count("proyectos", distinct=True))

    @display(description="Proyectos", ordering="n_proyectos")
    def n_proyectos(self, obj):
        return obj.n_proyectos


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


class ComentarioInline(StackedInline):
    model = ComentarioProyectoConvocatoria
    tab = True
    extra = 0
    fields = ("texto", ("usuario", "fecha_creacion"))
    readonly_fields = ("usuario", "fecha_creacion")


@admin.register(ProyectoConvocatoria)
class ProyectoConvocatoriaAdmin(ListaDeProyectosConvocatoria, ModelAdmin):
    compressed_fields = True
    list_per_page = 25
    list_display = ("nombre", "bpin", "convocatoria", "fecha_postulacion")
    list_filter = (EtapaDelProyecto, ("convocatoria", RelatedDropdownFilter), ("dependencia", RelatedDropdownFilter),
                   ("responsable", RelatedDropdownFilter))
    list_filter_submit = True
    list_select_related = ("convocatoria", "dependencia", "responsable")
    search_fields = ("nombre", "bpin", "convocatoria__nombre")
    autocomplete_fields = ("convocatoria", "dependencia", "responsable", "municipios", "aliados")
    inlines = (ComentarioInline,)
    actions_detail = ("programacion",)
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
        datos = request.GET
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
        datos = request.GET
        panel = self._panel(request, datos)
        validos = {"beneficiarios": ("tipo",), "metas": ("vigencia", "meta"), "fuentes": ("vigencia", "fuente")}[panel]
        tipo = datos.get("tipo") if datos.get("tipo") in validos else validos[0]
        estado = detalle.estado_de(datos, panel)
        en = datos.get("en", "")
        en = int(en) if en.isdigit() and panel != "beneficiarios" and int(en) in estado else None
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

    def save_formset(self, request, form, formset, change):
        """Los comentarios nuevos quedan a nombre de quien los escribe."""
        if formset.model is ComentarioProyectoConvocatoria:
            for comentario in formset.save(commit=False):
                if comentario.pk is None:
                    comentario.usuario = request.user
                comentario.save()
            for borrado in formset.deleted_objects:
                borrado.delete()
            formset.save_m2m()
            return
        super().save_formset(request, form, formset, change)
