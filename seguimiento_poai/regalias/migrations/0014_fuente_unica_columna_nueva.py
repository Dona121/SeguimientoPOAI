"""Fuente unica (29/11/2026), paso 1: la programacion financiera de regalias gana la columna que
apuntara a siifweb.Fuente. La 0015 la llena y la 0016 quita la vieja y FuenteSGR."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0013_permisos_entidad_aportante"),
        ("siifweb", "0033_datos_clasificacion_fuentes"),
    ]

    operations = [
        migrations.AddField(
            model_name="programacionfinancieraregalias",
            name="fuente_nueva",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+",
                                    to="siifweb.fuente"),
        ),
    ]
