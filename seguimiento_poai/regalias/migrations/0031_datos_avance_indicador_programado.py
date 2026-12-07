"""El avance amarrado al listado de indicadores del proyecto (7/12/2026): cada avance que ya habia queda con el
indicador programado de su proyecto (el del seguimiento) y su indicador del catalogo.

Si un avance no tiene ese indicador en el listado del proyecto, la migracion se detiene y dice cuales: no
inventa el indicador programado (su meta total y si acumula los define quien programa). En la base local del
7/12/2026 no habia ninguno; en produccion se revisa antes de desplegar."""
from django.db import migrations


def sin_indicador_programado(apps, db):
    """[(bpin, vigencia, mes, programada, codigo del indicador)] de los avances cuyo indicador no esta en el
    listado de su proyecto."""
    Avance = apps.get_model("regalias", "AvanceIndicadorRegalias")
    Programado = apps.get_model("regalias", "ProgramacionIndicadorRegalias")
    listado = set(Programado.objects.using(db).values_list("proyecto_id", "indicador_id"))
    faltan = []
    for a in Avance.objects.using(db).select_related("seguimiento__proyecto", "indicador"):
        s = a.seguimiento
        if (s.proyecto_id, a.indicador_id) not in listado:
            faltan.append((s.proyecto.bpin, s.vigencia, s.mes, s.vigencia_programada, a.indicador.codigo))
    return sorted(faltan)


def pasar(apps, schema_editor):
    db = schema_editor.connection.alias
    faltan = sin_indicador_programado(apps, db)
    if faltan:
        lineas = "\n".join(f"  BPIN {b}, {m}/{v}, programada {p}, indicador {c}" for b, v, m, p, c in faltan)
        raise RuntimeError(f"{len(faltan)} avance(s) sin su indicador en el listado del proyecto. Programe el "
                           f"indicador o quite el avance y vuelva a migrar:\n{lineas}")
    Avance = apps.get_model("regalias", "AvanceIndicadorRegalias")
    Programado = apps.get_model("regalias", "ProgramacionIndicadorRegalias")
    programados = {(p.proyecto_id, p.indicador_id): p.pk for p in Programado.objects.using(db)}
    for a in Avance.objects.using(db).filter(indicador_programado__isnull=True).select_related("seguimiento"):
        Avance.objects.using(db).filter(pk=a.pk).update(
            indicador_programado_id=programados[(a.seguimiento.proyecto_id, a.indicador_id)])


def devolver(apps, schema_editor):
    db = schema_editor.connection.alias
    Avance = apps.get_model("regalias", "AvanceIndicadorRegalias")
    for a in Avance.objects.using(db).select_related("indicador_programado"):
        Avance.objects.using(db).filter(pk=a.pk).update(indicador_id=a.indicador_programado.indicador_id,
                                                        indicador_programado=None)


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0030_avance_indicador_programado"),
    ]

    operations = [
        migrations.RunPython(pasar, devolver),
    ]
