"""Que se toma del .env local (revision de codigo, 5/12/2026).

El .env local trae las credenciales de produccion: la base de Supabase y el bucket. Hasta el 5/12/2026
settings llamaba load_dotenv() y las cargaba siempre, asi que un runserver, un shell o un script sin
DATABASE_URL propia escribia en produccion. Ahora del .env se toma todo menos esas credenciales, salvo con
USAR_PRODUCCION=si en el entorno; sin ellas, la base es la sqlite local y los archivos van a media/.

Lo que ya esta en el entorno manda, como con load_dotenv: en Railway las credenciales vienen de ahi (no
hay .env), y los scripts de respaldo y de consulta las cargan a proposito desde el .env antes de arrancar
Django.
"""
CREDENCIALES_DE_PRODUCCION = ("DATABASE_URL", "SUPABASE_S3_ACCESS_KEY", "SUPABASE_S3_SECRET_KEY")


def con_produccion(entorno):
    return entorno.get("USAR_PRODUCCION", "").strip().lower() in ("si", "sí", "1", "true")


def a_cargar(del_archivo, entorno):
    """Lo del .env (`del_archivo`) que pasa al entorno: lo que el entorno no tiene ya, y las credenciales de
    produccion solo con USAR_PRODUCCION=si."""
    produccion = con_produccion(entorno)
    return {clave: valor for clave, valor in del_archivo.items()
            if valor is not None and clave not in entorno
            and (produccion or clave not in CREDENCIALES_DE_PRODUCCION)}
