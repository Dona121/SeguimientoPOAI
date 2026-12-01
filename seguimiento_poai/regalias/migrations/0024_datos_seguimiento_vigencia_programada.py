"""Seguimiento fisico (1/12/2026), datos: la vigencia programada de los seguimientos que ya habia (en
produccion no habia ninguno). Entre las vigencias en que estan programados sus indicadores: la del
reporte si esta, si no la mas reciente anterior a ella, si no la mas reciente. Sin programacion, la del
reporte."""
from django.db import migrations


def elegir(vigencia_reporte, programadas):
    """La vigencia programada para un seguimiento de `vigencia_reporte`, entre `programadas`."""
    if not programadas or vigencia_reporte in programadas:
        return vigencia_reporte
    anteriores = [v for v in programadas if v < vigencia_reporte]
    return max(anteriores) if anteriores else max(programadas)


def llenar(apps, schema_editor):
    Seguimiento = apps.get_model("regalias", "SeguimientoFisicoRegalias")
    Programacion = apps.get_model("regalias", "ProgramacionFisicaRegalias")
    for s in Seguimiento.objects.filter(vigencia_programada__isnull=True):
        indicadores = list(s.avances.values_list("indicador_id", flat=True))
        programadas = set(Programacion.objects.filter(proyecto_id=s.proyecto_id, indicador_id__in=indicadores)
                          .values_list("vigencia", flat=True))
        s.vigencia_programada = elegir(s.vigencia, programadas)
        s.save(update_fields=["vigencia_programada"])


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0023_seguimiento_vigencia_programada"),
    ]

    operations = [
        migrations.RunPython(llenar, migrations.RunPython.noop),
    ]
