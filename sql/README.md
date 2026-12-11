# Reportes de Excel por ODBC: las vistas del esquema `reportes`

El equipo tiene reportes en Excel conectados por ODBC a la base de datos de Supabase, para
verlos actualizados sin exportar nada del aplicativo. Esta carpeta guarda las consultas de esos
reportes, para que queden versionadas junto con el código y se actualicen cuando cambien los
modelos:

- `reportes.seguimiento_proyectos`: los proyectos de SIIFWEB (la mayor parte de este documento).
- `reportes.regalias_departamento`, `reportes.regalias_descentralizadas` y
  `reportes.regalias_municipios`: las tres hojas de la matriz de regalías (sección
  "Vistas de regalías").
- `reportes.regalias_indicadores` y `reportes.regalias_seguimiento_fisico`: los reportes
  "Indicadores proyectos regalías" y "Seguimiento físico de regalías" de la página Reportes, y
  `reportes.regalias_proyectos_indicadores`, una fila por proyecto con sus indicadores (sección
  "Vistas de los reportes de regalías").

## Archivos

| archivo | para qué |
|---|---|
| `vista_seguimiento_proyectos.sql` | **La que se usa.** La consulta de la vista `reportes.seguimiento_proyectos`: una fila por proyecto con los nombres de columna del reporte. Su encabezado resume cómo crearla. |
| `vista_regalias_departamento.sql`, `vista_regalias_descentralizadas.sql`, `vista_regalias_municipios.sql` | Las consultas de las tres vistas de regalías. |
| `vista_regalias_indicadores.sql`, `vista_regalias_seguimiento_fisico.sql` | Las consultas de las vistas de los dos reportes de regalías. |
| `vista_regalias_proyectos_indicadores.sql` | La consulta de la vista de proyectos con sus indicadores, una fila por proyecto. |
| `auditoria_consulta_original.sql` | La consulta que escribió el equipo en el SQL editor de Supabase, con correcciones menores y una nota de lo que se cambió y lo que no. Es de referencia (auditoría): no se usa para la vista. |
| `README.md` | Este documento. |

La prueba `seguimiento_poai/siifweb/tests/test_sql_reportes.py` lee los scripts y falla si
nombran una tabla o una columna que ya no existe en los modelos, o si una vista repite un nombre
de columna o tiene uno de más de 63 bytes. `seguimiento_poai/regalias/tests/test_vistas_regalias.py`
falla si la matriz de regalías o los dos reportes de regalías cambian sus columnas y las vistas no.

## Por qué una vista

Al principio el reporte unía las tablas en Power Query y cada actualización tomaba unos 10
minutos: Power Query trae las tablas completas y hace las uniones en el computador. Con la vista,
la base hace todo el trabajo y Excel solo recibe el resultado: unos 5 segundos para los 706
proyectos.

La vista no guarda datos: es una consulta guardada con nombre. Cada vez que Excel la lee, la
base la calcula con los datos del momento.

## Qué trae la vista

Una fila por proyecto (`siifweb_proyecto`). Cada bloque de información se suma o se agrupa por
proyecto **antes** de unirlo, así ninguna unión multiplica las filas.

| columnas | de dónde sale |
|---|---|
| DEPENDENCIA, BPIN, NOMBRE DEL PROYECTO | el proyecto y su dependencia responsable (POAI) |
| META VIGENCIA PROGRAMADA | la programación física del aplicativo: una línea por vigencia, meta del PDD y valor |
| META VIGENCIA FICHA PIIP | las metas por vigencia de la ficha PIIP (solo las distintas de cero): vigencia, indicador y meta |
| PROGRAMACIÓN FINANCIERA | la programación financiera del aplicativo: una línea por vigencia, fuente, meta del PDD y valor |
| VALOR PROGRAMADO | el total de la programación financiera, todas las vigencias |
| CLASIFICACIÓN | las clasificaciones del proyecto (POAI 2026, Recursos del Balance...) |
| VALOR CDP / RP / OBLIGACIÓN / PAGADO | la suma de las imputaciones del proyecto en todas las vigencias |
| ... VIGENCIA ACTUAL | lo mismo, solo los documentos de la vigencia del año en curso (hora de Colombia); cambia sola el 1 de enero |
| RADICADO, REGISTRADO y los 10 pasos del trámite | la casilla (verdadero/falso), su fecha y **SOPORTE ...: Sí / No** |
| TIEMPO DE EJECUCIÓN, MEDIDA DE TIEMPO, CONTRATACIÓN DIRECTA | campos del proyecto |
| CONTRATOS SIIFWEB | los contratos del historial de orden de gasto con imputación al proyecto |
| PROCESOS CONTRACTUALES SECOP II, CONTRATOS SECOP II | lo del reporte de SECOP II para el BPIN; los cancelados se incluyen con su estado |
| OBSERVACIONES | las observaciones del proyecto, con su fecha |
| AVISO LÍMITE DE CARACTERES DE EXCEL | qué columnas de texto pasan de 32.767 caracteres en ese proyecto |

Detalles que conviene saber:

- **Los valores totales mezclan vigencias** (2022 en adelante); por eso cada uno tiene al lado
  el de la vigencia actual. Lo que se le atribuye al proyecto sale de las imputaciones, no del
  valor de los documentos (ver `docs/CONCEPTOS_PRESUPUESTALES.md`).
- **Los soportes salen como Sí / No.** El archivo está en el almacenamiento privado del
  aplicativo y no se abre desde Excel.
- **Límite de Excel:** una celda admite máximo 32.767 caracteres. En los proyectos con muchos
  contratos o procesos (por ejemplo el 202500000028880, con más de 600 registros en SECOP II) la
  lista no se ve completa en Excel. La columna de aviso dice cuáles. Para ver el detalle completo,
  conviene una consulta aparte por BPIN.
- **Líneas:** en las listas cada elemento va en su línea; en contratos y procesos, separados por
  una línea en blanco. En Excel hay que tener **Ajustar texto** en esas columnas.
- **Uniones:** lo de SIIFWEB, la programación, la ficha PIIP y las observaciones se une por el id
  del proyecto. Lo de SECOP II se une por el texto del BPIN, porque la tabla de SECOP guarda
  siempre el BPIN pero a veces no tiene el proyecto enlazado.
- **Nombres de columna:** Postgres corta los nombres de más de 63 bytes y cada letra con tilde
  ocupa 2. Por eso dos nombres van sin el "DE" después de "ASIGNACIÓN".

## Crear la vista (primera vez)

En Supabase: **SQL Editor → New query**, con el usuario del panel.

1. Copie de `vista_seguimiento_proyectos.sql` todo lo que va **desde la línea que empieza con
   `with` hasta el final** (sin el encabezado de comentarios).
2. Ejecute, pegando la consulta donde se indica:

   ```sql
   create schema if not exists reportes;

   drop view if exists reportes.seguimiento_proyectos;

   create view reportes.seguimiento_proyectos as
   <la consulta>;
   ```

   El aviso de "security definer view" es normal: la vista lee las tablas con los permisos de
   quien la creó, y así el usuario de Excel no necesita permiso sobre las tablas.
3. Pruebe:

   ```sql
   select count(*) from reportes.seguimiento_proyectos;
   select * from reportes.seguimiento_proyectos limit 5;
   ```

## Usuario de solo lectura para Excel (una sola vez)

```sql
create role reporte_excel login password 'UNA-CLAVE-LARGA';
grant usage on schema reportes to reporte_excel;
grant select on reportes.seguimiento_proyectos to reporte_excel;
```

Ese usuario solo puede leer la vista: no ve las tablas del aplicativo ni puede cambiar nada.
Aunque alguien tenga el archivo de Excel con la conexión, no puede dañar la base. La clave no va
en este repositorio.

El esquema `reportes` no debe aparecer en **Project Settings → Data API → Exposed schemas**
(por defecto solo están `public` y `graphql_public`), para que la vista no quede publicada en la
API de Supabase.

## Conectar Excel

1. En Supabase, botón **Connect** → conexión **Session pooler**: anote el host y el puerto
   (5432).
2. Conexión ODBC con el controlador **PostgreSQL Unicode** (con el ANSI las tildes de los
   nombres se ven mal):
   - Server: el host del Session pooler
   - Port: 5432
   - Database: `postgres`
   - User: `reporte_excel.<id del proyecto>` (el id es lo que va después de `postgres.` en la
     cadena del Session pooler)
   - Password: la del usuario de solo lectura
   - SSL Mode: `require`
3. Excel: **Datos → Obtener datos → Desde otras fuentes → ODBC** → la conexión → **reportes →
   seguimiento_proyectos** → **Cargar**. Para actualizar: **Datos → Actualizar todo**.

La red debe permitir el puerto 5432: algunas redes (oficinas, wifi públicos) lo bloquean.

En Excel se puede renombrar, calcular, filtrar o quitar columnas (Power Query o fórmulas en la
tabla) sin tocar la vista; también escribir un SELECT propio sobre la vista en las opciones
avanzadas del ODBC. Si un paso de Power Query usa una columna y esa columna cambia de nombre en
la vista, el paso falla con "no se encontró la columna".

## Actualizar la vista

**Si el cambio solo altera el contenido** de las columnas (no su nombre, orden ni tipo de dato):

```sql
create or replace view reportes.seguimiento_proyectos as
<la consulta nueva>;
```

El permiso del usuario de Excel se mantiene.

**Si el cambio renombra, reordena, quita columnas o cambia su tipo**, Postgres no deja usar
`create or replace`. Hay que borrar y crear, en un solo bloque para que, si algo falla, la vista
anterior quede intacta (en ese caso, ejecutar `rollback;`):

```sql
begin;
drop view if exists reportes.seguimiento_proyectos;
create view reportes.seguimiento_proyectos as
<la consulta nueva>;
grant select on reportes.seguimiento_proyectos to reporte_excel;
commit;
```

Excel no se entera: mientras la vista se llame igual, la conexión sigue funcionando.

## Vistas de regalías

Desde el 2/12/2026 hay una vista por hoja de la matriz de regalías (la que descarga el
aplicativo, `regalias/excel.py`), una fila por proyecto:

| vista | hoja de la matriz | proyectos |
|---|---|---|
| `reportes.regalias_departamento` | MatrizSeguimientoEvaluacion | del departamento, sin cerrados ni desaprobados |
| `reportes.regalias_descentralizadas` | OtrosEjecutoresDescentralizadas | todos los de descentralizadas |
| `reportes.regalias_municipios` | OtrosEjecutoresMunicipios | todos los de municipios |

Cada una trae las columnas de su hoja, en el mismo orden y con los mismos valores, con estas
diferencias:

- **Sin las columnas de fórmula:** desempeño en el cronograma y en el costo, columna apoyo y
  columna apoyo 2, brecha físico - financiera, calificación de ejecución y, en el departamento,
  calificación información a tiempo (en descentralizadas esa se digita y sí va). El equipo las
  pone en Excel con las fórmulas de la matriz.
- **META PROGRAMADA, AVANCE META, CÓDIGO META PDD e INDICADORES NO FORMULADOS** van después de SECTOR. En el departamento
  reemplazan al INDICADOR DE PRODUCTO MGA.
  - META PROGRAMADA: la programación física, una línea por vigencia e indicador, por ejemplo
    `2022 - 240204100 - Vía terciaria mejorada - 39.96`.
  - AVANCE META: el seguimiento físico, una línea por reporte e indicador, por ejemplo
    `2024 - Junio - programada 2022 - 240204100 - Vía terciaria mejorada - 39.96`. Lleva la
    vigencia programada porque la mayoría de los reportes son sobre lo programado en otra
    vigencia.
  - CÓDIGO META PDD (desde el 7/12/2026): los códigos de las metas del plan de desarrollo que el
    equipo eligió para los indicadores del proyecto, uno por línea y sin repetir, por ejemplo
    `MT047`. Vacía si ningún indicador tiene meta PDD. Desde el 10/12/2026 un indicador puede tener
    varias: salen todas.
  - INDICADORES NO FORMULADOS (desde el 8/12/2026): los indicadores del proyecto con los que no se
    formuló, que se agregaron porque el proyecto también los cumple, uno por línea, por ejemplo
    `240204400 - Placa huella construida`. Vacía si todos son de la formulación.
- "DIAS DESDE LA FECHA DE SUSCRIPCIÓN HASTA LA FECHA DEL ACTA DE INICIO" se llama
  "DIAS DESDE LA SUSCRIPCIÓN HASTA LA FECHA DEL ACTA DE INICIO": el nombre de la matriz pasa de
  63 bytes.

Se crean y se actualizan como `seguimiento_proyectos` (secciones anteriores), cada una con su
nombre y su `grant select ... to reporte_excel`. En Excel se usa la misma conexión ODBC: las
vistas aparecen bajo `reportes`.

## Vistas de los reportes de regalías

Desde el 7/12/2026 (pedido del usuario) los dos reportes de regalías de la página Reportes también
están como vistas, con las mismas columnas en el mismo orden:

| vista | reporte | una fila por |
|---|---|---|
| `reportes.regalias_indicadores` | Indicadores proyectos regalías (`regalias/reporte_indicadores.py`) | indicador programado de cada proyecto; el proyecto sin indicadores, en una fila |
| `reportes.regalias_seguimiento_fisico` | Seguimiento físico de regalías (`regalias/reporte_seguimiento.py`) | indicador programado en cada vigencia y cada avance reportado sobre ella; el avance sobre una vigencia que ya no está programada sale con la meta vacía |

- Traen los proyectos de las tres hojas, en todos los estados, como los reportes. Al final llevan
  "Clasificación", que en el reporte es un filtro, para separar las hojas en Excel.
- El SQL no usa funciones propias de Postgres (el mes va con `case`), así que corre también en la
  sqlite local: al crearlas se compararon con los reportes del aplicativo, fila por fila y en el
  mismo orden (266 y 121 filas, iguales).
- Se crean como las demás, cada una con su `grant select ... to reporte_excel`.

`reportes.regalias_proyectos_indicadores` (pedido del usuario, 7/12/2026) no sigue un reporte: es una fila
por proyecto (las tres hojas, todos los estados) con BPIN, nombre, entidad o secretaría, entidad
ejecutora, municipios (desde el 11/12/2026, separados por coma y espacio), clasificación, estado, avance físico y
financiero, y lo físico en columnas de varias líneas:

| columna | una línea por | ejemplo |
|---|---|---|
| Productos | producto, sin repetir | `2402041: Vía terciaria mejorada` |
| Indicadores | indicador del listado | `240204100: Vía terciaria mejorada - Meta PDD: MT047 (240204100: Vía terciaria mejorada) - Principal - Formulado - Acumulativo - Meta total: 20`; con varias metas, `Metas PDD: MT047 (...), MT050 (...)` |
| Programación de los Indicadores | indicador y vigencia | `240204100 - 2025: 8` |
| Avance de los Indicadores | avance reportado | `240204100 - 2026 - Marzo (programada 2025): 3` |

- La coincidencia entre el código del indicador MGA del proyecto y el del indicador MGA de su meta PDD va
  en cuatro columnas: "Cuántos Coinciden MGA - PDD", "Cuáles Coinciden MGA - PDD"
  (`240204100: Vía terciaria mejorada - MT047`), "Cuántos No Coinciden MGA - PDD" y "Cuáles No Coinciden
  MGA - PDD" (`019905501: Archivos gestionados - MT040 (220101200: Documentos ...)`). Solo cuentan los
  indicadores con meta PDD; los demás salen con "Sin meta PDD" en Indicadores. Desde el 10/12/2026 se cuenta
  por cada par indicador - meta: un indicador con dos metas cuenta dos veces y puede coincidir con una y no
  con la otra.
- En las vistas de los dos reportes, "Código Meta PDD" lleva las metas del indicador separadas por comas
  (`MT047, MT050`) desde el 10/12/2026, como los reportes.
- "(programada ...)" solo cuando el avance es sobre lo programado en otra vigencia.
- "Tiene Evidencias" es verdadero o falso: si algún seguimiento físico del proyecto tiene una evidencia.
- "Enlaces de las Evidencias" (7/12/2026, con el bucket `media` ya público): una línea por evidencia,
  `2026 - Marzo - informe.pdf: https://<proyecto>.supabase.co/storage/v1/object/public/media/regalias/evidencias/...`.
  El enlace sale del proyecto de Supabase y del bucket de `config/settings.py`; si cambian, hay que cambiar la
  vista (la prueba lo avisa). Excel no vuelve vínculos varios enlaces en una celda: se copian.
- Los números van sin ceros de más (`trim_scale`) y sin redondear.
- Usa `chr(10)` y `trim_scale`, que son de Postgres: para correrla en la sqlite local hay que dárselas a
  sqlite. Así se comparó con los modelos al crearla: 226 proyectos, iguales y en el mismo orden.

## Cuidado con las migraciones del aplicativo

Las vistas dependen de columnas de las tablas del aplicativo. Si una migración de Django cambia o
borra una de esas columnas, el `migrate` que corre Railway al desplegar falla ("cannot alter ...
because other objects depend on it") y el despliegue no termina. Cuando una migración toque esas
columnas:

1. Actualizar el script de la vista (la prueba `test_sql_reportes.py` avisa).
2. Antes de subir, borrar la vista en Supabase, por ejemplo
   `drop view reportes.seguimiento_proyectos;`.
3. Subir y esperar a que Railway termine.
4. Volver a crear la vista y dar el permiso (sección "Actualizar la vista", segundo bloque).

Agregar tablas o columnas nuevas no afecta la vista.

## Historial

- **24/11/2026:** revisión de la consulta original del equipo. Se corrigió la fecha de última
  publicación de SECOP II (mostraba la de recepción de respuestas), los contratos sin tercero o
  sin centro de costo (desaparecían por un `inner join`), el orden de las listas y la hora de las
  observaciones. La vista nueva usa columnas explícitas (el `select *` repetía `bpin` once veces y
  no se podía guardar como vista), valores total y de la vigencia actual, soportes Sí / No y el
  aviso del límite de Excel.
- **25/11/2026:** nombres y orden de columnas del reporte; programación financiera con el detalle
  por vigencia, fuente, meta y valor; línea en blanco entre contratos y procesos.
- **2/12/2026:** tres vistas de regalías, una por hoja de la matriz, con META PROGRAMADA y
  AVANCE META y sin las columnas de fórmula. Se compararon en producción, en solo lectura, con
  la matriz del aplicativo: 58, 16 y 104 proyectos, sin diferencias.
- **4/12/2026:** la programación física de regalías cuelga del indicador programado
  (`regalias_programacionindicadorregalias`, con la meta total y si acumula). META PROGRAMADA llega
  al proyecto y al indicador por esa tabla; el texto no cambia. Como la migración 0028 borra
  `proyecto_id` e `indicador_id` de `regalias_programacionfisicaregalias`, las tres vistas de
  regalías se borraron antes de desplegarla y se volvieron a crear después (5/12/2026).
- **5/12/2026:** la programación física de regalías admite cero (vigencia no programada, a la que
  también se le reporta avance). META PROGRAMADA lo muestra como las demás vigencias. La migración 0029
  solo cambia una restricción: las vistas no cambian.
- **7/12/2026:** el avance del seguimiento físico de regalías va contra el indicador programado del
  proyecto (`indicador_programado_id`) y ya no contra el catálogo (`indicador_id`, que se quita en la
  migración 0032). AVANCE META llega al catálogo por `regalias_programacionindicadorregalias`; el
  texto no cambia. Hay que borrar las tres vistas de regalías antes de desplegar y volver a crearlas
  después.
- **7/12/2026:** columna CÓDIGO META PDD en las tres vistas de regalías, después de AVANCE META. Como
  es una columna en medio, se crean con el segundo bloque de "Actualizar la vista" (borrar y crear,
  con el grant). Ninguna migración cambia.
- **7/12/2026:** vistas nuevas `reportes.regalias_indicadores` y `reportes.regalias_seguimiento_fisico`,
  los dos reportes de regalías de la página Reportes, y `reportes.regalias_proyectos_indicadores`, una
  fila por proyecto con sus indicadores.
- **8/12/2026:** si el proyecto se formuló con cada indicador (`regalias_programacionindicadorregalias.formulado`,
  migración 0034; los que había quedan en Sí). "Indicador de la Formulación" (Sí / No) en las vistas de
  los dos reportes, INDICADORES NO FORMULADOS en las tres de la matriz (después de CÓDIGO META PDD) y
  "Formulado" o "No formulado" en cada línea de Indicadores de `reportes.regalias_proyectos_indicadores`.
  La migración solo agrega la columna: las vistas se recrean después de desplegar (las seis, borrar y
  crear, con el grant), no antes.
- **10/12/2026:** un indicador programado puede tener varias metas PDD (migración 0035): la columna
  `regalias_programacionindicadorregalias.meta_pdd_id` se borra y las metas pasan a la tabla
  `regalias_metapddindicadorregalias` (`indicador_programado_id`, `meta_id`). Las seis vistas de regalías la
  leían: hay que borrarlas en Supabase **antes** de desplegar (si no, el `migrate` falla) y crearlas de nuevo
  después. CÓDIGO META PDD y "Código Meta PDD" traen todas las metas; en
  `reportes.regalias_proyectos_indicadores` la coincidencia se cuenta por par indicador - meta.
- **11/12/2026:** "Municipios" en `reportes.regalias_indicadores` y en su reporte, después de "Entidad
  Ejecutora": los del proyecto, separados por coma y espacio y por nombre, como MUNICIPIOS en las de la
  matriz. Es una columna en medio: la vista se borra y se crea de nuevo, con el grant. Ninguna migración
  cambia. Ese mismo día, también en `reportes.regalias_proyectos_indicadores`, después de "Entidad Ejecutora".
