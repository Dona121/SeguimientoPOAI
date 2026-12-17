"""Las vistas de la pantalla de programacion del proyecto: las mismas en SIIFWEB (ProyectoAdmin) y en
regalias (ProyectoRegaliasAdmin) desde el 30/11/2026, como la logica (siifweb.programacion_financiera y
siifweb.programacion_fisica) y las plantillas parciales (siifweb/_programacion_*.html).

Pantalla propia con HTMX y un boton Guardar, con dos pestanas: financiera (fuente por producto del
catalogo PIIP en SIIFWEB; solo por fuente en regalias desde el 30/11/2026) y fisica (los indicadores del
catalogo PIIP con su meta total, y lo programado por vigencia). Ver pide el permiso view de cada
programacion; guardar, agregar, cambiar y borrar.

Cada admin pone:
- PANELES_PROGRAMACION: (clave, titulo, modelo de sus permisos en la app del admin).
- PLANTILLA_PROGRAMACION: la pagina (el encabezado cambia: dependencia en SIIFWEB, entidad en regalias).
- MODELO_INDICADOR: el de los indicadores programados, por sus permisos.
- RUTA_PROGRAMACION: el tramo de la URL ("programacion-financiera" en SIIFWEB, "programacion" en regalias).
- logica_pf: el modulo con la logica (regalias.programacion cambia el orden de las fuentes). La ventana de
  elegir de la pestana fisica escoge tambien lo de ELEGIR_FISICA para un indicador (la meta PDD desde el
  7/12/2026), con su opciones_elegir.
- despues_de_guardar_pf: lo que hace al guardar (regalias recalcula el proyecto y deja el historial).
- La accion del detalle que abre la pantalla, con pagina_de_programacion.
"""
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import path

from . import programacion_fisica
from .comun import bloquear, datos_de_la_pestana
from .models import EntidadAportante


class ProgramacionDelProyectoMixin:
    PANELES_PROGRAMACION = (("financiera", "Financiera", "programacionfinanciera"),
                            ("fisica", "Física", "programacionfisica"))
    MODELO_INDICADOR = "programacionindicador"      # los indicadores programados, con su meta total
    PLANTILLA_PROGRAMACION = "siifweb/programacion_financiera.html"
    PLANTILLA_FISICA = "siifweb/_programacion_fisica.html"
    RUTA_PROGRAMACION = "programacion-financiera"
    logica_pf = programacion_fisica         # la fisica y, por ella, la financiera

    def urls_de_programacion(self):
        info = (self.model._meta.app_label, self.model._meta.model_name)
        ruta = self.RUTA_PROGRAMACION
        return [
            path(f"<int:pk>/{ruta}/matriz/", self.admin_site.admin_view(self.pf_matriz), name="%s_%s_pf_matriz" % info),
            path(f"<int:pk>/{ruta}/guardar/", self.admin_site.admin_view(self.pf_guardar),
                 name="%s_%s_pf_guardar" % info),
            path(f"<int:pk>/{ruta}/elegir/", self.admin_site.admin_view(self.pf_elegir), name="%s_%s_pf_elegir" % info),
        ]

    def _permiso_pf(self, accion, modelo):
        return f"{self.model._meta.app_label}.{accion}_{modelo}"

    def _paneles_pf(self, request):
        """Las pestanas que el usuario puede ver."""
        return [(clave, titulo) for clave, titulo, modelo in self.PANELES_PROGRAMACION
                if request.user.has_perm(self._permiso_pf("view", modelo))]

    def has_ver_programacion_permission(self, request, object_id=None):
        return bool(self._paneles_pf(request))

    def _panel_pf(self, request, datos):
        """La pestana pedida si el usuario la puede ver; si no, la primera que pueda."""
        paneles = [clave for clave, _ in self._paneles_pf(request)]
        if not paneles:
            raise PermissionDenied
        return datos.get("panel") if datos.get("panel") in paneles else paneles[0]

    def _puede_programar(self, request, panel="financiera"):
        """Guardar la fisica crea, cambia y borra tambien los indicadores programados (con su meta total y si
        acumulan): pide ademas sus permisos, no solo los de cada vigencia (revision de codigo, 5/12/2026)."""
        modelos = [modelo for clave, _, modelo in self.PANELES_PROGRAMACION if clave == panel]
        if panel == "fisica":
            modelos.append(self.MODELO_INDICADOR)
        return all(request.user.has_perm(self._permiso_pf(p, modelo)) for modelo in modelos
                   for p in ("add", "change", "delete"))

    def _proyecto_programable(self, request, object_id):
        if not self.has_ver_programacion_permission(request):
            raise PermissionDenied
        proyecto = self.get_object(request, str(object_id))
        if proyecto is None:
            raise Http404("No hay proyecto con ese id en esta lista.")
        return proyecto

    def _contexto_pf(self, request, proyecto, panel, mensaje="", parcial=False, advertencia="", conflicto=False,
                     huella=None, **kwargs):
        """`huella`: la de lo guardado cuando se abrio la pagina, que viaja en ella hasta guardar (sin ella, la de
        ahora). `conflicto`: otra persona cambio la pestana desde entonces y no se guardo."""
        matriz = self.logica_pf.matriz_fisica if panel == "fisica" else self.logica_pf.matriz
        return {"opts": self.model._meta, "proyecto": proyecto, "panel": panel, "m": matriz(proyecto, **kwargs),
                "mensaje": mensaje, "advertencia": advertencia, "parcial": parcial, "conflicto": conflicto,
                "huella": huella or self.logica_pf.huella(proyecto, panel == "fisica"),
                "editable": self._puede_programar(request, panel), "plantilla_fisica": self.PLANTILLA_FISICA}

    def _matriz_pf(self, request, proyecto, panel, **kwargs):
        contexto = self._contexto_pf(request, proyecto, panel, parcial=True, **kwargs)
        plantilla = self.PLANTILLA_FISICA if panel == "fisica" else "siifweb/_programacion_matriz.html"
        return HttpResponse(render_to_string(plantilla, contexto, request=request))

    def pagina_de_programacion(self, request, object_id):
        """La programacion del proyecto por vigencia: financiera (fuente por producto) y fisica
        (indicador). La llama la accion del detalle de cada admin."""
        proyecto = self._proyecto_programable(request, object_id)
        panel = self._panel_pf(request, request.GET)
        return TemplateResponse(request, self.PLANTILLA_PROGRAMACION, {
            **self.admin_site.each_context(request), "title": f"Programación {proyecto.bpin or ''}",
            "paneles": self._paneles_pf(request), **self._contexto_pf(request, proyecto, panel)})

    def despues_de_guardar_pf(self, request, proyecto):
        """Lo que hace el admin despues de guardar sin errores. En SIIFWEB nada: las senales del
        modelo recalculan el valor programado."""

    def pf_matriz(self, request, pk):
        """La pestana otra vez, sin guardar: con una vigencia, entidad, fuente, producto o indicador
        agregado o quitado (en una vigencia, en=<vigencia>), y con lo que ya se habia digitado."""
        proyecto = self._proyecto_programable(request, pk)
        datos = datos_de_la_pestana(request)
        panel = self._panel_pf(request, datos)
        fisica = panel == "fisica"
        digitados = self.logica_pf.digitados_de(datos)
        estado = self.logica_pf.cambiar_estado(self.logica_pf.estado_de(datos, fisica), datos, proyecto=proyecto,
                                               fisica=fisica, digitados=digitados)
        # El boton Verificar de la fisica (7/12/2026): revisa el cuadre con lo digitado, sin guardar
        verificar = ({"verificar": True} if fisica and datos.get("verificar") == "1"
                     and getattr(self.logica_pf, "VERIFICAR_FISICA", False) else {})
        return self._matriz_pf(request, proyecto, panel, estado=estado, digitados=digitados,
                               huella=datos.get("huella"), **verificar)

    def pf_guardar(self, request, pk):
        """Deja la pestana como se ve. Con un error en alguna casilla no guarda nada, y tampoco si otra persona
        la cambio desde que se abrio la pagina: se borraria lo que esa persona agrego (revision de codigo,
        17/12/2026).

        Todo con el proyecto bloqueado y vuelto a leer: despues_de_guardar_pf guarda el proyecto completo, y lo que
        cambio mientras se esperaba el bloqueo (una carga, por ejemplo) volvia a su valor anterior."""
        proyecto = self._proyecto_programable(request, pk)
        if request.method != "POST":
            return HttpResponseBadRequest("Solo POST")
        panel = self._panel_pf(request, request.POST)
        if not self._puede_programar(request, panel):
            raise PermissionDenied
        fisica = panel == "fisica"
        estado = self.logica_pf.estado_de(request.POST, fisica)
        digitados = self.logica_pf.digitados_de(request.POST)
        guardar = self.logica_pf.guardar_fisica if fisica else self.logica_pf.guardar
        huella = request.POST.get("huella")
        with transaction.atomic():
            bloquear(proyecto)
            proyecto.refresh_from_db()
            # Una pagina abierta desde antes de que existiera la huella no la trae: se guarda como antes
            conflicto = bool(huella) and huella != self.logica_pf.huella(proyecto, fisica)
            errores, mensaje = ({}, "") if conflicto else guardar(proyecto, estado, digitados)
            if not (conflicto or errores):
                self.despues_de_guardar_pf(request, proyecto)
                nueva = self.logica_pf.huella(proyecto, fisica)     # la de esto, aunque otra persona guarde enseguida
        if conflicto or errores:
            return self._matriz_pf(request, proyecto, panel, estado=estado, digitados=digitados, errores=errores,
                                   huella=huella, conflicto=conflicto)
        # Guarda aunque no coincida con la otra pestana (se puede llenar cualquiera primero), pero avisa
        return self._matriz_pf(request, proyecto, panel, mensaje=mensaje, estado=estado, huella=nueva,
                               advertencia=self.logica_pf.mensaje_descuadre(proyecto))

    def pf_elegir(self, request, pk):
        """La ventana para agregar una vigencia; en una vigencia (en=), una entidad aportante, una
        fuente de una entidad (entidad=), un producto o un indicador; o para asignar la entidad a lo
        que no la tiene (tipo=entidad&asignar=1). Buscador y listado por paginas. Con
        solo=resultados devuelve solo el listado."""
        proyecto = self._proyecto_programable(request, pk)
        datos = datos_de_la_pestana(request)
        panel = self._panel_pf(request, datos)
        fisica = panel == "fisica"
        del_indicador = getattr(self.logica_pf, "ELEGIR_FISICA", ()) if fisica else ()
        validos = ("vigencia", "indicador") + del_indicador if fisica else ("vigencia", "entidad", "fuente") + (
            ("producto",) if self.logica_pf.con_producto(proyecto) else ())
        tipo = datos.get("tipo") if datos.get("tipo") in validos else ("indicador" if fisica else "fuente")
        estado = self.logica_pf.estado_de(datos, fisica)
        if tipo in del_indicador:
            return self._elegir_del_indicador(request, datos, proyecto, tipo, estado)
        en = datos.get("en", "")
        en = int(en) if en.isdecimal() and int(en) in estado else None
        entidad, marcados = None, set()
        if tipo == "vigencia":
            presentes = list(estado)
        else:
            if en is None:
                return HttpResponseBadRequest("Falta la vigencia")
            if tipo == "fuente":
                entidad = datos.get("entidad", "")
                entidad = int(entidad) if entidad.isdecimal() else None
                if entidad is None or entidad == self.logica_pf.SIN_ENTIDAD or entidad not in estado[en]["entidades"]:
                    return HttpResponseBadRequest("Falta la entidad aportante")
                presentes = estado[en]["fuentes"].get(entidad, [])
            else:
                presentes = estado[en][self.logica_pf.PLURAL[tipo]]
                marcados = self.logica_pf.marcadas(proyecto, tipo)
        asignar = tipo == "entidad" and datos.get("asignar") == "1"
        texto = datos.get("q", "")
        opciones = self.logica_pf.opciones(tipo, texto, presentes, datos.get("pagina", 1), marcados)
        contexto = {"opts": self.model._meta, "proyecto": proyecto, "tipo": tipo, "texto": texto,
                    "en": "" if en is None else en,
                    "entidad": entidad or "",
                    "nombre_entidad": EntidadAportante.objects.filter(pk=entidad).first() if entidad else None,
                    "asignar": "1" if asignar else "", "accion": "asignar_entidad" if asignar else f"agregar_{tipo}",
                    **opciones}
        return self._ventana_de_elegir(request, datos, contexto)

    def _ventana_de_elegir(self, request, datos, contexto):
        plantilla = "siifweb/_programacion_opciones.html" if datos.get("solo") == "resultados" \
            else "siifweb/_programacion_elegir.html"
        return HttpResponse(render_to_string(plantilla, contexto, request=request))

    def _elegir_del_indicador(self, request, datos, proyecto, tipo, estado):
        """La ventana para escoger algo de un indicador de la pestana (indicador=<id>): la meta PDD. Elegir pone el
        valor en la casilla oculta <tipo>-<indicador> y no guarda; si la logica tiene ACCION_ELEGIR (10/12/2026: las
        metas PDD son varias), va a la casilla que dice, que la agrega."""
        indicador = datos.get("indicador", "")
        if not indicador.isdecimal() or int(indicador) not in self.logica_pf.indicadores_de(estado):
            return HttpResponseBadRequest("Falta el indicador")
        texto = datos.get("q", "")
        return self._ventana_de_elegir(request, datos, {
            "opts": self.model._meta, "proyecto": proyecto, "tipo": tipo, "texto": texto, "en": "", "entidad": "",
            "asignar": "", "indicador": indicador,
            "accion": f"{getattr(self.logica_pf, 'ACCION_ELEGIR', {}).get(tipo, tipo)}-{indicador}",
            **self.logica_pf.opciones_elegir(tipo, texto, datos.get("pagina", 1))})
