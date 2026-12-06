"""Registra en el catalogo los municipios de otros departamentos que traen los proyectos de regalias, con su
departamento, y los vincula a esos proyectos. Listado aprobado por el usuario el 6/12/2026.

La importacion de la matriz de regalias (28/11/2026) solo vinculo los municipios que ya estaban en el
catalogo: los 26 de Sucre, "Todo el departamento", Barranquilla, Garzon y San Andres. Los demas quedaron
solo en el comentario "Datos de la matriz anterior" de 35 proyectos de la hoja de municipios, 24 de ellos
sin ningun municipio. Ademas Barranquilla, Garzon y San Andres tenian a Sucre como departamento.

Nombres y departamentos: los de la DIVIPOLA del DANE (datos.gov.co, conjunto gdxc-w37w), con el codigo al
lado para cotejarlos. Los nombres que existen en varios departamentos se resolvieron con el nombre del
proyecto: San Andres es la isla en los cuatro proyectos, Cienaga la de Magdalena, La Paz y El Paso los del
Cesar, Morales, Santa Catalina y Valencia los de Bolivar y Cordoba. La region es la del Sistema General de
Regalias, como la trae el PIIP.

No es una migracion ni una carga: se corre una vez en cada base. Desde entonces el catalogo de municipios y
departamentos se lleva en el admin (pedido del usuario: el aplicativo es el lugar de registro).

    uv run python herramientas/registrar_municipios_dane.py                        # muestra lo que haria
    uv run python herramientas/registrar_municipios_dane.py --aplicar              # escribe
    uv run python herramientas/registrar_municipios_dane.py --aplicar --usuario X  # el historial queda a nombre de X

Sin USAR_PRODUCCION=si va contra la sqlite local. Sin --aplicar hace todo dentro de una transaccion y la
deshace, asi que lo que muestra es exactamente lo que escribiria. Se puede repetir: lo que ya esta no se
vuelve a tocar. No quita municipios de ningun proyecto ni borra nada. Lo que agrega a un proyecto queda en su
historial de cambios, como una edicion.
"""
import os
import sys
import unicodedata

# (departamento, region): la region del Sistema General de Regalias
DEPARTAMENTOS = [
    ("Sucre", "Caribe"),
    ("Atlántico", "Caribe"),
    ("Bolívar", "Caribe"),
    ("Córdoba", "Caribe"),
    ("Magdalena", "Caribe"),
    ("Cesar", "Caribe"),
    ("La Guajira", "Caribe"),
    ("Archipiélago de San Andrés, Providencia y Santa Catalina", "Caribe"),
    ("Antioquia", "Eje Cafetero"),
    ("Caldas", "Eje Cafetero"),
    ("Valle del Cauca", "Pacífico"),
    ("Chocó", "Pacífico"),
    ("Bogotá, D.C.", "Centro Oriente"),
    ("Cundinamarca", "Centro Oriente"),
    ("Boyacá", "Centro Oriente"),
    ("Amazonas", "Centro Sur"),
    ("Huila", "Centro Sur"),
]

# departamento -> [(codigo DANE, nombre)]. "Todo el departamento de Sucre" no es un municipio del DANE: es el
# que usan los proyectos que cubren el departamento entero.
MUNICIPIOS = {
    "Sucre": [
        ("70110", "Buenavista"), ("70124", "Caimito"), ("70230", "Chalán"), ("70204", "Colosó"),
        ("70215", "Corozal"), ("70221", "Coveñas"), ("70233", "El Roble"), ("70235", "Galeras"),
        ("70265", "Guaranda"), ("70400", "La Unión"), ("70418", "Los Palmitos"), ("70429", "Majagual"),
        ("70473", "Morroa"), ("70508", "Ovejas"), ("70523", "Palmito"), ("70670", "Sampués"),
        ("70678", "San Benito Abad"), ("70702", "San Juan de Betulia"), ("70708", "San Marcos"),
        ("70713", "San Onofre"), ("70717", "San Pedro"), ("70742", "San Luis de Sincé"),
        ("70820", "Santiago de Tolú"), ("70823", "San José de Toluviejo"), ("70001", "Sincelejo"),
        ("70771", "Sucre"), ("", "Todo el departamento de Sucre"),
    ],
    "Atlántico": [
        ("08001", "Barranquilla"), ("08573", "Puerto Colombia"), ("08549", "Piojó"), ("08372", "Juan de Acosta"),
        ("08832", "Tubará"),
    ],
    "Bolívar": [
        ("13001", "Cartagena de Indias"), ("13430", "Magangué"), ("13006", "Achí"), ("13052", "Arjona"),
        ("13222", "Clemencia"), ("13673", "Santa Catalina"), ("13667", "San Martín de Loba"),
        ("13468", "Santa Cruz de Mompox"), ("13473", "Morales"),
    ],
    "Córdoba": [
        ("23001", "Montería"), ("23162", "Cereté"), ("23419", "Los Córdobas"), ("23807", "Tierralta"),
        ("23417", "Lorica"), ("23855", "Valencia"), ("23672", "San Antero"), ("23182", "Chinú"),
        ("23500", "Moñitos"), ("23574", "Puerto Escondido"), ("23675", "San Bernardo del Viento"),
        ("23300", "Cotorra"), ("23068", "Ayapel"), ("23555", "Planeta Rica"),
    ],
    "Magdalena": [
        ("47001", "Santa Marta"), ("47189", "Ciénaga"), ("47570", "Puebloviejo"), ("47745", "Sitionuevo"),
        ("47980", "Zona Bananera"), ("47288", "Fundación"), ("47555", "Plato"),
    ],
    "Cesar": [
        ("20001", "Valledupar"), ("20175", "Chimichagua"), ("20250", "El Paso"), ("20295", "Gamarra"),
        ("20621", "La Paz"), ("20178", "Chiriguaná"), ("20570", "Pueblo Bello"), ("20011", "Aguachica"),
        ("20228", "Curumaní"), ("20443", "Manaure Balcón del Cesar"),
    ],
    "La Guajira": [("44001", "Riohacha"), ("44090", "Dibulla")],
    "Archipiélago de San Andrés, Providencia y Santa Catalina": [("88001", "San Andrés")],
    "Antioquia": [("05001", "Medellín")],
    "Caldas": [("17001", "Manizales")],
    "Valle del Cauca": [("76001", "Santiago de Cali"), ("76520", "Palmira")],
    "Chocó": [("27810", "Unión Panamericana")],
    "Bogotá, D.C.": [("11001", "Bogotá, D.C.")],
    "Cundinamarca": [("25175", "Chía")],
    "Boyacá": [("15407", "Villa de Leyva")],
    "Amazonas": [("91001", "Leticia")],
    "Huila": [("41298", "Garzón")],
}

# Otros nombres con los que un municipio ya puede estar en el catalogo, ademas de las diferencias de
# mayusculas y tildes (esas se reconocen solas). Son los de la migracion 0014 de siifweb: en produccion se
# cambiaron a mano, pero una base que sale de las migraciones los tiene asi
OTROS_NOMBRES = {
    "Palmito": ["San Antonio de Palmito"],
    "San José de Toluviejo": ["Toluviejo"],
    "Todo el departamento de Sucre": ["Todo el departamento"],
}

# Los municipios de la matriz de cada proyecto, con el nombre del catalogo (el texto original esta en el
# comentario "Datos de la matriz anterior" del proyecto)
PROYECTOS = {
    "2019000100011": ["Chía"],
    "2019000100012": ["Santiago de Cali"],
    "2019000100021": ["Cartagena de Indias"],
    "2019000100026": ["Medellín", "San Andrés", "Leticia", "Bogotá, D.C.", "Palmira", "Manizales"],
    "2019000100035": ["Manizales"],
    "2019000100037": ["Cartagena de Indias", "Sincelejo", "Valledupar"],
    "2019000100045": ["Medellín"],
    "2019000100064": ["Chimichagua", "El Paso", "Gamarra", "La Paz", "Valledupar", "Chiriguaná", "Pueblo Bello",
        "Aguachica", "Curumaní"],
    "2020000100001": ["Achí", "Magangué", "Arjona"],
    "2020000100002": ["Cartagena de Indias"],
    "2020000100005": ["Puerto Colombia"],
    "2020000100022": ["Cartagena de Indias", "Caimito", "Guaranda", "San Juan de Betulia", "Santiago de Tolú",
        "Ciénaga", "Majagual"],
    "2020000100023": ["Cartagena de Indias", "Santiago de Tolú", "Coveñas"],
    "2020000100036": ["Santa Marta", "Puebloviejo"],
    "2020000100055": ["Ayapel", "Unión Panamericana", "San Marcos", "Majagual"],
    "2020000100065": ["Santa Marta", "Puerto Colombia", "Sitionuevo", "San Andrés", "Piojó", "Barranquilla",
        "Juan de Acosta", "Tubará", "Ciénaga", "Puebloviejo"],
    "2020000100322": ["Cereté", "Pueblo Bello", "Aguachica", "Los Córdobas", "Montería",
        "Manaure Balcón del Cesar", "Tierralta", "Lorica", "Valledupar"],
    "2020000100325": ["Barranquilla", "Cartagena de Indias"],
    "2020000100345": ["Santiago de Cali"],
    "2020000100362": ["Santa Marta", "Cartagena de Indias"],
    "2020000100364": ["Cartagena de Indias"],
    "2020000100372": ["Clemencia", "Cartagena de Indias", "Santa Catalina", "Sincelejo"],
    "2020000100380": ["Tierralta", "Valencia"],
    "2020000100391": ["Medellín"],
    "2020000100417": ["Dibulla", "Riohacha", "Santa Marta", "Zona Bananera"],
    "2020000100427": ["Cartagena de Indias", "San Martín de Loba"],
    "2020000100778": ["Medellín"],
    "2021000100003": ["Manizales", "Bogotá, D.C.", "Palmira", "Medellín", "San Andrés"],
    "2021000100004": ["Chía"],
    "2021000100005": ["Montería"],
    "2021000100033": ["Cartagena de Indias"],
    "2021000100052": ["San Antero", "Guaranda", "Chinú", "Montería", "Sincelejo", "Moñitos", "Cereté",
        "Los Córdobas", "Puerto Escondido", "Sucre", "San Bernardo del Viento", "Majagual"],
    "2021000100078": ["Cotorra", "Montería", "Santa Marta", "Cereté", "Fundación", "Plato"],
    "2021000100535": ["Santa Cruz de Mompox", "Planeta Rica", "San Benito Abad", "Ayapel", "San Marcos",
        "Montería", "Morales", "Magangué", "Sucre"],
    "2023000100050": ["Bogotá, D.C.", "Villa de Leyva"],
}


def clave(nombre):
    """Mayusculas, sin tildes y con espacios simples, como regalias.lectura.normalizar."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", nombre or "") if not unicodedata.combining(c))
    return " ".join(sin_tildes.upper().split())


def registrar(aplicar=False, usuario=None):
    """Hace los cambios y devuelve el informe, una linea por cambio. Sin aplicar, los deshace al final."""
    from django.db import transaction

    from regalias import servicios
    from regalias.models import CambioProyectoRegalias, ProyectoRegalias
    from siifweb.models import Departamento, Municipio

    informe = []
    with transaction.atomic():
        # 1. Departamentos
        existentes = {clave(d.nombre): d for d in Departamento.objects.all()}
        departamentos = {}
        for nombre, region in DEPARTAMENTOS:
            d = existentes.get(clave(nombre))
            if d is None:
                d = Departamento.objects.create(nombre=nombre, region=region)
                informe.append(f"Departamento nuevo: {nombre} ({region})")
            else:
                campos = []
                if d.nombre != nombre:
                    informe.append(f"Departamento renombrado: {d.nombre} -> {nombre}")
                    d.nombre = nombre
                    campos.append("nombre")
                if not d.region:
                    informe.append(f"Region de {nombre}: {region}")
                    d.region = region
                    campos.append("region")
                elif d.region != region:
                    informe.append(f"Aviso: {nombre} tiene la region {d.region}, no {region}; no se cambia")
                if campos:
                    d.save(update_fields=[*campos, "fecha_actualizacion"])
            departamentos[nombre] = d

        # 2. Municipios: los que estan se reconocen por el nombre sin mayusculas ni tildes
        por_clave = {clave(m.nombre): m for m in Municipio.objects.select_related("departamento")}
        usados = set()
        for depto, lista in MUNICIPIOS.items():
            d = departamentos[depto]
            for _codigo, nombre in lista:
                m = next((por_clave[c] for c in map(clave, [nombre, *OTROS_NOMBRES.get(nombre, [])])
                          if c in por_clave), None)
                if m is None:
                    m = Municipio.objects.create(nombre=nombre, departamento=d)
                    informe.append(f"Municipio nuevo: {nombre} ({depto})")
                else:
                    campos = []
                    if m.nombre != nombre:
                        informe.append(f"Municipio renombrado: {m.nombre} -> {nombre}")
                        m.nombre = nombre
                        campos.append("nombre")
                    if m.departamento_id != d.pk:
                        informe.append(f"Departamento de {nombre}: {m.departamento or 'sin departamento'} -> {depto}")
                        m.departamento = d
                        campos.append("departamento")
                    if campos:
                        m.save(update_fields=[*campos, "fecha_actualizacion"])
                usados.add(m.pk)
        for m in Municipio.objects.exclude(pk__in=usados).order_by("nombre"):
            informe.append(f"Aviso: {m.nombre} esta en el catalogo y no en el listado; no se toca")

        # 3. Los municipios de la matriz en sus proyectos: solo se agregan los que faltan
        catalogo = {m.nombre: m for m in Municipio.objects.all()}
        for bpin, nombres in PROYECTOS.items():
            proyecto = ProyectoRegalias.objects.filter(bpin=bpin).first()
            if proyecto is None:
                informe.append(f"Aviso: el proyecto {bpin} no esta; no se vincula")
                continue
            actuales = set(proyecto.municipios.values_list("pk", flat=True))
            faltan = [catalogo[n] for n in nombres if catalogo[n].pk not in actuales]
            if not faltan:
                continue
            antes = servicios.foto(proyecto)
            proyecto.municipios.add(*faltan)
            servicios.registrar_cambios(proyecto, antes, servicios.foto(proyecto), usuario=usuario,
                                        origen=CambioProyectoRegalias.Origen.EDICION)
            informe.append(f"Proyecto {bpin}: se agregan {', '.join(m.nombre for m in faltan)}")

        if not aplicar:
            transaction.set_rollback(True)
    return informe


def main():
    import argparse

    import django

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--aplicar", action="store_true", help="escribe los cambios (sin esto solo los muestra)")
    parser.add_argument("--usuario", help="nombre de usuario del admin a cuyo nombre queda el historial")
    args = parser.parse_args()

    # La carpeta de la app, para importar config
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    os.environ.setdefault("SECRET_KEY", "solo-local")
    django.setup()

    from django.conf import settings
    from django.contrib.auth import get_user_model

    base = settings.DATABASES["default"]
    print(f"Base: {base.get('HOST') or base['NAME']}")
    usuario = None
    if args.usuario:
        usuario = get_user_model().objects.filter(username=args.usuario).first()
        if usuario is None:
            sys.exit(f"No existe el usuario {args.usuario}")
    informe = registrar(aplicar=args.aplicar, usuario=usuario)
    print("\n".join(informe) or "Nada que cambiar: el catalogo y los proyectos ya estan al dia.")
    nuevos = sum(1 for linea in informe if linea.startswith("Municipio nuevo"))
    proyectos = sum(1 for linea in informe if linea.startswith("Proyecto "))
    print(f"\n{nuevos} municipios nuevos, {proyectos} proyectos con municipios agregados.")
    print("Cambios escritos." if args.aplicar else "No se escribio nada: para escribir, --aplicar.")


if __name__ == "__main__":
    main()
