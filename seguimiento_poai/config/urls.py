"""Las URL del sitio: todo es el admin, en /admin/.

Hasta el 5/12/2026 el admin estaba montado dos veces, en /admin/ y en la raiz, y cada comando avisaba
urls.W005 (revision de codigo). Queda en /admin/, que es como se arman los enlaces (reverse); las
direcciones viejas de la raiz (marcadores, enlaces copiados) llevan a la misma pagina dentro de /admin/.
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, re_path
from django.views.generic import RedirectView

from config.reporte_csp import reporte_csp

urlpatterns = [
    path("admin/", admin.site.urls),
    # Los avisos de la CSP en modo solo reporte (config/reporte_csp.py, revision de codigo 5/12/2026)
    path("csp-reporte/", reporte_csp, name="reporte_csp"),
    # En local, sin el bucket, los archivos subidos estan en media/ (static() no agrega nada sin DEBUG)
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
    re_path(r"^(?!admin(?:/|$))(?P<resto>.*)$", RedirectView.as_view(url="/admin/%(resto)s", query_string=True)),
]
