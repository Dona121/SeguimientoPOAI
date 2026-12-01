"""Seguimiento fisico (1/12/2026): la vigencia programada queda obligatoria (la 0024 la lleno)."""
from django.db import migrations, models

import siifweb.models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0024_datos_seguimiento_vigencia_programada"),
    ]

    operations = [
        migrations.AlterField(
            model_name="seguimientofisicoregalias",
            name="vigencia_programada",
            field=models.IntegerField(choices=siifweb.models.listado_vigencias_metas,
                                      verbose_name="Vigencia programada"),
        ),
    ]
