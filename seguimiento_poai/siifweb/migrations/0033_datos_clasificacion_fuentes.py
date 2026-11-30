"""Las clasificaciones de las fuentes SIIFWEB y las que ya tiene el equipo (29/11/2026).

Las fuentes de "ClasificacionFuentesSiifweb.xlsx" (tabla del reporte de ejecucion de gastos de enero
a septiembre de 2026): 72 fuentes en seis clasificaciones. "CRÉDITO" se crea aunque ninguna la tenga
todavia. Las demas fuentes quedan sin clasificar: el equipo las clasifica en el admin. Una fuente que
no este en la base no se crea (la trae el cargue de SIIFWEB).
"""
from django.db import migrations

CLASIFICACIONES = ["ICDE", "ICLD", "SGP EDUCACION", "SGP SALUD", "SGP APSB", "COFINANCIACIÓN NACIÓN", "CRÉDITO"]

# (codigo de la fuente en SIIFWEB, clasificacion)
FUENTES = [
    ('1', 'ICLD'),
    ('3', 'SGP EDUCACION'),
    ('6', 'SGP SALUD'),
    ('7', 'COFINANCIACIÓN NACIÓN'),
    ('9', 'COFINANCIACIÓN NACIÓN'),
    ('10', 'SGP SALUD'),
    ('11', 'SGP APSB'),
    ('17', 'ICLD'),
    ('19', 'SGP SALUD'),
    ('24', 'SGP EDUCACION'),
    ('33', 'ICDE'),
    ('34', 'ICLD'),
    ('35', 'ICDE'),
    ('38', 'ICLD'),
    ('41', 'COFINANCIACIÓN NACIÓN'),
    ('43', 'SGP EDUCACION'),
    ('44', 'SGP EDUCACION'),
    ('52', 'ICLD'),
    ('54', 'ICDE'),
    ('55', 'ICDE'),
    ('56', 'ICDE'),
    ('57', 'ICDE'),
    ('58', 'ICDE'),
    ('59', 'ICDE'),
    ('60', 'ICDE'),
    ('63', 'ICDE'),
    ('64', 'ICDE'),
    ('65', 'ICLD'),
    ('66', 'ICDE'),
    ('67', 'ICDE'),
    ('68', 'ICDE'),
    ('71', 'ICDE'),
    ('76', 'ICDE'),
    ('82', 'ICDE'),
    ('89', 'ICDE'),
    ('90', 'ICDE'),
    ('91', 'ICDE'),
    ('94', 'ICDE'),
    ('96', 'ICDE'),
    ('98', 'ICDE'),
    ('100', 'ICDE'),
    ('101', 'ICDE'),
    ('103', 'ICDE'),
    ('105', 'ICDE'),
    ('107', 'ICDE'),
    ('108', 'ICDE'),
    ('110', 'ICDE'),
    ('112', 'ICDE'),
    ('113', 'SGP SALUD'),
    ('114', 'ICDE'),
    ('115', 'ICLD'),
    ('121', 'ICDE'),
    ('122', 'ICDE'),
    ('123', 'COFINANCIACIÓN NACIÓN'),
    ('125', 'ICDE'),
    ('127', 'ICDE'),
    ('128', 'ICDE'),
    ('129', 'ICDE'),
    ('130', 'ICDE'),
    ('131', 'ICDE'),
    ('132', 'ICDE'),
    ('143', 'ICDE'),
    ('144', 'ICDE'),
    ('145', 'SGP EDUCACION'),
    ('151', 'ICLD'),
    ('152', 'COFINANCIACIÓN NACIÓN'),
    ('154', 'COFINANCIACIÓN NACIÓN'),
    ('155', 'COFINANCIACIÓN NACIÓN'),
    ('157', 'COFINANCIACIÓN NACIÓN'),
    ('158', 'SGP SALUD'),
    ('159', 'SGP EDUCACION'),
    ('160', 'ICDE'),
]


def clasificar(apps, schema_editor):
    Clasificacion = apps.get_model("siifweb", "ClasificacionFuenteSiifweb")
    Fuente = apps.get_model("siifweb", "Fuente")
    clases = {n: Clasificacion.objects.get_or_create(nombre=n)[0] for n in CLASIFICACIONES}
    for codigo, clase in FUENTES:
        Fuente.objects.filter(codigo=codigo, tipo="siifweb", clasificacion_siifweb__isnull=True).update(
            clasificacion_siifweb=clases[clase])


def desclasificar(apps, schema_editor):
    apps.get_model("siifweb", "Fuente").objects.update(clasificacion_siifweb=None)
    apps.get_model("siifweb", "ClasificacionFuenteSiifweb").objects.filter(nombre__in=CLASIFICACIONES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("siifweb", "0032_fuente_unica_con_tipo"),
    ]

    operations = [
        migrations.RunPython(clasificar, desclasificar),
    ]
