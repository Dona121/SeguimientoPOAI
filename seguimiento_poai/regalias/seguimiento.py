"""La pantalla Seguimiento fisico del proyecto de regalias (1/12/2026): el avance de los indicadores
frente a su meta de la programacion fisica, con sus evidencias. Se abre con el boton del formulario del
proyecto o con el icono de la lista. Plantilla: regalias/seguimiento_fisico.html.

- Cada seguimiento tiene la vigencia y el mes del reporte, y la vigencia programada sobre la que se
  reporta (decision del usuario, 1/12/2026: un indicador puede programarse en varias vigencias). La del
  reporte va hasta la del año en curso; la programada es una de la programacion fisica del proyecto.
- El formulario muestra todos los indicadores del listado del proyecto, cada uno con la meta de cada vigencia
  en que esta programado ("Meta 2025: 4 - Meta 2026: 6"), y el avance se escribe en el que se reporta (pedido
  del usuario, 7/12/2026: antes mostraba solo los de la vigencia programada elegida, y un avance cuyo
  indicador dejaba de estar programado en ella no se veia ni se podia corregir). Un indicador sin meta en la
  vigencia programada elegida (no programado en ella, o sin vigencias) no recibe avance: al guardar sale un
  mensaje, en negro y en negrilla. El avance que ya estaba guardado y quedo sin meta (se quito la programacion
  despues) se ve en su casilla con un aviso, para revisarlo: se conserva si no se cambia, y se puede vaciar.
  Cambiar la vigencia programada ya no borra avances: los que no tienen meta en la nueva dan el mismo mensaje.
- Un indicador tiene un solo avance por proyecto, vigencia del reporte, mes y vigencia programada
  (decision del usuario, 1/12/2026): en el mismo mes se reporta dos veces solo sobre vigencias
  programadas distintas. Se revisa al validar y otra vez al guardar con el proyecto bloqueado, para
  que dos guardados a la vez no dejen dos avances (revision de codigo, 5/12/2026).
- El avance va en la unidad del indicador y es acumulado (decision del usuario, 1/12/2026): se compara
  con la meta de la vigencia programada. No todos los indicadores se reportan cada vez, pero va al
  menos uno.
- Como las observaciones: solo quien reporto el seguimiento lo modifica (vigencias, mes, avances,
  evidencias o borrarlo), y solo durante los dias de PlazoModificacion (5 por defecto) desde que lo creo.
- Las evidencias se pueden repetir, por nombre o por contenido (decision del usuario, 1/12/2026: al
  principio no se dejaba). Con el mismo nombre en la misma carpeta, el almacenamiento le agrega un
  sufijo al archivo (AWS_S3_FILE_OVERWRITE = False): ninguno reemplaza a otro.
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

from siifweb.comun import entero_o_none, hash_archivo
from siifweb.lista_propia import cantidad

from .models import (AvanceIndicadorRegalias, EvidenciaSeguimientoRegalias, Mes, PlazoModificacion,
                     ProgramacionFisicaRegalias, ProgramacionIndicadorRegalias, SeguimientoFisicoRegalias)

log = logging.getLogger(__name__)


def permiso(modelo, accion):
    return f"regalias.{accion}_{modelo._meta.model_name}"


def codigo_con_meta_pdd(programado):
    """ "MT047 - 2402114": el codigo del indicador con el de su meta PDD adelante, en las columnas Indicadores y
    programacion y Último avance reportado de la lista (pedido del usuario, 7/12/2026). Con varias metas
    (10/12/2026), "MT047, MT050 - 2402114". Sin meta, solo el del indicador. Con select_related del indicador y
    prefetch_related de metas_pdd."""
    metas = ", ".join(c for c in programado.codigos_meta_pdd() if c)
    return f"{metas} - {programado.indicador.codigo}" if metas else programado.indicador.codigo


def ultimo_avance_por_vigencia(proyectos):
    """La columna Último avance reportado de la lista de proyectos (pedido del usuario, 1/12/2026): por
    proyecto, cada indicador con una linea por vigencia del reporte y el avance del ultimo mes reportado
    en ella. Si ese mes tiene avances sobre varias vigencias programadas, una linea por cada una, con la
    programada. {proyecto_id: [(codigo, nombre, unidad, [(vigencia, avance ya escrito)])]}, en el formato
    de siifweb/lista/_programacion.html, por codigo del indicador y de la vigencia mas antigua a la mas
    reciente. El codigo lleva adelante el de la meta PDD (7/12/2026)."""
    ultimos = {}   # {(proyecto, indicador programado): {vigencia: (mes, [(programada, avance)])}}
    for a in (AvanceIndicadorRegalias.objects.filter(seguimiento__proyecto_id__in=proyectos)
              .select_related("indicador_programado__indicador__unidad_medida", "seguimiento")
              .prefetch_related("indicador_programado__metas_pdd")
              .order_by("indicador_programado__indicador__codigo", "seguimiento__vigencia", "seguimiento__mes",
                        "seguimiento__vigencia_programada")):
        s = a.seguimiento
        por_vigencia = ultimos.setdefault((s.proyecto_id, a.indicador_programado), {})
        mes, avances = por_vigencia.get(s.vigencia, (0, []))
        if s.mes > mes:
            por_vigencia[s.vigencia] = (s.mes, [(s.vigencia_programada, a.avance_fisico)])
        elif s.mes == mes:   # el mismo mes, sobre otra vigencia programada
            avances.append((s.vigencia_programada, a.avance_fisico))
    lista = {}
    for (proyecto, programado), por_vigencia in ultimos.items():
        lineas = []
        for vigencia, (_mes, avances) in por_vigencia.items():
            for programada, avance in avances:
                etiqueta = f"{vigencia} (programada {programada})" if len(avances) > 1 else vigencia
                lineas.append((etiqueta, cantidad(avance, decimales=None)))   # sin redondear (6/12/2026)
        indicador = programado.indicador
        lista.setdefault(proyecto, []).append((codigo_con_meta_pdd(programado), indicador.nombre,
                                               indicador.unidad_medida, lineas))
    return lista


def metas_del_proyecto(proyecto):
    """[(indicador programado, {vigencia: meta})]: todo el listado de indicadores del proyecto, por codigo, con la
    meta de cada vigencia programada ({} si no tiene). El avance se guarda contra el indicador programado
    (7/12/2026). Las vigencias en cero tambien: se les puede reportar avance (en PIIP hay un proyecto con 0
    programado en una vigencia y ejecucion reportada en ella; usuario, 5/12/2026)."""
    return [(p, {f.vigencia: f.valor for f in p.vigencias.all()})
            for p in (proyecto.indicadores_programados.select_related("indicador__unidad_medida")
                      .prefetch_related("vigencias").order_by("indicador__codigo"))]


def vigencias_programadas(metas):
    """Las vigencias con programacion fisica, de la mas reciente a la mas antigua."""
    return sorted({v for _programado, del_indicador in metas for v in del_indicador}, reverse=True)


def sin_meta(vigencia):
    return f"No tiene meta en {vigencia}: elija otra vigencia programada o prográmelo en la pestaña Física."


class SeguimientoForm(forms.ModelForm):
    """Vigencia y mes del reporte, vigencia programada y el avance de cada indicador del listado del proyecto
    (todos, con sus metas por vigencia; 7/12/2026). Los avances, con punto decimal y sin miles, como el resto
    del sistema."""

    class Meta:
        model = SeguimientoFisicoRegalias
        fields = ("vigencia", "mes", "vigencia_programada")

    def __init__(self, *args, proyecto, metas, **kwargs):
        super().__init__(*args, **kwargs)
        self.proyecto = proyecto
        self.instance.proyecto = proyecto
        self.metas = metas
        self.programada_antes = self.instance.vigencia_programada if self.instance.pk else None
        self.sin_meta = {}      # {casilla: mensaje} de los avances escritos en un indicador sin meta
        # Las del reporte, la mas reciente primero y hasta el año en curso: listado_vigencias llega a once
        # años mas (desde el 2/12/2026 es una sola para todo el sistema), pero no se reporta lo que no ha
        # pasado. Las programadas, solo las de la programacion fisica
        hoy = timezone.localdate().year
        self.fields["vigencia"].choices = [("", "---------")] + sorted(
            (c for c in self.fields["vigencia"].choices if c[0] != "" and c[0] <= hoy), reverse=True)
        # La del seguimiento sigue en la lista aunque ya no tenga programacion
        programadas = sorted({*vigencias_programadas(metas), *([self.programada_antes] if self.programada_antes else [])},
                             reverse=True)
        self.fields["vigencia_programada"].choices = [("", "---------")] + [(v, v) for v in programadas]
        self.guardados = ({a.indicador_programado_id: a.avance_fisico for a in self.instance.avances.all()}
                          if self.instance.pk else {})
        for programado, _metas in metas:
            nombre = self.nombre_del_avance(programado)
            self.fields[nombre] = forms.DecimalField(
                max_digits=20, decimal_places=5, min_value=0, required=False,
                label=f"Avance {programado.indicador.codigo}",
                widget=forms.TextInput(attrs={"inputmode": "decimal"}))
            if programado.pk in self.guardados:
                self.initial[nombre] = f"{self.guardados[programado.pk].normalize():f}"

    @staticmethod
    def nombre_del_avance(programado):
        """Con el id del indicador del catalogo, que no se repite en el listado del proyecto. Hasta el 7/12/2026
        llevaba tambien la vigencia programada (avance_<vigencia>_<id>): habia una casilla por vigencia."""
        return f"avance_{programado.indicador_id}"

    @staticmethod
    def texto_de_metas(indicador, metas):
        """ "Meta 2025: 4 Kilómetros - Meta 2026: 6 Kilómetros", de la vigencia mas antigua a la mas reciente y
        con todos los decimales, sin redondear (6/12/2026)."""
        unidad = f" {indicador.unidad_medida}" if indicador.unidad_medida_id else ""
        return " - ".join(f"Meta {v}: {cantidad(meta, decimales=None)}{unidad}"
                          for v, meta in sorted(metas.items())) or "Sin vigencias programadas"

    def indicadores(self):
        """Para la plantilla, una fila por indicador del listado: el indicador, sus metas, la casilla, sus errores
        (en rojo) y el aviso de meta (en negro y en negrilla): el mensaje de un avance escrito sin meta en la
        vigencia programada, o que el avance guardado quedo sin meta y hay que revisarlo."""
        filas = []
        for programado, metas in self.metas:
            nombre = self.nombre_del_avance(programado)
            casilla = self[nombre]
            aviso = self.sin_meta.get(nombre, "")
            if not aviso and programado.pk in self.guardados and self.programada_antes not in metas:
                aviso = f"Sin meta en {self.programada_antes}: revise este avance."
            filas.append({"indicador": programado.indicador, "metas": self.texto_de_metas(programado.indicador, metas),
                          "casilla": casilla, "errores": [e for e in casilla.errors if e != self.sin_meta.get(nombre)],
                          "aviso": aviso})
        return filas

    def _avances(self, datos):
        """[(indicador programado, sus metas, nombre de la casilla, avance)] de todo el listado."""
        return [(programado, metas, self.nombre_del_avance(programado), datos.get(self.nombre_del_avance(programado)))
                for programado, metas in self.metas]

    def _se_conserva(self, programado_id, programada, avance):
        """El avance ya guardado que quedo sin meta (se quito la programacion despues) se conserva mientras no se
        cambie ni el avance ni la vigencia programada: queda para revisarlo."""
        return (bool(self.instance.pk) and programada == self.programada_antes
                and self.guardados.get(programado_id) == avance)

    def _sin_meta(self, nombre, programada):
        self.sin_meta[nombre] = sin_meta(programada)
        self.add_error(nombre, self.sin_meta[nombre])

    def clean(self):
        datos = super().clean()
        programada = datos.get("vigencia_programada")
        # No se reporta un mes que no ha llegado: en el año en curso, hasta el mes en curso. Un mes futuro
        # quedaba como el ultimo avance reportado y tapaba los reales (revision de codigo, 5/12/2026)
        hoy = timezone.localdate()
        if datos.get("vigencia") == hoy.year and (datos.get("mes") or 0) > hoy.month:
            self.add_error("mes", f"En {hoy.year} el reporte va hasta {Mes(hoy.month).label}.")
        if not programada:
            return datos
        avances = self._avances(datos)
        # Un indicador sin meta en la vigencia programada no recibe avance (7/12/2026)
        for programado, metas, nombre, avance in avances:
            if avance is not None and programada not in metas and not self._se_conserva(programado.pk, programada,
                                                                                          avance):
                self._sin_meta(nombre, programada)
        self.revisar_repetidos()
        # No todos los indicadores se reportan cada vez, pero va al menos uno
        if not any(n in self.errors for _p, _m, n, _a in avances) and all(a is None for _p, _m, _n, a in avances):
            raise forms.ValidationError("Escriba el avance de al menos un indicador.")
        return datos

    def revisar_repetidos(self):
        """Un avance por indicador en el mes del reporte y la vigencia programada, en todo el proyecto. Se revisa
        al validar y otra vez al guardar, con el proyecto bloqueado. Los repetidos quedan como errores de su
        casilla; devuelve si hubo."""
        datos = self.cleaned_data
        vigencia, mes, programada = datos.get("vigencia"), datos.get("mes"), datos.get("vigencia_programada")
        if not (vigencia and mes and programada):
            return False
        escritos = {programado.pk: nombre for programado, _m, nombre, avance in self._avances(datos)
                    if avance is not None}
        previos = set(AvanceIndicadorRegalias.objects.filter(
            seguimiento__proyecto=self.proyecto, seguimiento__vigencia=vigencia, seguimiento__mes=mes,
            seguimiento__vigencia_programada=programada, indicador_programado_id__in=escritos,
        ).exclude(seguimiento=self.instance.pk).values_list("indicador_programado_id", flat=True))
        for pk in previos:
            self.add_error(escritos[pk], f"Ya tiene avance en {Mes(mes).label} {vigencia} sobre lo programado en "
                                         f"{programada}.")
        return bool(previos)

    def revisar_al_guardar(self):
        """Lo que se revisa otra vez al guardar, con el proyecto bloqueado: los repetidos, que cada indicador con
        avance siga en el listado del proyecto y que tenga meta en la vigencia programada. Las metas se leyeron al
        llegar el formulario; si mientras tanto la pestana Fisica quito el indicador o su vigencia, el avance
        quedaria contra una fila borrada o sin meta (7/12/2026). Devuelve si hubo errores."""
        programada = self.cleaned_data["vigencia_programada"]
        escritos = {programado.pk: (nombre, avance) for programado, _m, nombre, avance
                    in self._avances(self.cleaned_data) if avance is not None}
        hubo = self.revisar_repetidos()
        siguen = set(ProgramacionIndicadorRegalias.objects.filter(pk__in=escritos).values_list("pk", flat=True))
        con_meta = set(ProgramacionFisicaRegalias.objects.filter(indicador_programado_id__in=escritos,
                                                                 vigencia=programada)
                       .values_list("indicador_programado_id", flat=True))
        for pk, (nombre, avance) in escritos.items():
            if pk not in siguen:
                self.add_error(nombre, "Este indicador se quitó del listado del proyecto mientras escribía: "
                                       "vuelva a abrir el seguimiento.")
                hubo = True
            elif pk not in con_meta and not self._se_conserva(pk, programada, avance):
                self._sin_meta(nombre, programada)
                hubo = True
        return hubo

    def guardar_avances(self):
        """El avance de cada indicador del listado: el que queda vacio no se reporto (si tenia, se quita). Desde el
        7/12/2026 cambiar la vigencia programada no borra avances: todos se ven y los que quedan sin meta no
        pasan la validacion."""
        for programado, _metas, _nombre, avance in self._avances(self.cleaned_data):
            if avance is None:
                AvanceIndicadorRegalias.objects.filter(seguimiento=self.instance,
                                                       indicador_programado=programado).delete()
            else:
                AvanceIndicadorRegalias.objects.update_or_create(
                    seguimiento=self.instance, indicador_programado=programado, defaults={"avance_fisico": avance})


class EvidenciaForm(forms.ModelForm):
    class Meta:
        model = EvidenciaSeguimientoRegalias
        fields = ("descripcion", "evidencia")
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 2})}

    def clean_evidencia(self):
        """El nombre con que se cargo y el hash del contenido, para el registro; ya no se revisa que no
        este repetido."""
        archivo = self.cleaned_data.get("evidencia")
        if archivo and hasattr(archivo, "chunks"):
            self.instance.nombre_archivo = PurePath(archivo.name).name
            self.instance.hash = hash_archivo(archivo)
        return archivo


class BaseEvidencias(forms.BaseModelFormSet):
    def guardar(self, seguimiento, usuario):
        """Las evidencias diligenciadas, en el seguimiento. Devuelve cuantas."""
        nuevas = self.save(commit=False)
        for evidencia in nuevas:
            evidencia.seguimiento, evidencia.usuario = seguimiento, usuario
            evidencia.save()
        return len(nuevas)


EvidenciasFormSet = forms.modelformset_factory(EvidenciaSeguimientoRegalias, form=EvidenciaForm,
                                               formset=BaseEvidencias, extra=1)


def evidencias_formset(prefijo, request=None):
    datos = (request.POST, request.FILES) if request else ()
    return EvidenciasFormSet(*datos, queryset=EvidenciaSeguimientoRegalias.objects.none(), prefix=prefijo)


def _bloquear(proyecto):
    """Bloquea el proyecto hasta que termine la transaccion (en Postgres; sqlite ya escribe de a una): los
    guardados de sus seguimientos van de a uno y el segundo ve lo que dejo el primero."""
    list(type(proyecto)._base_manager.select_for_update().filter(pk=proyecto.pk).values_list("pk", flat=True))


def _borrar_archivo(almacenamiento, nombre):
    try:
        almacenamiento.delete(nombre)
    except Exception:   # el registro ya se borro: el archivo que quede no estorba
        log.exception("No se pudo borrar la evidencia %s del almacenamiento", nombre)


def _avances_del_seguimiento(seguimiento, meta_de):
    """[(indicador, avance, meta, porcentaje)] ya escritos, frente a la meta de la vigencia programada;
    meta y porcentaje vacios si el indicador ya no esta programado en ella. Avance y meta con todos sus
    decimales, como se digitaron (pedido del usuario, 6/12/2026: la meta 3,0495 salia como 3,05); el
    porcentaje, con hasta tres."""
    filas = []
    for a in seguimiento.avances.all():
        meta = meta_de.get((seguimiento.vigencia_programada, a.indicador_programado_id))
        porcentaje = cantidad(a.avance_fisico * 100 / meta) if meta else ""
        filas.append((a.indicador, cantidad(a.avance_fisico, decimales=None),
                      cantidad(meta, decimales=None) if meta is not None else "", porcentaje))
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
        hay_programacion = bool(vigencias_programadas(metas))
        dias = PlazoModificacion.dias_de(PlazoModificacion.Reporte.SEGUIMIENTO_FISICO)
        ahora = timezone.now()
        # Sin programacion fisica no hay vigencia programada sobre la que reportar: no se ofrece agregar
        nuevo = (SeguimientoForm(proyecto=proyecto, metas=metas, prefix="nuevo")
                 if puede["agregar"] and hay_programacion else None)
        nuevas = evidencias_formset("nuevo-ev") if nuevo and puede["evidencias"] else None
        # Los formularios de un seguimiento con errores, para volver a abrir su ventana con ellos
        abierto, con_errores = None, {}
        if request.method == "POST":
            accion = request.POST.get("accion", "")
            if accion not in puede or not puede[accion]:
                raise PermissionDenied
            if accion == "agregar":
                nuevo = SeguimientoForm(request.POST, proyecto=proyecto, metas=metas, prefix="nuevo")
                nuevas = evidencias_formset("nuevo-ev", request) if puede["evidencias"] else None
                if nuevo.is_valid() & (nuevas is None or nuevas.is_valid()):
                    with transaction.atomic():
                        _bloquear(proyecto)
                        repetidos = nuevo.revisar_al_guardar()
                        if not repetidos:
                            seguimiento = nuevo.save(commit=False)
                            seguimiento.usuario = usuario
                            seguimiento.save()
                            nuevo.guardar_avances()
                            n = nuevas.guardar(seguimiento, usuario) if nuevas else 0
                    if not repetidos:
                        con = f" con {n} evidencia{'s' if n != 1 else ''}" if n else ""
                        self.message_user(request, f"Seguimiento de {seguimiento.nombre} agregado{con}.",
                                          messages.SUCCESS)
                        return HttpResponseRedirect(request.path)
            elif accion == "borrar_evidencia":
                evidencia = (EvidenciaSeguimientoRegalias.objects.filter(seguimiento__proyecto=proyecto,
                                                                         pk=entero_o_none(request.POST.get("id")))
                             .select_related("seguimiento").first())
                if evidencia is None:
                    raise Http404("Esa evidencia ya no existe.")
                if not self._se_puede_modificar(request, evidencia.seguimiento, dias, ahora):
                    return HttpResponseRedirect(request.path)
                almacenamiento, nombre = evidencia.evidencia.storage, evidencia.evidencia.name
                evidencia.delete()
                transaction.on_commit(lambda: _borrar_archivo(almacenamiento, nombre))
                self.message_user(request, f"Evidencia {evidencia.nombre_archivo} borrada de "
                                           f"{evidencia.seguimiento.nombre}.", messages.SUCCESS)
                return HttpResponseRedirect(request.path)
            else:
                seguimiento = proyecto.seguimientos_fisicos.filter(pk=entero_o_none(request.POST.get("id"))).first()
                if seguimiento is None:
                    raise Http404("Ese seguimiento ya no existe.")
                if not self._se_puede_modificar(request, seguimiento, dias, ahora):
                    return HttpResponseRedirect(request.path)
                if accion == "borrar":
                    if seguimiento.evidencias.exists():
                        self.message_user(request, f"El seguimiento de {seguimiento.nombre} tiene evidencias: "
                                                   f"bórrelas antes de borrarlo.", messages.ERROR)
                    else:
                        seguimiento.delete()
                        self.message_user(request, f"Seguimiento de {seguimiento.nombre} borrado.", messages.SUCCESS)
                    return HttpResponseRedirect(request.path)
                if accion == "cambiar":
                    form = SeguimientoForm(request.POST, instance=seguimiento, proyecto=proyecto, metas=metas,
                                           prefix=f"s{seguimiento.pk}")
                    if form.is_valid():
                        with transaction.atomic():
                            _bloquear(proyecto)
                            repetidos = form.revisar_al_guardar()
                            if not repetidos:
                                form.save()
                                form.guardar_avances()
                        if not repetidos:
                            self.message_user(request, f"Seguimiento de {seguimiento.nombre} guardado.",
                                              messages.SUCCESS)
                            return HttpResponseRedirect(request.path)
                    con_errores[seguimiento.pk] = {"form": form}
                else:   # evidencias
                    formset = evidencias_formset(f"ev{seguimiento.pk}", request)
                    if formset.is_valid():
                        n = formset.guardar(seguimiento, usuario)
                        if n:
                            plural = "s" if n != 1 else ""
                            self.message_user(request, f"{n} evidencia{plural} cargada{plural} en "
                                                       f"{seguimiento.nombre}.", messages.SUCCESS)
                            return HttpResponseRedirect(request.path)
                        formset = evidencias_formset(f"ev{seguimiento.pk}")
                        self.message_user(request, "Elija al menos un archivo con su descripción.", messages.ERROR)
                    con_errores[seguimiento.pk] = {"formset": formset}
                abierto = seguimiento.pk
        meta_de = {(v, p.pk): meta for p, del_indicador in metas for v, meta in del_indicador.items()}
        seguimientos = list(proyecto.seguimientos_fisicos.select_related("usuario")
                            .prefetch_related("avances__indicador_programado__indicador__unidad_medida",
                                              "evidencias__usuario")
                            .order_by("-vigencia", "-mes", "-vigencia_programada"))
        for s in seguimientos:
            s.filas_avance = _avances_del_seguimiento(s, meta_de)
            s.lista_evidencias = list(s.evidencias.all())
            # Solo su autor, dentro del plazo, ve los formularios para modificarlo; el administrador siempre
            s.hasta = s.modificable_hasta(dias)
            s.mio = s.es_de(usuario)
            s.por_admin = usuario.is_superuser and not (s.mio and ahora <= s.hasta)
            s.modificable = (s.mio and ahora <= s.hasta) or s.por_admin
            errores = con_errores.get(s.pk, {})
            s.form = errores.get("form") or (SeguimientoForm(instance=s, proyecto=proyecto, metas=metas,
                                                             prefix=f"s{s.pk}")
                                             if puede["cambiar"] and s.modificable else None)
            s.formset = errores.get("formset") or (evidencias_formset(f"ev{s.pk}")
                                                   if puede["evidencias"] and s.modificable else None)
        return TemplateResponse(request, "regalias/seguimiento_fisico.html", {
            **self.admin_site.each_context(request), "title": f"Seguimiento físico {proyecto.bpin}",
            "opts": self.model._meta, "proyecto": proyecto, "seguimientos": seguimientos, "puede": puede,
            "nuevo": nuevo, "nuevas": nuevas, "abierto": abierto, "sin_metas": puede["agregar"] and not hay_programacion,
            "dias": dias})

    def _se_puede_modificar(self, request, seguimiento, dias, ahora):
        """Como las observaciones: su autor y dentro del plazo. Si no, avisa.

        El administrador (superusuario) siempre, desde el 7/12/2026 (decision del usuario): es la salida para
        corregir o borrar un avance pasado el plazo, y asi poder quitar del listado del proyecto un indicador con
        avances (RESTRICT). El reporte sigue a nombre de su autor; queda en el registro."""
        if request.user.is_superuser:
            if not (seguimiento.es_de(request.user) and ahora <= seguimiento.modificable_hasta(dias)):
                log.info("El administrador %s modifica el seguimiento %s (%s) de %s fuera de su plazo o autor",
                         request.user, seguimiento.pk, seguimiento, seguimiento.usuario)
            return True
        if not seguimiento.es_de(request.user):
            self.message_user(request, "Solo quien reportó el seguimiento lo puede modificar.", messages.ERROR)
            return False
        if ahora > seguimiento.modificable_hasta(dias):
            self.message_user(request, f"Pasados {dias} día{'s' if dias != 1 else ''} un seguimiento ya no se "
                                       f"puede modificar.", messages.ERROR)
            return False
        return True
