"""Plazo para modificar el seguimiento fisico de SIIFWEB (17/12/2026): 5 dias, como el de regalias. Los plazos de los
dos estan en el mismo catalogo."""
from django.db import migrations, models


def agregar(apps, schema_editor):
    apps.get_model("regalias", "PlazoModificacion").objects.using(schema_editor.connection.alias).get_or_create(
        reporte="seguimiento_fisico_siifweb", defaults={"dias": 5})


def quitar(apps, schema_editor):
    apps.get_model("regalias", "PlazoModificacion").objects.using(schema_editor.connection.alias).filter(
        reporte="seguimiento_fisico_siifweb").delete()


class Migration(migrations.Migration):

    dependencies = [
        ('regalias', '0035_indicador_programado_metas_pdd'),
    ]

    operations = [
        migrations.AlterField(
            model_name='plazomodificacion',
            name='reporte',
            field=models.CharField(choices=[('seguimiento_fisico', 'Seguimiento físico de regalías'), ('seguimiento_fisico_siifweb', 'Seguimiento físico de SIIFWEB')], max_length=40, unique=True, verbose_name='Reporte'),
        ),
        migrations.RunPython(agregar, quitar),
    ]
