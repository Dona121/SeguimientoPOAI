"""Compila las traducciones propias: locale/es/LC_MESSAGES/django.po -> django.mo.

Son los textos de django-unfold que la libreria no trae en español. `manage.py compilemessages` pide gettext, que no
esta en los equipos del equipo; aqui basta polib, que no se agrega a las dependencias:

    uv run --no-project --with polib python seguimiento_poai/herramientas/compilar_traducciones.py

Los dos archivos van en git: Railway no compila nada.
"""
from pathlib import Path

import polib

PO = Path(__file__).resolve().parent.parent / "locale" / "es" / "LC_MESSAGES" / "django.po"

if __name__ == "__main__":
    catalogo = polib.pofile(str(PO), check_for_duplicates=True)
    catalogo.save_as_mofile(str(PO.with_suffix(".mo")))
    print(f"{len(catalogo)} textos en {PO.with_suffix('.mo')}")
