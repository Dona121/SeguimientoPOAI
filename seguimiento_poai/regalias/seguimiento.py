"""La pantalla Seguimiento fisico del proyecto de regalias (1/12/2026): cada mes, el avance de los
indicadores frente a su meta de la programacion fisica, con sus evidencias. Se abre con el boton del
formulario del proyecto o con el icono de la lista. Plantilla: regalias/seguimiento_fisico.html.

- Un seguimiento por proyecto, vigencia y mes (restriccion seguimiento_fisico_regalias_por_mes): el
  formulario lo avisa antes de llegar a la base.
- El avance va por indicador, en su unidad y acumulado en la vigencia (decision del usuario, 1/12/2026),
  y se compara directo con la meta. Una casilla por indicador programado en la vigencia; no todos se
  reportan cada mes (decision del usuario, 1/12/2026), pero va al menos uno. Solo se reporta en
  vigencias con programacion fisica, hasta la del año en curso. La vigencia no se cambia despues: con
  ella cambian los indicadores.
- Como las observaciones: solo quien reporto el seguimiento lo modifica (mes, avances, evidencias o
  borrarlo), y solo durante los dias de PlazoModificacion (5 por defecto) desde que lo creo.
- Una evidencia no se carga dos veces en el proyecto: ni con el mismo nombre de archivo (sin importar
  mayusculas) ni con el mismo contenido (hash SHA-256), tampoco dos veces en el mismo envio.
- Un seguimiento con evidencias no se borra: primero se borran sus evidencias. Al borrar una
  evidencia se borra tambien su archivo del almacenamiento.

Permisos: ver, agregar, cambiar y borrar el seguimiento, y agregar y borrar evidencias, cada uno el suyo,
ademas del autor y el plazo.
"""
import logging
from pathlib import PurePath

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.utils import timezone

from siifweb.admin import hash_archivo
from siifweb.lista_propia import cantidad

from .models import (AvanceIndicadorRegalias, EvidenciaSeguimientoRegalias, Mes, PlazoModificacion,
                     ProgramacionFisicaRegalias, SeguimientoFisicoRegalias)

log = logging.getLogger(__name__)


def permiso(modelo, accion):
    return f"regalias.{accion}_{modelo._meta.model_name}"


def metas_del_proyecto(proyecto):
    """{vigencia: [(indicador, meta)]} de la programacion fisica, de la vigencia mas reciente a la mas
    antigua y por codigo del indicador. Solo hasta el año en curso: no se reporta lo que no ha llegado."""
    metas = {}
    for f in (ProgramacionFisicaRegalias.objects.filter(proyecto=proyecto, vigencia__lte=timezone.localdate().year)
              .select_related("indicador__unidad_medida").order_by("-vigencia", "indicador__codigo")):
        metas.setdefault(f.vigencia, []).append((f.indicador, f.valor))
    return metas


class SeguimientoForm(forms.ModelForm):
    """Vigencia y mes de un seguimiento, y el avance de cada indicador programado en la vigencia. Al
    agregar, un bloque de indicadores por vigencia (la plantilla muestra el de la elegida); al cambiar,
    la vigencia queda fija. Los avances, con punto decimal y sin miles, como el resto del sistema."""

    class Meta:
        model = SeguimientoFisicoRegalias
        fields = ("vigencia", "mes")

    def __init__(self, *args, proyecto, metas, **kwargs):
        super().__init__(*args, **kwargs)
        self.proyecto = proyecto
        self.instance.proyecto = proyecto
        actuales = {}
        if self.instance.pk is None:
            self.fields["vigencia"].choices = [("", "---------")] + [(v, v) for v in metas]
            self.metas = metas
        else:
            del self.fields["vigencia"]
            self.metas = {self.instance.vigencia: metas.get(self.instance.vigencia, [])}
            actuales = {a.indicador_id: a.avance_fisico for a in self.instance.avances.all()}
        for vigencia, filas in self.metas.items():
            for indicador, _meta in filas:
                nombre = self.nombre_del_avance(vigencia, indicador)
                self.fields[nombre] = forms.DecimalField(
                    max_digits=20, decimal_places=5, min_value=0, required=False, label=f"Avance {indicador.codigo}",
                    widget=forms.TextInput(attrs={"inputmode": "decimal"}))
                if indicador.pk in actuales:
                    self.initial[nombre] = f"{actuales[indicador.pk].normalize():f}"

    @staticmethod
    def nombre_del_avance(vigencia, indicador):
        return f"avance_{vigencia}_{indicador.pk}"

    def vigencia_elegida(self):
        if self.instance.pk:
            return self.instance.vigencia
        if hasattr(self, "cleaned_data"):
            return self.cleaned_data.get("vigencia")
        return None

    def bloques(self):
        """[(vigencia, visible, [(indicador, meta, casilla)])] para la plantilla. Al agregar, solo se ve
        el bloque de la vigencia elegida."""
        elegida = str(self["vigencia"].value() or "") if "vigencia" in self.fields else str(self.instance.vigencia)
        return [(vigencia, str(vigencia) == elegida,
                 [(indicador, cantidad(meta), self[self.nombre_del_avance(vigencia, indicador)])
                  for indicador, meta in filas])
                for vigencia, filas in self.metas.items()]

    def clean(self):
        datos = super().clean()
        vigencia, mes = self.vigencia_elegida(), datos.get("mes")
        # La restriccion lleva el proyecto, que no esta en el formulario: Django no la revisa
        if vigencia and mes and (SeguimientoFisicoRegalias.objects.filter(proyecto=self.proyecto, vigencia=vigencia,
                                                                          mes=mes)
                                 .exclude(pk=self.instance.pk).exists()):
            raise forms.ValidationError(f"Ya hay un seguimiento de {Mes(mes).label} {vigencia} en este proyecto.")
        # No todos los indicadores se reportan cada mes, pero va al menos uno (o uno que ya tenia y ya no
        # esta programado)
        nombres = [self.nombre_del_avance(vigencia, i) for i, _meta in self.metas.get(vigencia, [])]
        programados = {i.pk for i, _meta in self.metas.get(vigencia, [])}
        otros = self.instance.pk and self.instance.avances.exclude(indicador_id__in=programados).exists()
        if vigencia and not otros and not any(n in self.errors for n in nombres) and all(
                datos.get(n) is None for n in nombres):
            raise forms.ValidationError("Escriba el avance de al menos un indicador.")
        return datos

    def guardar_avances(self):
        """El avance de cada indicador de la vigencia: el que queda vacio no se reporto este mes (si
        tenia, se quita). Los de indicadores que ya no estan programados se dejan como estan: se siguen
        viendo, sin meta."""
        vigencia = self.instance.vigencia
        for indicador, _meta in self.metas.get(vigencia, []):
            avance = self.cleaned_data[self.nombre_del_avance(vigencia, indicador)]
            if avance is None:
                AvanceIndicadorRegalias.objects.filter(seguimiento=self.instance, indicador=indicador).delete()
            else:
                AvanceIndicadorRegalias.objects.update_or_create(
                    seguimiento=self.instance, indicador=indicador, defaults={"avance_fisico": avance})


class EvidenciaForm(forms.ModelForm):
    class Meta:
        model = EvidenciaSeguimientoRegalias
        fields = ("descripcion", "evidencia")
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, proyecto, **kwargs):
        super().__init__(*args, **kwargs)
        self.proyecto = proyecto

    def clean_evidencia(self):
        """Ni el mismo contenido ni el mismo nombre de un archivo que ya este en el proyecto."""
        archivo = self.cleaned_data.get("evidencia")
        if archivo and hasattr(archivo, "chunks"):
            nombre = PurePath(archivo.name).name
            digest = hash_archivo(archivo)
            del_proyecto = (EvidenciaSeguimientoRegalias.objects.filter(seguimiento__proyecto=self.proyecto)
                            .select_related("seguimiento"))
            previa = del_proyecto.filter(hash=digest).first()
            if previa:
                raise forms.ValidationError(f"Este archivo ya está cargado en {previa.seguimiento.periodo}, "
                                            f"como {previa.nombre_archivo}.")
            previa = del_proyecto.filter(nombre_archivo__iexact=nombre).first()
            if previa:
                raise forms.ValidationError(f"Ya hay una evidencia llamada {previa.nombre_archivo} en "
                                            f"{previa.seguimiento.periodo}.")
            self.instance.nombre_archivo, self.instance.hash = nombre, digest
        return archivo


class BaseEvidencias(forms.BaseModelFormSet):
    def clean(self):
        """El mismo archivo o el mismo nombre dos veces en el mismo envio."""
        super().clean()
        hashes, nombres = set(), set()
        for form in self.forms:
            if not form.has_changed() or form.errors or not form.instance.hash:
                continue
            nombre = form.instance.nombre_archivo
            if form.instance.hash in hashes:
                form.add_error("evidencia", "Este archivo va dos veces en el formulario.")
            elif nombre.lower() in nombres:
                form.add_error("evidencia", f"Hay dos evidencias llamadas {nombre} en el formulario.")
            hashes.add(form.instance.hash)
            nombres.add(nombre.lower())

    def guardar(self, seguimiento, usuario):
        """Las evidencias diligenciadas, en el seguimiento. Devuelve cuantas."""
        nuevas = self.save(commit=False)
        for evidencia in nuevas:
            evidencia.seguimiento, evidencia.usuario = seguimiento, usuario
            evidencia.save()
        return len(nuevas)


EvidenciasFormSet = forms.modelformset_factory(EvidenciaSeguimientoRegalias, form=EvidenciaForm,
                                               formset=BaseEvidencias, extra=1)


def evidencias_formset(proyecto, prefijo, request=None):
    datos = (request.POST, request.FILES) if request else ()
    return EvidenciasFormSet(*datos, queryset=EvidenciaSeguimientoRegalias.objects.none(), prefix=prefijo,
                             form_kwargs={"proyecto": proyecto})


def _borrar_archivo(almacenamiento, nombre):
    try:
        almacenamiento.delete(nombre)
    except Exception:   # el registro ya se borro: el archivo que quede no estorba
        log.exception("No se pudo borrar la evidencia %s del almacenamiento", nombre)


def _avances_del_seguimiento(seguimiento, meta_de):
    """[(indicador, avance, meta, porcentaje)] ya escritos; meta y porcentaje vacios si el indicador ya
    no esta programado en la vigencia."""
    filas = []
    for a in seguimiento.avances.all():
        meta = meta_de.get((seguimiento.vigencia, a.indicador_id))
        porcentaje = cantidad(a.avance_fisico * 100 / meta) if meta else ""
        filas.append((a.indicador, cantidad(a.avance_fisico), cantidad(meta) if meta is not None else "", porcentaje))
    return filas


class SeguimientoFisicoMixin:
    """La accion del detalle llama a pagina_de_seguimiento; el admin pone el permiso ver_seguimiento."""

    def has_ver_seguimiento_permission(self, request, object_id=None):
        return request.user.has_perm(permiso(SeguimientoFisicoRegalias, "view"))

    def pagina_de_seguimiento(self, request, object_id):
        if not self.has_ver_seguimiento_permission(request):
            raise PermissionDenied
        proyecto = self.get_object(request, str(object_id))
        if proyecto is None:
            raise Http404("No hay proyecto con ese id en esta lista.")
        usuario = request.user
        puede = {
            "agregar": usuario.has_perm(permiso(SeguimientoFisicoRegalias, "add")),
            "cambiar": usuario.has_perm(permiso(SeguimientoFisicoRegalias, "change")),
            "borrar": usuario.has_perm(permiso(SeguimientoFisicoRegalias, "delete")),
            "evidencias": usuario.has_perm(permiso(EvidenciaSeguimientoRegalias, "add")),
            "borrar_evidencia": usuario.has_perm(permiso(EvidenciaSeguimientoRegalias, "delete")),
        }
        metas = metas_del_proyecto(proyecto)
        dias = PlazoModificacion.dias_de(PlazoModificacion.Reporte.SEGUIMIENTO_FISICO)
        ahora = timezone.now()
        # Sin programacion fisica no hay metas contra que reportar: no se ofrece agregar
        nuevo = SeguimientoForm(proyecto=proyecto, metas=metas, prefix="nuevo") if puede["agregar"] and metas else None
        nuevas = evidencias_formset(proyecto, "nuevo-ev") if nuevo and puede["evidencias"] else None
        # Los formularios de un seguimiento con errores, para volver a abrir su ventana con ellos
        abierto, con_errores = None, {}
        if request.method == "POST":
            accion = request.POST.get("accion", "")
            if accion not in puede or not puede[accion]:
                raise PermissionDenied
            if accion == "agregar":
                nuevo = SeguimientoForm(request.POST, proyecto=proyecto, metas=metas, prefix="nuevo")
                nuevas = evidencias_formset(proyecto, "nuevo-ev", request) if puede["evidencias"] else None
                if nuevo.is_valid() & (nuevas is None or nuevas.is_valid()):
                    with transaction.atomic():
                        seguimiento = nuevo.save(commit=False)
                        seguimiento.usuario = usuario
                        seguimiento.save()
                        nuevo.guardar_avances()
                        n = nuevas.guardar(seguimiento, usuario) if nuevas else 0
                    con = f" con {n} evidencia{'s' if n != 1 else ''}" if n else ""
                    self.message_user(request, f"Seguimiento de {seguimiento.periodo} agregado{con}.", messages.SUCCESS)
                    return HttpResponseRedirect(request.path)
            elif accion == "borrar_evidencia":
                evidencia = (EvidenciaSeguimientoRegalias.objects.filter(seguimiento__proyecto=proyecto,
                                                                         pk=request.POST.get("id") or 0)
                             .select_related("seguimiento").first())
                if evidencia is None:
                    raise Http404("Esa evidencia ya no existe.")
                if not self._se_puede_modificar(request, evidencia.seguimiento, dias, ahora):
                    return HttpResponseRedirect(request.path)
                almacenamiento, nombre = evidencia.evidencia.storage, evidencia.evidencia.name
                evidencia.delete()
                transaction.on_commit(lambda: _borrar_archivo(almacenamiento, nombre))
                self.message_user(request, f"Evidencia {evidencia.nombre_archivo} borrada de "
                                           f"{evidencia.seguimiento.periodo}.", messages.SUCCESS)
                return HttpResponseRedirect(request.path)
            else:
                seguimiento = proyecto.seguimientos_fisicos.filter(pk=request.POST.get("id") or 0).first()
                if seguimiento is None:
                    raise Http404("Ese seguimiento ya no existe.")
                if not self._se_puede_modificar(request, seguimiento, dias, ahora):
                    return HttpResponseRedirect(request.path)
                if accion == "borrar":
                    if seguimiento.evidencias.exists():
                        self.message_user(request, f"El seguimiento de {seguimiento.periodo} tiene evidencias: "
                                                   f"bórrelas antes de borrarlo.", messages.ERROR)
                    else:
                        seguimiento.delete()
                        self.message_user(request, f"Seguimiento de {seguimiento.periodo} borrado.", messages.SUCCESS)
                    return HttpResponseRedirect(request.path)
                if accion == "cambiar":
                    form = SeguimientoForm(request.POST, instance=seguimiento, proyecto=proyecto, metas=metas,
                                           prefix=f"s{seguimiento.pk}")
                    if form.is_valid():
                        with transaction.atomic():
                            form.save()
                            form.guardar_avances()
                        self.message_user(request, f"Seguimiento de {seguimiento.periodo} guardado.", messages.SUCCESS)
                        return HttpResponseRedirect(request.path)
                    con_errores[seguimiento.pk] = {"form": form}
                else:   # evidencias
                    formset = evidencias_formset(proyecto, f"ev{seguimiento.pk}", request)
                    if formset.is_valid():
                        n = formset.guardar(seguimiento, usuario)
                        if n:
                            plural = "s" if n != 1 else ""
                            self.message_user(request, f"{n} evidencia{plural} cargada{plural} en "
                                                       f"{seguimiento.periodo}.", messages.SUCCESS)
                            return HttpResponseRedirect(request.path)
                        formset = evidencias_formset(proyecto, f"ev{seguimiento.pk}")
                        self.message_user(request, "Elija al menos un archivo con su descripción.", messages.ERROR)
                    con_errores[seguimiento.pk] = {"formset": formset}
                abierto = seguimiento.pk
        meta_de = {(v, indicador.pk): meta for v, filas in metas.items() for indicador, meta in filas}
        seguimientos = list(proyecto.seguimientos_fisicos.select_related("usuario")
                            .prefetch_related("avances__indicador__unidad_medida", "evidencias__usuario")
                            .order_by("-vigencia", "-mes"))
        for s in seguimientos:
            s.filas_avance = _avances_del_seguimiento(s, meta_de)
            s.lista_evidencias = list(s.evidencias.all())
            # Solo su autor, dentro del plazo, ve los formularios para modificarlo
            s.hasta = s.modificable_hasta(dias)
            s.mio = s.es_de(usuario)
            s.modificable = s.mio and ahora <= s.hasta
            errores = con_errores.get(s.pk, {})
            s.form = errores.get("form") or (SeguimientoForm(instance=s, proyecto=proyecto, metas=metas,
                                                             prefix=f"s{s.pk}")
                                             if puede["cambiar"] and s.modificable else None)
            s.formset = errores.get("formset") or (evidencias_formset(proyecto, f"ev{s.pk}")
                                                   if puede["evidencias"] and s.modificable else None)
        return TemplateResponse(request, "regalias/seguimiento_fisico.html", {
            **self.admin_site.each_context(request), "title": f"Seguimiento físico {proyecto.bpin}",
            "opts": self.model._meta, "proyecto": proyecto, "seguimientos": seguimientos, "puede": puede,
            "nuevo": nuevo, "nuevas": nuevas, "abierto": abierto, "sin_metas": puede["agregar"] and not metas,
            "dias": dias})

    def _se_puede_modificar(self, request, seguimiento, dias, ahora):
        """Como las observaciones: su autor y dentro del plazo. Si no, avisa."""
        if not seguimiento.es_de(request.user):
            self.message_user(request, "Solo quien reportó el seguimiento lo puede modificar.", messages.ERROR)
            return False
        if ahora > seguimiento.modificable_hasta(dias):
            self.message_user(request, f"Pasados {dias} día{'s' if dias != 1 else ''} un seguimiento ya no se "
                                       f"puede modificar.", messages.ERROR)
            return False
        return True
