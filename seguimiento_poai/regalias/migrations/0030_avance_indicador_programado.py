"""El avance amarrado al listado de indicadores del proyecto (decision del usuario, 7/12/2026): agrega la
llave al indicador programado (vacia hasta la 0031) y deja la del catalogo sin obligacion de valor, para que
la 0032 la pueda quitar y la vuelta atras la pueda llenar."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0029_fisica_admite_cero"),
    ]

    operations = [
        migrations.AddField(
            model_name="avanceindicadorregalias",
            name="indicador_programado",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.RESTRICT, related_name="avances",
                                    to="regalias.programacionindicadorregalias", verbose_name="Indicador programado"),
        ),
        migrations.AlterField(
            model_name="avanceindicadorregalias",
            name="indicador",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="avances_regalias", to="siifweb.indicadorcatalogo",
                                    verbose_name="Indicador"),
        ),
    ]
