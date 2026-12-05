"""Indicador programado (4/12/2026): la programacion fisica queda colgada solo del indicador programado
(la 0027 lleno la llave). Sin proyecto ni indicador propios, una vigencia por indicador programado y
valores mayores que cero (la pantalla borra los vacios o en cero; en produccion no habia ninguno).

En produccion, las vistas de Excel de regalias (sql/vista_regalias_*.sql) leen las columnas que se
quitan: hay que borrarlas antes de desplegar y volver a crearlas despues (sql/README.md)."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0027_datos_indicador_programado"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="programacionfisicaregalias",
            name="programacion_fisica_regalias_unica",
        ),
        migrations.RemoveField(model_name="programacionfisicaregalias", name="proyecto"),
        migrations.RemoveField(model_name="programacionfisicaregalias", name="indicador"),
        migrations.AlterField(
            model_name="programacionfisicaregalias",
            name="indicador_programado",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="vigencias",
                                    to="regalias.programacionindicadorregalias", verbose_name="Indicador programado"),
        ),
        migrations.AddConstraint(
            model_name="programacionfisicaregalias",
            constraint=models.UniqueConstraint(fields=("indicador_programado", "vigencia"),
                                               name="programacion_fisica_regalias_unica"),
        ),
        migrations.AddConstraint(
            model_name="programacionfisicaregalias",
            constraint=models.CheckConstraint(condition=models.Q(("valor__gt", 0)),
                                              name="programacion_fisica_regalias_positiva"),
        ),
        migrations.AlterModelOptions(
            name="programacionfisicaregalias",
            options={"ordering": ("indicador_programado__proyecto__bpin", "-vigencia",
                                  "indicador_programado__indicador__codigo"),
                     "verbose_name": "Programación física de regalías",
                     "verbose_name_plural": "Programación física de regalías"},
        ),
    ]
