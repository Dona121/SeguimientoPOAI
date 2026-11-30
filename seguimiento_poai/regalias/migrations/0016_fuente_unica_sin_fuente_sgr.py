"""Fuente unica (29/11/2026), paso 3: la programacion financiera de regalias queda apuntando a
siifweb.Fuente con el nombre de siempre (fuente) y se borra FuenteSGR."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0015_datos_fuente_unica"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="programacionfinancieraregalias",
            name="programacion_financiera_regalias_unica",
        ),
        migrations.RemoveField(
            model_name="programacionfinancieraregalias",
            name="fuente",
        ),
        migrations.RenameField(
            model_name="programacionfinancieraregalias",
            old_name="fuente_nueva",
            new_name="fuente",
        ),
        migrations.AlterField(
            model_name="programacionfinancieraregalias",
            name="fuente",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="programacion_regalias",
                                    to="siifweb.fuente", verbose_name="Fuente"),
        ),
        migrations.AddConstraint(
            model_name="programacionfinancieraregalias",
            constraint=models.UniqueConstraint(fields=("proyecto", "vigencia", "entidad_aportante", "fuente", "producto"),
                                               name="programacion_financiera_regalias_unica"),
        ),
        migrations.DeleteModel(
            name="FuenteSGR",
        ),
    ]
