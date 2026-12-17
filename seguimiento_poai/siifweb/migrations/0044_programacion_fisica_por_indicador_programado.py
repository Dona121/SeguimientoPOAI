"""Indicador programado de SIIFWEB (17/12/2026): la programacion fisica queda colgada solo del indicador programado (la
0043 lleno la llave). Sin proyecto ni indicador propios, una vigencia por indicador programado, y el cero se guarda.

En Postgres las columnas proyecto_id e indicador_id NO se borran todavia: las lee la vista de Excel
seguimiento_proyectos, y borrarlas con la vista puesta haria fallar el despliegue. Quedan sin obligacion de valor y el
sistema ya no las usa. Para terminar: volver a crear la vista con sql/vista_seguimiento_proyectos.sql, que ya no las
lee, y despues quitarlas en otra migracion (docs/PENDIENTES_REVISION_DE_CODIGO.md)."""
import django.db.models.deletion
from django.db import migrations, models


class QuitarDelModelo(migrations.RemoveField):
    """Quita el campo del modelo y deja la columna en Postgres (ver arriba). En sqlite si la quita."""

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor != "postgresql":
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor != "postgresql":
            super().database_backwards(app_label, schema_editor, from_state, to_state)


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0043_datos_indicador_programado"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="programacionfisica",
            options={"ordering": ("indicador_programado__proyecto__bpin", "-vigencia",
                                  "indicador_programado__indicador__codigo"),
                     "verbose_name": "Programación física", "verbose_name_plural": "Programación física"},
        ),
        migrations.RemoveConstraint(model_name="programacionfisica", name="programacion_fisica_unica"),
        QuitarDelModelo(model_name="programacionfisica", name="proyecto"),
        QuitarDelModelo(model_name="programacionfisica", name="indicador"),
        migrations.AlterField(
            model_name="programacionfisica",
            name="indicador_programado",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="vigencias",
                                    to="siifweb.programacionindicador", verbose_name="Indicador programado"),
        ),
        migrations.AddConstraint(
            model_name="programacionfisica",
            constraint=models.UniqueConstraint(fields=("indicador_programado", "vigencia"),
                                               name="programacion_fisica_unica"),
        ),
        migrations.AddConstraint(
            model_name="programacionfisica",
            constraint=models.CheckConstraint(condition=models.Q(("valor__gte", 0)),
                                              name="programacion_fisica_no_negativa"),
        ),
    ]
