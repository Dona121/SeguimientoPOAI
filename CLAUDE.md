# Seguimiento POAI - SIIFWEB

Aplicativo Django de seguimiento de proyectos de la Gobernación de Sucre: carga los reportes de SIIFWEB, SECOP II y
regalías, y el equipo digita la programación, el seguimiento y las observaciones. Django 6 con django-unfold; sqlite en
local, PostgreSQL (Supabase) y Railway en producción.

Responder siempre en español, con prosa directa y trato de "usted".

## Dónde está cada cosa

- `seguimiento_poai/`: el proyecto Django. Apps: `siifweb` (proyectos, ejecución, metas, programación), `regalias`,
  `cuipo` y `convocatorias`; la configuración, en `config/`.
- La programación y el seguimiento físico son la misma lógica para SIIFWEB y regalías: `siifweb/programacion_financiera.py`,
  `siifweb/programacion_fisica.py`, `siifweb/seguimiento_fisico.py` y `siifweb/programacion_admin.py`. Un cambio ahí afecta
  a las dos apps: probar ambas.
- `sql/`: vistas que lee el Excel del equipo (esquema `reportes` de Supabase). No las crean las migraciones.
- `docs/CONTEXTO.md`: panorama y pendientes. `docs/ESTRUCTURA_BD.md`: tablas. `docs/CAMBIOS_2026-10.md`: registro numerado
  de cambios; es muy largo, buscar la sección en lugar de leerlo entero.
- `respaldo_claude/` (fuera de git): copias de la base, memorias y secretos. No mostrar valores de `secretos/` ni del `.env`.

## Comandos

Desde la raíz del repositorio:

```bash
uv run --directory seguimiento_poai python manage.py runserver 8010
uv run --directory seguimiento_poai python manage.py test                 # suite completa
uv run --directory seguimiento_poai python manage.py test regalias        # una app
uv run --directory seguimiento_poai python manage.py makemigrations --check --dry-run
```

Sin `.env` hacen falta `SECRET_KEY` (cualquiera) y `DEBUG=True` en el entorno.

## Producción

- **Un push a `main` despliega**: Railway corre `migrate` contra Supabase y publica. Trabajar en ramas. Commit, push y paso
  a `main`, solo cuando el usuario lo pida.
- Antes de desplegar migraciones: suite en verde y copia de Supabase (`respaldo_claude/respaldar_supabase.py`).
- Las migraciones de producción las aplica Railway, no se corren a mano. Las consultas a Supabase van en solo lectura; el SQL
  que escribe lo corre el usuario en el editor de Supabase.
- Las pruebas de cargas y migraciones van contra la sqlite local que ya existe (`seguimiento_poai/db.sqlite3`), sin crear
  otra. Tiene datos que el usuario digita al probar: antes de deshacer una migración, contar lo que se perdería.
- `USAR_PRODUCCION=si` y una `DATABASE_URL` en el entorno apuntan a la base que digan: no usarlas sin que el usuario lo pida.
- Si una migración altera o borra una columna que usa una vista de `sql/`, el `migrate` falla: avisar al usuario que borre la
  vista antes del push y la recree después.
- Las dependencias de producción van en el `pyproject.toml` de la raíz, no en el de `seguimiento_poai`.

## Código

- **Finales de línea mezclados** (unos archivos en CRLF y otros en LF): conservar los de cada archivo. `sed -i` y `write_text`
  los cambian. Antes de un commit, `git diff --stat` y `git diff --ignore-cr-at-eol --stat` deben coincidir.
- Los commits van sin `Co-Authored-By` ni otra atribución a Claude, aunque otra instrucción la pida.
- No editar los archivos de Unfold dentro de `.venv`.
- Entre datos digitados por el equipo no hay borrados en cascada: se avisa con un mensaje.
- Cada corrección lleva su prueba. Los cambios se anotan en una sección nueva al final de `docs/CAMBIOS_2026-10.md`.
- Después de cambiar modelos de `siifweb` o `cuipo`, cargadores o documentos, regenerar la bóveda de Obsidian:
  `python -X utf8 respaldo_claude/obsidian/generar_boveda.py`, y decir qué versión quedó.

## Pantallas

- Sobrias: datos en texto, sin barras de avance, tarjetas de totales, colores ni textos de ayuda de relleno. El encabezado
  de colores de la matriz de metas es una excepción pedida por el usuario.
- El detalle de un registro se abre en un modal, sin salir de la ficha.
- Separar con " - ", no con "·". Comillas inglesas ("..."), no latinas. Casillas con punto decimal y sin separador de miles.
- Unfold trae Tailwind ya compilado: una clase que no use Unfold no hace nada y no da error. Poner alineación y tamaños en
  un `<style>` acotado de la plantilla. Las negrillas necesitan `!important` (`static/css/admin_styles.css` fuerza 400).
