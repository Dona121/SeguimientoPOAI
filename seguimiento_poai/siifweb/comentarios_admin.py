"""La pantalla de comentarios del proyecto: la misma en regalias (ProyectoRegaliasAdmin) y en
convocatorias (ProyectoConvocatoriaAdmin) desde el 30/11/2026, con la logica de las observaciones de
SIIFWEB. Agregar arriba y la lista del mas reciente al mas antiguo; solo su autor modifica o borra un
comentario, y solo durante DIAS_EDITABLE dias. Plantilla: siifweb/comentarios_proyecto.html.

Cada admin pone MODELO_COMENTARIOS (con texto, usuario, `editable`, `editable_hasta` y `es_de`, y
related_name "comentarios" en el objeto del admin), TEXTO_SIN_AUTOR si quiere otro, y la accion del
detalle que llama a pagina_de_comentarios. Para otro objeto que no sea un proyecto (la convocatoria,
desde el 30/11/2026): CAMPO_DE_COMENTARIOS con el nombre de la llave y TEXTO_VOLVER. Ver pide el
permiso de ver del modelo; agregar, editar y borrar, cada uno el suyo.
"""
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseRedirect
from django.template.response import TemplateResponse

from .comun import entero_o_none


class ComentariosDelProyectoMixin:
    MODELO_COMENTARIOS = None
    CAMPO_DE_COMENTARIOS = "proyecto"
    TEXTO_SIN_AUTOR = "Sin autor"
    TEXTO_VOLVER = "Volver al proyecto"

    def _permiso_comentarios(self, accion):
        meta = self.MODELO_COMENTARIOS._meta
        return f"{meta.app_label}.{accion}_{meta.model_name}"

    def has_ver_comentarios_permission(self, request, object_id=None):
        return request.user.has_perm(self._permiso_comentarios("view"))

    def pagina_de_comentarios(self, request, object_id):
        """Los comentarios del proyecto, del mas reciente al mas antiguo, para agregar, editar y borrar."""
        if not self.has_ver_comentarios_permission(request):
            raise PermissionDenied
        proyecto = self.get_object(request, str(object_id))
        if proyecto is None:
            raise Http404("No hay un registro con ese id en esta lista.")
        puede = {p: request.user.has_perm(self._permiso_comentarios(p)) for p in ("add", "change", "delete")}
        if request.method == "POST":
            accion = request.POST.get("accion", "")
            permiso = {"agregar": "add", "editar": "change", "borrar": "delete"}.get(accion)
            if permiso is None or not puede[permiso]:
                raise PermissionDenied
            texto = (request.POST.get("texto") or "").strip()
            if accion == "agregar":
                if texto:
                    self.MODELO_COMENTARIOS.objects.create(**{self.CAMPO_DE_COMENTARIOS: proyecto}, texto=texto,
                                                           usuario=request.user)
                    self.message_user(request, "Comentario agregado.", messages.SUCCESS)
                else:
                    self.message_user(request, "Escriba el comentario antes de agregarlo.", messages.ERROR)
            else:
                comentario = proyecto.comentarios.filter(pk=entero_o_none(request.POST.get("id"))).first()
                if comentario is None:
                    raise Http404("Ese comentario ya no existe.")
                if not comentario.editable:
                    self.message_user(request, f"Pasados {comentario.DIAS_EDITABLE} días un comentario ya no se "
                                               f"puede modificar ni borrar.", messages.ERROR)
                elif not comentario.es_de(request.user):
                    self.message_user(request, "Solo quien escribió el comentario lo puede modificar o borrar.",
                                      messages.ERROR)
                elif accion == "borrar":
                    comentario.delete()
                    self.message_user(request, "Comentario borrado.", messages.SUCCESS)
                elif texto:
                    comentario.texto = texto
                    comentario.save()
                    self.message_user(request, "Comentario guardado.", messages.SUCCESS)
                else:
                    self.message_user(request, "El comentario no puede quedar vacío.", messages.ERROR)
            return HttpResponseRedirect(request.path)
        comentarios = list(proyecto.comentarios.select_related("usuario").order_by("-fecha_creacion", "-pk"))
        for c in comentarios:
            c.mio = c.es_de(request.user)   # solo su autor ve editar y borrar
        return TemplateResponse(request, "siifweb/comentarios_proyecto.html", {
            **self.admin_site.each_context(request), "title": f"Comentarios {getattr(proyecto, 'bpin', '') or ''}".strip(),
            "opts": self.model._meta, "proyecto": proyecto, "comentarios": comentarios, "puede": puede,
            "sin_autor": self.TEXTO_SIN_AUTOR, "volver": self.TEXTO_VOLVER})
