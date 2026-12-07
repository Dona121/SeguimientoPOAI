"""El avance amarrado al listado de indicadores del proyecto (7/12/2026): queda colgado del seguimiento y del
indicador programado (la 0031 lleno la llave); sin el indicador del catalogo, que sale del indicador
programado. Un avance por indicador programado en cada seguimiento.

En produccion, las vistas de Excel de regalias (sql/vista_regalias_*.sql) leen la columna que se quita: hay
que borrarlas antes de desplegar y volver a crearlas despues (sql/README.md).

Cada migracion va en su propia transaccion. Si esta fallara despues de aplicada la 0031, o si el codigo anterior
(que sigue en servicio mientras se migra) guardara avances entre las dos, esos avances quedarian sin indicador
programado y el cambio a obligatorio fallaria en cada intento. Por eso empieza por llenarlos como la 0031
(revision de codigo, 7/12/2026). En una corrida normal no hay ninguno y no hace nada."""
import django.db.models.deletion
from django.db import migrations, models


def llenar_los_que_falten(apps, schema_editor):
    """Los avances sin indicador programado (solo esos) quedan con el de su proyecto e indicador del catalogo; si
    alguno no lo tiene en el listado, se detiene como la 0031."""
    db = schema_editor.connection.alias
    Avance = apps.get_model("regalias", "AvanceIndicadorRegalias")
    Programado = apps.get_model("regalias", "ProgramacionIndicadorRegalias")
    faltan = list(Avance.objects.using(db).filter(indicador_programado__isnull=True)
                  .select_related("seguimiento__proyecto", "indicador"))
    if not faltan:
        return
    programados = {(p.proyecto_id, p.indicador_id): p.pk for p in Programado.objects.using(db)}
    sin = sorted((a.seguimiento.proyecto.bpin, a.seguimiento.vigencia, a.seguimiento.mes,
                  a.seguimiento.vigencia_programada, a.indicador.codigo if a.indicador else "sin indicador")
                 for a in faltan if (a.seguimiento.proyecto_id, a.indicador_id) not in programados)
    if sin:
        lineas = "\n".join(f"  BPIN {b}, {m}/{v}, programada {p}, indicador {c}" for b, v, m, p, c in sin)
        raise RuntimeError(f"{len(sin)} avance(s) sin su indicador en el listado del proyecto. Programe el "
                           f"indicador o quite el avance y vuelva a migrar:\n{lineas}")
    for a in faltan:
        Avance.objects.using(db).filter(pk=a.pk).update(
            indicador_programado_id=programados[(a.seguimiento.proyecto_id, a.indicador_id)])
    if schema_editor.connection.vendor == "postgresql":
        # Las llaves se revisan al final de la transaccion; sin esto, el ALTER TABLE de abajo falla con
        # "pending trigger events" por las filas que se acaban de cambiar
        with schema_editor.connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0031_datos_avance_indicador_programado"),
    ]

    operations = [
        migrations.RunPython(llenar_los_que_falten, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="avanceindicadorregalias",
            name="avance_indicador_regalias_unico",
        ),
        migrations.RemoveField(model_name="avanceindicadorregalias", name="indicador"),
        migrations.AlterField(
            model_name="avanceindicadorregalias",
            name="indicador_programado",
            field=models.ForeignKey(on_delete=django.db.models.deletion.RESTRICT, related_name="avances",
                                    to="regalias.programacionindicadorregalias", verbose_name="Indicador programado"),
        ),
        migrations.AddConstraint(
            model_name="avanceindicadorregalias",
            constraint=models.UniqueConstraint(fields=("seguimiento", "indicador_programado"),
                                               name="avance_indicador_regalias_unico"),
        ),
        migrations.AlterModelOptions(
            name="avanceindicadorregalias",
            options={"ordering": ("seguimiento", "indicador_programado__indicador__codigo"),
                     "verbose_name": "Avance de un indicador", "verbose_name_plural": "Avances de los indicadores"},
        ),
    ]
