"""Incluida SUIFP (30/11/2026): casilla de las fuentes de regalias, como en GESPROY. Informativa; solo
en las de regalias y nunca en las de "Otras fuentes no SUIFP"."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0036_programacion_sin_meta"),
    ]

    operations = [
        migrations.AddField(
            model_name="fuente",
            name="incluida_suifp",
            field=models.BooleanField(default=False, verbose_name="Incluida SUIFP"),
        ),
        migrations.AddConstraint(
            model_name="fuente",
            constraint=models.CheckConstraint(
                condition=models.Q(incluida_suifp=False)
                          | models.Q(tipo="regalias") & ~models.Q(clasificacion_regalias="no_suifp"),
                name="fuente_incluida_suifp_solo_regalias"),
        ),
    ]
