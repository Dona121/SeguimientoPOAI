"""El modulo de convocatorias en el admin (30/11/2026).

Convocatorias y proyectos con listas propias (convocatorias.lista), como los proyectos de SIIFWEB y
regalias; los catalogos, con la lista de Unfold. El proyecto lleva en pestanas sus beneficiarios,
indicadores MGA (metas del plan), fuentes y comentarios. El acceso es por el rol Convocatorias
(migracion 0002), que ve todo: la app original filtraba por las dependencias del usuario.
"""
from django.contrib import admin
from django.db.models import Count, Q
from django.utils import timezone
from unfold.admin import ModelAdmin, StackedInline, TabularInline
from unfold.contrib.filters.admin import RelatedDropdownFilter
from unfold.decorators import display

from siifweb.admin import VariosFilter

from .lista import ListaDeConvocatorias, ListaDeProyectosConvocatoria
from .models import (Aliado, BeneficiarioProyecto, ClasificacionAliado, ComentarioProyectoConvocatoria, Convocatoria,
                     FuenteProyectoConvocatoria, MetaProyectoConvocatoria, Pais, Participante, ProyectoConvocatoria,
                     Publico, Responsable, Segmento, TipoBeneficiario)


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


class BeneficiarioInline(TabularInline):
    model = BeneficiarioProyecto
    tab = True
    extra = 0
    fields = ("tipo", "numero")
    autocomplete_fields = ("tipo",)


class MetaInline(TabularInline):
    model = MetaProyectoConvocatoria
    tab = True
    extra = 0
    fields = ("vigencia", "meta", "valor")
    autocomplete_fields = ("meta",)


class FuenteInline(TabularInline):
    model = FuenteProyectoConvocatoria
    tab = True
    extra = 0
    fields = ("vigencia", "fuente", "valor_comprometido", "valor_pagado", "moneda")
    autocomplete_fields = ("fuente",)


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
    inlines = (BeneficiarioInline, MetaInline, FuenteInline, ComentarioInline)
    fieldsets = (
        ("Información general", {"fields": ("nombre", "convocatoria", "bpin")}),
        ("Responsables", {"fields": (("dependencia", "responsable"),)}),
        ("Ubicación y aliados", {"fields": ("municipios", "aliados")}),
        ("Trazabilidad", {"fields": ("fecha_postulacion", "fecha_solicitud_subsanacion", "fecha_envio_subsanacion",
                                     "fecha_publicacion_resultados")}),
    )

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
