"""Los avisos de la CSP en modo solo reporte (revision de codigo, 5/12/2026).

El navegador no bloquea nada: cuando algo de la pagina iria contra la politica (un script dentro de la
plantilla, un onclick, el eval de Alpine), manda un aviso a /csp-reporte/ y aqui queda una linea en el
registro del servidor (en Railway, en los logs del despliegue). Con esos avisos se ajusta la politica antes de
volverla obligatoria (SECURE_CSP en config/settings.py).

Sin sesion ni CSRF, porque el navegador manda el aviso por su cuenta; por eso solo se lee el comienzo del
cuerpo y se anota una linea corta.
"""
import json
import logging

from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

registro = logging.getLogger("siifweb.csp")
MAXIMO = 8 * 1024


@csrf_exempt
@require_POST
def reporte_csp(request):
    try:
        aviso = json.loads(request.read(MAXIMO) or b"{}").get("csp-report", {})
    except (ValueError, AttributeError):
        aviso = {}
    if isinstance(aviso, dict) and aviso:
        directiva = aviso.get("effective-directive") or aviso.get("violated-directive") or "-"
        registro.warning("CSP (solo reporte): %s bloquearia %s en %s (%s:%s)", str(directiva)[:60],
                         str(aviso.get("blocked-uri", "-"))[:200], str(aviso.get("document-uri", "-"))[:200],
                         str(aviso.get("source-file", "-"))[:200], str(aviso.get("line-number", "-"))[:10])
    return HttpResponse(status=204)
