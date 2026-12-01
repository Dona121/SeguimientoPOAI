"""Seguimiento fisico (1/12/2026): la vigencia programada sobre la que se reporta, porque un indicador
puede programarse en varias vigencias. Sale la restriccion de un seguimiento por proyecto, vigencia y
mes: en un mes puede haber varios, y lo unico es un avance por indicador en el mes y la vigencia
programada (lo revisa el formulario). El campo entra vacio; la 0024 lo llena y la 0025 lo deja obligatorio."""
from django.db import migrations, models

import siifweb.models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0022_datos_plazo_modificacion"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="seguimientofisicoregalias",
            name="seguimiento_fisico_regalias_por_mes",
        ),
        migrations.AlterModelOptions(
            name="seguimientofisicoregalias",
            options={"ordering": ("proyecto__bpin", "-vigencia", "-mes", "-vigencia_programada"),
                     "verbose_name": "Seguimiento físico de regalías",
                     "verbose_name_plural": "Seguimiento físico de regalías"},
        ),
        migrations.AddField(
            model_name="seguimientofisicoregalias",
            name="vigencia_programada",
            field=models.IntegerField(choices=siifweb.models.listado_vigencias_metas, null=True,
                                      verbose_name="Vigencia programada"),
        ),
    ]
