"""Incluida SUIFP (30/11/2026), datos: queda marcada la fuente de regalias "Propios incluidos en SUIFP".
Las demas quedan sin marcar; el equipo marca en el formulario las que hagan falta."""
from django.db import migrations

NOMBRE = "Propios incluidos en SUIFP"


def _la_fuente(apps):
    return apps.get_model("siifweb", "Fuente").objects.filter(tipo="regalias", nombre=NOMBRE)


def marcar(apps, schema_editor):
    _la_fuente(apps).exclude(clasificacion_regalias="no_suifp").update(incluida_suifp=True)


def desmarcar(apps, schema_editor):
    _la_fuente(apps).update(incluida_suifp=False)


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0037_fuente_incluida_suifp"),
    ]

    operations = [
        migrations.RunPython(marcar, desmarcar),
    ]
