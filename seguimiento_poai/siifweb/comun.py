"""Lo que comparten los admins de las apps (SIIFWEB, CUIPO, regalias y convocatorias).

Hasta el 5/12/2026 vivia en siifweb/admin.py y las otras apps lo importaban de ahi: importar un admin
registra sus modelos, y siifweb/admin.py a su vez importa modulos de regalias y del CUIPO. Aqui no hay
registros ni dependencias de las otras apps (revision de codigo, 5/12/2026).
"""
import hashlib

from unfold.admin import ModelAdmin
from unfold.contrib.filters.admin import MultipleRelatedDropdownFilter


def pesos(valor):
    """$9.561.661.661: separador de miles con punto y sin decimales, como las fichas y las listas
    (floatformat:0|intcomma). Hasta el 5/12/2026 salia con comas, "$9,561,661,661"."""
    return f"${valor:,.0f}".replace(",", ".") if valor is not None else "-"


def entero_o_none(valor):
    """El entero de un parametro de la solicitud (un id, una pagina), o None si no lo es: un id manipulado
    ("abc", "²") responde 404 o se ignora, en lugar de un error 500."""
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def hash_archivo(archivo):
    digest = hashlib.sha256()
    for bloque in archivo.chunks():
        digest.update(bloque)
    archivo.seek(0)
    return digest.hexdigest()


class SoloLectura(ModelAdmin):
    """Los datos migrados se revisan, no se editan a mano."""
    compressed_fields = True
    list_fullwidth = True

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class VariosFilter(MultipleRelatedDropdownFilter):
    """Una relacion con varias opciones a la vez (28/11/2026). La opcion "Todos" (valor vacio) no
    filtra, aunque venga junto con otras. La usan los filtros de metas y los de regalias."""

    def __init__(self, field, request, params, model, model_admin, field_path):
        super().__init__(field, request, params, model, model_admin, field_path)
        if isinstance(self.lookup_val, list):
            self.lookup_val = [v for v in self.lookup_val if v] or None
        for clave, valor in list(self.used_parameters.items()):
            if isinstance(valor, list):
                valor = [v for v in valor if v]
                if valor:
                    self.used_parameters[clave] = valor
                else:
                    del self.used_parameters[clave]
