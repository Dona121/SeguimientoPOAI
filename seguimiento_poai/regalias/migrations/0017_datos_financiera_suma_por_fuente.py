"""La programacion financiera de regalias sin producto (30/11/2026), paso 1: el equipo determino que
el producto no hace falta. Lo que una fuente tenia en varios productos (mismo proyecto, vigencia y
entidad aportante) queda en una sola fila con la suma; el total del proyecto y sus valores por
clasificacion no cambian. El paso 2 (0018) quita el campo.

No se puede deshacer: el producto de cada valor queda en la copia de la base sacada antes de subir.
"""
from django.db import migrations
from django.utils import timezone


def sumar_por_fuente(filas):
    """filas: [(pk, proyecto, vigencia, entidad aportante, fuente, valor)].

    Devuelve ({pk: suma} de la fila que queda en cada grupo con varias, [pk] de las que se borran).
    Queda la de menor pk; un grupo de una sola fila no se toca."""
    grupos = {}
    for pk, proyecto, vigencia, entidad, fuente, valor in sorted(filas, key=lambda f: f[0]):
        grupos.setdefault((proyecto, vigencia, entidad, fuente), []).append((pk, valor))
    queda, borrar = {}, []
    for del_grupo in grupos.values():
        if len(del_grupo) > 1:
            queda[del_grupo[0][0]] = sum(valor for _, valor in del_grupo)
            borrar += [pk for pk, _ in del_grupo[1:]]
    return queda, borrar


def sumar(apps, schema_editor):
    Programacion = apps.get_model("regalias", "ProgramacionFinancieraRegalias")
    queda, borrar = sumar_por_fuente(Programacion.objects.values_list(
        "pk", "proyecto_id", "vigencia", "entidad_aportante_id", "fuente_id", "valor"))
    Programacion.objects.filter(pk__in=borrar).delete()
    ahora = timezone.now()
    for pk, suma in queda.items():
        Programacion.objects.filter(pk=pk).update(valor=suma, fecha_actualizacion=ahora)


class Migration(migrations.Migration):

    dependencies = [
        ("regalias", "0016_fuente_unica_sin_fuente_sgr"),
    ]

    operations = [
        migrations.RunPython(sumar),
    ]
