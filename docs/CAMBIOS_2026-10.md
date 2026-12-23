# Cambios de octubre de 2026

Lo que se agrego y corrigio en el proyecto de seguimiento POAI en esta tanda: saldo y
pagado en las obligaciones de la ficha, un filtro de fechas, el PDF de cada tabla, cinco
correcciones que salieron de una revision del codigo y la limpieza de `media/` (commits
`5849e05` y `86aabee`). Despues, sin commit todavia: la barra lateral reorganizada, una
copia de produccion en la sqlite local, las metas del plan de desarrollo traidas de SUTEC,
la programacion de proyectos traida del Access, la ficha de la meta y los reportes
(secciones 6 a 11).

---

## 1. La ficha del proyecto (panel SIIFWEB)

### Obligaciones: saldo y pagado

Dos columnas nuevas despues del valor definitivo: **Saldo** y **Pagado**, con su total.
No hizo falta tocar la carga: el consolidado de obligaciones ya trae `SALDO_OBLI` y
`PAGOS`, y se guardaban en `ObligacionImputacion`. En la base local se cumple
valor = saldo + pagado en todas las filas de las cinco vigencias.

Las tres sumas van sobre la misma relacion (las imputaciones del proyecto) en un solo
`annotate`, asi que comparten el join y no se multiplican aunque la obligacion tenga
varias imputaciones del proyecto.

Verificado en el proyecto con mas documentos (id 129, 1.880 obligaciones): el total de la
pagina coincide con la suma directa, $8.905.131.433,65 = $604.959.419,71 de saldo +
$8.300.172.013,94 pagados.

### Filtro de fechas

Desde / hasta sobre las tablas de CDPs, RPs y obligaciones, cada una cortada por **su
propia fecha**: disponibilidad, registro y obligacion. Es la misma regla del dashboard.
Los limites se incluyen. Las tarjetas, la cadena por vigencia, fuentes, contratos,
calendario de pagos y reservas no se filtran.

El filtro queda en la URL, asi que la ficha filtrada se comparte con el enlace. Los
conteos de los titulos y los totales de las tres tablas siguen al filtro.

### Formato de fecha

La fecha de la obligacion sale en el mismo formato regional que la de CDP y RP
(`1 de Marzo de 2025`). Las demas fechas de la ficha (contratos, calendario, SECOP II,
modales) siguen en `AAAA-MM-DD`.

### PDF de cada tabla

Cada titulo (CDPs, RPs, Obligaciones) tiene a la derecha un **Descargar PDF** que baja
solo esa tabla con el filtro aplicado. Detalle en el README, seccion *PDF de cada tabla*.

- `siifweb/pdf_ficha.py`, con ReportLab (Python puro, sin librerias del sistema).
- Usa las mismas consultas que la pantalla: el metodo `_documentos_filtrados` se saco de
  la vista para que ficha y PDF no puedan diferir.
- Encabezado con BPIN, nombre, **dependencia responsable (POAI)**, periodo y fecha de
  generacion. Tabla con bordes en todas las celdas y encabezados centrados.
- Fuente **Carlito**: la version abierta de Calibri. Calibri no esta en Railway y su
  licencia no permite subirla al repositorio; Carlito (OFL) si, en `siifweb/fuentes/`.

Con el ejemplo del usuario (proyecto 129, del 15 de septiembre al 25 de octubre de 2025):
0 CDPs, 34 RPs y 216 obligaciones, lo mismo que la base.

Nueva dependencia: `reportlab` (trae Pillow), en `seguimiento_poai/pyproject.toml`.

---

## 2. Correcciones de la revision

| Que | Antes | Ahora |
|---|---|---|
| Formulario de carga de SECOP II | Pedia vigencia, aunque el README decia dejarla vacia | La acepta vacia, como historial y POAI |
| `decimal()` en `cargas.py` | `'1.234,56'` y `'1,234.56'` daban 0; cualquier valor ilegible, 0 en silencio | Lee el separador de miles; un valor ilegible aborta la carga |
| Pruebas sin `.env` | 121 fallaban (301 a HTTPS) y otras por falta de `SECRET_KEY` | No dependen del `.env` |
| Atajos del dashboard | `date.today()`: en Railway (UTC), desde las 7 p. m. ya era el dia siguiente | Fecha de Bogota |
| Fecha imposible en la URL (`2025-13-45`) | Error 500 en ficha y dashboard | Se ignora (`fecha_del_get`) |
| Pruebas escribiendo en `media/` | `MEDIA_ROOT = BASE_DIR / 'media'` pisaba la carpeta temporal de la guarda | Las pruebas usan la temporal |

El cambio de `decimal()` se verifico sobre los 29 reportes reales de `media/` y
`data/secop/`: 1.123.428 valores, ninguno ilegible y el mismo resultado que la funcion
anterior en todos.

---

## 3. Limpieza

- `media/reportes`: se borraron **4.694 xlsx de prueba (150 MB)**, los que dejaban las
  pruebas por el defecto de `MEDIA_ROOT`. Criterio: nombre de las pruebas (`consolidado`,
  `cdp`, `obligaciones`, `mezclado`, con o sin sufijo de Django) y ninguna carga que los
  referencie. Los 59 reportes referenciados siguen en su lugar; quedan 6 copias de
  reportes reales sin referencia, que no se tocaron.
- README: se quito la clave del admin, que ya no abria la base local y estaba publicada
  en GitHub.

---

## 3b. El cruce POAI ya no se carga

El usuario dejo de usarlo. La dependencia responsable y las clasificaciones de cada
proyecto se mantienen a mano en el admin; el catalogo de dependencias responsables local se
sincronizo con el de produccion (22, con los nombres completos).

- `cargar_poai` sale de `cargas.py`, junto con su lugar en `ORDEN_DE_CARGA`.
- El formulario de carga no ofrece el tipo; si se abre la carga de julio, se ve con su tipo.
- `CargaReporte.TipoReporte.POAI` se queda en el modelo para que esa carga se lea con su
  nombre. No cambia el esquema: no hay migracion.
- Los 79 proyectos con origen "Cruce POAI" lo conservan.

---

## 4. Pruebas

352 pruebas en catorce modulos (antes 186). Nuevos `test_pdf_ficha.py`, `test_plan_desarrollo.py`,
`test_programacion_proyectos.py` y `test_reportes.py`. Las de cada
correccion se verificaron contra el codigo anterior: fallan con el y pasan con el nuevo.

---

## 5. Restauracion en una maquina nueva

La carpeta llego por MEGA sin `.git`, `.env`, `.venv` ni memorias. Lo que hubo que hacer,
ademas de lo que ya dice `respaldo_claude/COMO_RESTAURAR.md`:

- **No correr `git checkout -- .`** al mover el `.git`: pisaria con la version de GitHub
  cualquier archivo local mas nuevo. Primero `git status` y `git diff --ignore-cr-at-eol`.
- En Windows con `core.autocrlf=true` global, todos los archivos salen modificados sin
  estarlo. Se fijo `git config core.autocrlf false` en el repo (los archivos estan
  guardados tal cual, mezcla de CRLF y LF) y se refresco el indice con `git add -u`,
  despues de comprobar que `git diff` salia vacio.
- La maquina no tenia identidad de git: se configuro en el repo la de los commits
  anteriores.
- `uv run --directory seguimiento_poai` solo instala las dependencias de esa carpeta; las
  de la raiz (`dotenv`, `whitenoise`, `gunicorn`...) llegan con un `uv sync` en la raiz,
  que a su vez desinstala las de la carpeta. Funciona en el orden `uv sync` y despues
  `uv run --directory`, que es lo que hace Railway.

---

## 6. La barra lateral

| Seccion | Que tiene |
|---|---|
| Seguimiento | Proyectos, Avance financiero (antes Dashboard), Reportes, Metas y Programacion de proyectos |
| Plan de Desarrollo | El catalogo del plan, en el orden de su jerarquia (ver la seccion 8) |
| SIIFWEB | Cadena de gasto, cierre de vigencia, contratos del historial y sus catalogos (terceros, rubros, fuentes, dependencias y clasificaciones) |
| Contratacion | Lo de SECOP II (antes "Contratacion publica (SECOP II)") |
| Configuracion y parametrizacion | Dependencias responsables, cargas del reporte, tipos de banco y municipios |

Metas y Programacion de proyectos van con el permiso de su propio modelo: los roles
Seguimiento y Consulta todavia no lo tienen, asi que no los ven (en vez de un enlace que
les responderia 403).

---

## 7. Copia de produccion en la sqlite local

La sqlite local se reemplazo por una copia de produccion (28/10/2026): `dumpdata` en una
transaccion de solo lectura, con llaves naturales, sin sesiones, permisos ni tipos de
contenido (Django los regenera). 304.677 objetos; las 33 tablas quedaron con las mismas
filas que produccion y obligado y pagado cuadran al centavo. Los usuarios son los de
produccion. La sqlite anterior quedo en `respaldo_claude/`.

Antes se sincronizo el catalogo de dependencias responsables: en produccion estaban
renombradas con su nombre completo ("Hacienda" -> "Secretaria de Hacienda"); se
emparejaron por los proyectos asignados (194 de 194 BPIN) y se agrego "Secretaria de
Transito y Transporte".

---

## 8. Metas del plan de desarrollo (de SUTEC)

Integradas segun `modelos-metas/PLAN_METAS_PDD.md`: 13 modelos al final de
`siifweb/models.py` y las migraciones `0011_metas_del_plan` (tablas) y
`0012_datos_de_las_metas` (datos de produccion de SUTEC del 21/09/2026). En local: 436
metas, 1.744 vigencias, 2.119 vinculos de relaciones multiples y 469 meta-dependencia,
sin el aviso de dependencias creadas.

- Admin de los 13 modelos, con autocompletado en los catalogos grandes y las vigencias
  dentro de la meta.
- `MetaIndicadorForm` valida que los indicadores PDD sean del programa de la meta; el
  `clean()` del modelo juzga los indicadores que se van a guardar, para que cambiar
  programa e indicadores a la vez no de un error falso.
- Listado de Metas de menor a mayor (orden en el admin, para no tocar la `0011`), con una
  flecha por meta que despliega sus proyectos programados (`list_sections` de unfold).
- Filtros: MT (texto), linea estrategica, sector, programa e indicador PDD, sector,
  programa, producto e indicador MGA, dependencia responsable y estado.

---

## 9. Programacion de proyectos (del Access "Seguimiento PDD STO")

La tabla `tblProyectos` paso a cinco modelos: `ProgramacionProyectos`, `ProgramacionMeta`,
`ObservacionProyecto`, `TipoBanco` y `Municipio`. Migraciones
`0013_programacion_de_proyectos` y `0014_datos_programacion_proyectos`; la `0014` la
escribe `modelos-metas/generar_migracion_proyectos.py` desde el Access. Las reglas de
limpieza estan en el README y en el generador.

Resultado, contrastado fila por fila con el Access: 1.265 proyectos, 1.609 programaciones
y 539 observaciones, sin diferencias. La meta de la vigencia lleva 5 decimales (primero
fueron 3, y 17 valores de metas viales con cuatro se redondeaban); se regenero la `0013`
y la `0014` antes de desplegar.

---

## 10. La ficha de la meta

Vista propia desde el icono de carpeta del listado o el boton del detalle: encabezado con
la ruta del plan, tarjetas, y la tabla de meta y programacion por vigencia (el porcentaje de
avance se quito despues: resultaba confuso). Cada vigencia despliega sus proyectos, con el nombre completo, y cada proyecto
abre un modal con sus municipios, vigencias, observaciones y todas las metas en que esta
programado, con su vigencia y su programacion.

Despues se le sumo la ejecucion en SIIFWEB de los proyectos programados: comprometido,
obligado, pagado y reservas, cruzando BPIN y vigencia, en la tabla por vigencia y en cada
proyecto del desplegable (es la plata del proyecto completo, no la parte de la meta). El
modal muestra las cifras del BPIN con el enlace a su ficha de ejecucion, y permite agregar
observaciones con la fecha del dia. Contrastado con MT323: las cuatro vigencias cuadran con
una suma directa en la base.

Y un boton **Programar proyecto**: un modal para programar en la meta un proyecto existente
(con buscador) o uno nuevo (con municipios), en esta y otras metas, con una observacion
opcional. Rechaza BPIN o nombres repetidos y programaciones dobles, y guarda todo o nada.

El modal de cada proyecto se puede **editar** sin salir de la ficha: datos del proyecto,
municipios y sus programaciones en todas las metas. Al guardar vuelve a la ficha con el
proyecto abierto.

Queda por confirmar con quien llevaba el Access si la meta del proyecto era lo que aporta
en esa vigencia o el total repetido cada ano: en las metas viales lo programado supera la
meta (MT323: 10,75 programado contra 3 en 2024).

---

## 11. Los reportes

`Reportes` pasa a ser un indice con tres reportes, cada uno con su pagina, sus filtros y su
Excel: el Financiero de siempre, el **Plan indicativo** (una fila por meta, como `qryPI` del
Access) y **Proyectos programados** (una fila por proyecto, meta y vigencia, como
`qryProyectos`), con las columnas que hay en los modelos. La pagina de cada reporte es una
sola plantilla (`reporte.html`); `reporte_financiero.html` se borro.

Dos cosas que salieron al probar: Proyectos programados hacia 3.226 consultas (armaba el
indicador de resultado y los ODS de cada fila, que no lleva) y ahora hace 8; y el filtro de
vigencias repetia cada ano una vez por meta, por el orden por defecto de `ProgramacionMeta`
dentro del `distinct`.

Las migraciones `0011` a `0014` se desplegaron el 29/10/2026, despues de la copia de
seguridad de Supabase (`respaldo_claude/supabase_antes_de_metas_20261029.json`).

---

## 12. Ajustes del Access (29 de octubre y 1 de noviembre)

El Access se actualizo dos veces despues del despliegue. Comparando los datos de la `0014`
con los que el generador produce del Access nuevo (`tblProyectos` paso de 1.626 a 1.624
filas): cuatro filas borradas (Id 552, 553, 606 y 1648; cada una era la unica
programacion de su proyecto), una que cambio de vigencia (Id 1693, MT242, de 2026 a
2027) y, en la version del 1 de noviembre, dos nuevas (Id 1720 y 1721): el proyecto BPIN
2024002700194, "Elaborar los estudios y disenos que permitan implementar una alternativa
sostenible de provision de agua...", en MT273 y MT435 para 2027. Las observaciones no
cambiaron.

Van en `0015_ajustes_del_access`, que reconoce cada fila por su Id de Access y no toca las
que ya se hayan editado en la aplicacion. Quedan 1.262 proyectos, 1.607 programaciones y
539 observaciones. Probada en la sqlite local en los dos sentidos.

El proyecto nuevo se parece al BPIN 2021000020074 ("Diseno de la alternativa sostenible de
provision de agua...", Banco Territorial), que sigue en el Access con las mismas metas,
vigencia y valor. Quedan los dos, como en el Access.

El Plan Indicativo del Access difiere del cargue de SUTEC en tres metas: en MT172 y MT390
la unidad de 2026 paso a 2027, y en MT175 la de 2027 paso a 2026. SUTEC todavia no se usa
y los ajustes se hacen en el Access, asi que la `0015` toma los valores del Access. El
Access trae ademas tres codigos que no estan en la base (MT465, MT466 y MT468).

En el listado de Metas, la columna Estado se cambio por la meta de cada vigencia (2024 a
2027).

---

## 13. Catalogo de productos MGA (3 de noviembre)

`ProductoMGA` suma la descripcion del producto y "medido a traves de", e `IndicadorMGA` la
unidad de medida y si es nacional y territorial (los dos catalogos, `MedidoATravesDe` y
`UnidadMedida`, como modelos propios con llave foranea), traidos del catalogo de productos MGA de
junio de 2025 (`modelos-metas/CatalogoProductoMGA_junio_2025.xlsx`) por el codigo del
producto y del indicador. Migraciones `0016_catalogo_mga` y `0017_datos_catalogo_mga`
(generada con `modelos-metas/generar_migracion_catalogo_mga.py`). Cruzan 375 de los 376
productos y de los 376 indicadores: el 4101093 y el 410109300 no estan en el catalogo de
2025, porque el plan se formulo con el de 2024. Los listados de productos e indicadores MGA
muestran los campos nuevos y filtran por ellos.

El encabezado de la ficha de la meta pasa a mostrar la linea jerarquica completa, en este
orden: plan de desarrollo, linea estrategica, sector PDD, programa PDD, sector MGA,
programa MGA, producto MGA, medido a traves de, indicador MGA y unidad de medida; debajo,
la descripcion del producto, las dependencias y los ODS. Una prueba nueva revisa que
ningun comentario `{# #}` de las plantillas ocupe dos lineas: Django lo mostraria como
texto, y ya habia pasado dos veces en la ficha.

---

## 14. Seguimiento de las metas (3 de noviembre)

Modelo `SeguimientoMeta`: lo que un proyecto reporta en una meta por vigencia y mes, con
valor de 5 decimales y observacion; uno por meta, proyecto, vigencia y mes. Y
`PeriodoReporte`: la fecha de inicio y de fin del reporte de cada vigencia, contra la que
el modelo valida la fecha del dia. Se reporta desde el modal del proyecto en la ficha de la
meta (boton **Agregar seguimiento**), que solo ofrece las vigencias abiertas; tambien desde
el admin. Migracion `0018_seguimiento_de_metas`. En la sqlite local quedaron configurados
2025 (01/01/2025 a 15/02/2026, cerrado) y 2026 (01/01/2026 a 15/02/2027).

Ajustes del 4 de noviembre: el valor es lo del mes, no el acumulado (texto de ayuda en la
`0019_valor_del_mes`, y el formulario dice "Valor del mes (no el acumulado)"); la vigencia
tiene que ser una en la que el proyecto este programado en la meta, y el modal solo ofrece
esas; el listado **Seguimiento de metas** paso de Seguimiento al final de Plan de Desarrollo.

Queda por decidir que roles reportan.

---

## 15. Centro de costo y Excel en la ficha del proyecto (5 de noviembre)

Las tablas de CDPs, RPs y obligaciones de la ficha de ejecucion muestran el **centro de
costo** de cada documento, despues de la fecha, y su PDF tambien. Junto al **Descargar
PDF** de cada tabla hay un **Descargar Excel** con las mismas columnas y el mismo filtro de
fechas (`?descargar=xlsx`). Las columnas se definen una sola vez en `pdf_ficha.COLUMNAS`,
de donde salen los dos formatos. En el PDF de obligaciones se redistribuyeron los anchos
para dar lugar a la columna nueva.

Despues, en el mismo dia: un **filtro de centro de costo** junto al de fechas (`?centro=`),
que recorta las tres tablas y sus descargas y solo ofrece los centros con documentos del
proyecto; y las tres tablas pasan de 26rem a 34rem de alto.

Las **reservas** pasan de tarjetas a una tabla: vigencia, numero, fecha, beneficiario, objeto,
acto administrativo y, sumados por reserva con lo de este proyecto, el valor definitivo, las
obligaciones, los pagos y el saldo, con fila de total.

La firma de los contratos de SIIFWEB (tabla y modal, con las fechas de inicio y fin del
modal) pasa al formato regional de CDPs, RPs y obligaciones.

El numero de cada reserva abre un **modal** con sus lineas de este proyecto: CDP de origen,
rubro, fuente, valor definitivo, obligaciones, pagos y saldo, con su total. Un ojo junto al
numero avisa que hay detalle. CDPs, RPs y obligaciones bajan a 30rem de alto.

El **calendario de pagos** pasa al modal de cada contrato de SIIFWEB (sus actas con fecha,
numero, tipo, concepto y valor, y el total) y sale la seccion aparte de la ficha. En el
encabezado, "Responsable" va debajo de "Ejecuta": en la misma linea quedaban pegados.

La tabla de **fuentes de financiacion** suma, ademas de lo comprometido, lo obligado y lo
pagado de cada fuente en el proyecto, con su total. Cada etapa se suma en su propia
consulta y se cruza por la fuente, para que varias obligaciones de un RP no dupliquen lo
comprometido.

## 16. Catalogo PIIP y Ficha PIIP (12 de noviembre)

Rama `formulacion-piip`, sin subir. Detalle completo en `CATALOGO_PIIP.md`.

**Que se pidio.** Que la ficha del proyecto muestre lo formulado en el PIIP (sector,
programa, vigencias, objetivo general, problema, descripcion, poblaciones, region,
departamento, municipios y, por producto e indicador, objetivo especifico, etapa, UMP,
UMI, tipo, acumula, meta total y metas por vigencia), tomado de la tabla `InfoGeneral`
del libro `ReporteSIIFWEB_*.xlsx`.

**Como quedo.**

- Catalogo PIIP aparte del catalogo del plan, porque este no admite productos nuevos sin
  pasar por la Asamblea. Solo producto e indicador (`ProductoCatalogo`,
  `IndicadorCatalogo`) y solo los que usan los proyectos: 190 indicadores y 187 productos,
  validados por codigo contra el catalogo MGA de junio de 2025 en la migracion `0021`.
- Cada indicador del catalogo apunta a un indicador del plan (`indicador_pdd`); de alla
  salen el producto, el programa y el sector del plan. La `0021` homologo 163 por codigo;
  los demas se homologan a mano en la ficha del indicador. La carga y el admin homologan
  por codigo los que queden sin homologar; una homologacion manual no la cambia nadie mas.
- La ficha PIIP de cada proyecto: `FormulacionProyecto` (uno a uno con `Proyecto`; sector y
  programa como texto del PIIP), `IndicadorProyecto` (el producto sale del indicador) y
  `MetaVigenciaIndicador`. Solo para BPIN con algun documento en SIIFWEB: sin ejecucion no
  hay trazabilidad presupuestal.
- `Departamento` (con region) y `Municipio.departamento`. Los municipios existentes quedan
  en Sucre.
- Carga **Informacion general PIIP**: atomica; reemplaza la ficha de cada BPIN que trae el
  archivo; valida cada indicador por codigo y crea el que falte (con su producto) y sus
  metas; avisa lo creado, los BPIN omitidos, los municipios no reconocidos y las metas
  contradictorias.
- `CargaReporte.hash` unico por tipo de reporte: el mismo libro se carga como SECOP II y
  como PIIP.
- Menu **Catalogo PIIP** (Formulacion de proyectos, Productos, Indicadores), solo para
  administradores. Pestana **Ficha PIIP** en la ficha, en el orden de `InfoGeneral`, con la
  linea del plan homologado al final, aunque coincida.

**En la base local.** 364 proyectos cargados, 436 indicadores y 519 metas; 124 BPIN del
PIIP sin ejecucion en SIIFWEB quedan fuera; 18 indicadores usados quedan por homologar a
mano; 4 municipios de fuera de Sucre por crear en el admin.

**Lo que se descarto en el camino.** Cargar el catalogo MGA territorial completo (5.739
indicadores, la mayoria sin uso); guardar sector y programa en el catalogo PIIP (salen del
plan); un modelo de homologacion aparte (es un campo del indicador); una tabla de
productos del proyecto (el producto sale del indicador); el campo "producto principal".

**Pruebas.** 385, todas pasan (`test_formulacion_piip.py` es nuevo).

## 17. Produccion con DEBUG=False (12 de noviembre)

En produccion no se podia poner `DEBUG=False`: toda pagina caia con `Missing staticfiles
manifest entry`. El `collectstatic` corria en el `preDeployCommand` de Railway, que se
ejecuta en un contenedor aparte cuyo disco no llega al que atiende; con `DEBUG=True`
Django no consulta el manifiesto de WhiteNoise y por eso funcionaba. Ahora corre en el
`buildCommand` y queda en la imagen; el `preDeployCommand` solo hace `migrate`. Subido a
`main` (`202e619`) y desplegado.
## 18. Corte de ejecucion de gastos para el CUIPO (13 de noviembre)

App nueva **`cuipo`**, con el importador del reporte "Ejecucion presupuestal del gasto por
centro de costo y fondo" de SIIFWEB (`estado_ppto_gasto_gobatl_fyccw_Vigencia{v}_Fecha{f}`).
Sus datos solo los usa el CUIPO: no alimentan la ficha, el tablero ni los catalogos de
`siifweb`, por eso rubro, recurso, centro de costo y proyecto van como texto, tal como
vienen, y no como llaves (la carga no crea rubros, fuentes ni proyectos).

- `CorteEjecucionGastos`: vigencia, fecha de inicio y de fin del corte, fecha de
  descarga, archivo, hash, estado y mensaje. Uno por vigencia y rango; cada corte se
  conserva (cargar octubre no toca septiembre). Se importa al guardarlo en el admin; la accion "Volver a
  procesar" lo repite.
- `FilaEjecucionGastos`: el detalle del reporte (las filas con recurso) con todas sus
  columnas menos DISPONIBLE: RUBRO_ID, rubro, recurso, centro de costo y proyecto con sus
  nombres, la apropiacion (inicial, adiciones, disminuciones, creditos, contracreditos,
  aplazamientos, desaplazamientos, definitiva), solicitud en tramite, CDP, RP, obligacion y
  pago. Unica por corte, RUBRO_ID, recurso, centro de costo y proyecto.
- Los subtotales del arbol de rubros no se guardan: la carga comprueba que cada uno sea la
  suma de su detalle y, si alguno no cuadra, aborta sin dejar nada.
- El reporte de 2023 trae, ademas de su arbol (RUBRO_ID 11545), filas del arbol de 2022
  (5582) con solo obligacion (16.890.687.467) y pago. Van marcadas como **de otra
  vigencia**; por ellas RUBRO_ID es parte de la llave.
- Menu **CUIPO**: cortes (con RP, obligacion y pago totales) y filas, visibles con el
  permiso de ver cortes. Los roles del equipo no lo tienen.
- **Fechas del corte.** Inicio y fin son el rango con que se descarga el reporte (para
  el CUIPO, que es acumulado, desde el 1 de enero; en una vigencia cerrada, hasta el 31 de
  diciembre); la de descarga, el dia en que se genero el archivo. El formulario exige que
  inicio y fin caigan en la vigencia, que el fin no sea anterior al inicio y que la
  descarga no sea anterior al fin.
- **Para el CUIPO se usa este reporte**, no la agrupacion del consolidado de compromisos.

**Con los archivos de `modelos-metas/ejecucion-gastos`** (2022 a 2026): 395, 463, 422, 400
y 405 filas de detalle; los subtotales cuadran en los cinco. El RP de 2026 al 11 de
noviembre (1.127.765.686.152,76) es el mismo del consolidado de compromisos de esa fecha.

**Pruebas.** 402, todas pasan (`cuipo/tests/test_ejecucion_gastos.py`, 17 nuevas).

## 19. Formulacion PIIP de todos los BPIN, con semaforo de SIIFWEB (13 de noviembre)

Rama `piip-control-siifweb`. Para controlar que proyectos del PIIP estan en SIIFWEB y
cuales no:

- `FormulacionProyecto` guarda su `bpin` (unico) y su `nombre` (columna `NombreProyecto`
  de `InfoGeneral`, que ahora es obligatoria). El `proyecto` de SIIFWEB pasa a ser
  opcional (`SET_NULL`).
- La carga del PIIP crea la formulacion de **todos** los BPIN y la enlaza con el `Proyecto`
  del mismo BPIN si existe. Antes solo entraban los que tenian documentos en SIIFWEB.
- Dos enlazadores por BPIN, uno para cada orden: la carga del PIIP enlaza con el proyecto
  que ya existe, y `Proyecto.save()` enlaza la formulacion que estaba esperando su BPIN
  cuando un reporte de SIIFWEB crea el proyecto, sin volver a procesar el PIIP. No hay
  triggers de base de datos. Detalle (cuando se activa cada uno, limites y ejemplo) en la
  seccion 9 de `CATALOGO_PIIP.md`.
- Lista de formulaciones: columna **BPIN en SIIFWEB** con semaforo (verde si el BPIN tiene
  algun CDP, RP, obligacion, reserva o contrato; rojo "No esta" si solo esta en el PIIP),
  filtro "En SIIFWEB", filtro por indicador y busqueda por codigo de indicador.
- Migracion `0022`: agrega los campos y llena BPIN y nombre de las formulaciones existentes
  desde su proyecto.

**En la base local** (PIIP del 11/11 y consolidados al 11/11): 488 formulaciones, 368 en
verde y 120 en rojo (10 de ellas enlazadas a un proyecto que existe sin documentos). La
carga no creo indicadores nuevos; los indicadores usados sin homologar pasan de 18 a 27.

**Pruebas.** 408, todas pasan (`test_formulacion_piip.py`, 6 nuevas).

**Ramas (13 de noviembre).** Se descarto la rama `centro-costo-compromisos` (centro de
costo por linea en `CompromisoImputacion`): se hizo cuando el CUIPO se iba a armar desde
el consolidado de compromisos, y el reporte oficial de ejecucion ya trae el centro de costo
por fila. La cadena queda `main <- formulacion-piip <- cuipo-ejecucion-gastos <-
piip-control-siifweb`, y la migracion de la formulacion paso a ser la `0022`.

## 20. CUIPO, fase 1: listas CHIP (13 de noviembre)

Rama `cuipo-fase1-listas`, sobre `piip-control-siifweb`. Primera fase del plan del CUIPO
(`PLAN_CUIPO.md`), que desde hoy implementa el asistente por fases.

- Diez catalogos CHIP en la app `cuipo` (conceptos, fuentes, secciones presupuestales,
  vigencias del gasto, productos MGA, CPC, detalles sectoriales, situaciones de fondos,
  politicas publicas y terceros) sobre una base comun: codigo unico como texto exacto,
  descripcion, activo y la ultima version que lo trajo. Los dos que chocaban de nombre con
  `siifweb` llevan sufijo: `ProductoCUIPO` y `TerceroCUIPO`.
- `VersionListas` y el importador `cuipo/listas.py`: lee las once hojas de
  `Listas_Categoria_CUIPO_MM-AAAA.xlsx`, crea lo nuevo, actualiza lo que cambio y deja
  inactivo lo que ya no viene; todo en una transaccion. Valida hojas, columnas, codigos
  repetidos, nivel S/D y largo del CPC (1, 5 o 7). La hoja Conceptos_CPC marca
  `requiere_cpc`; el producto `0 - NO APLICA` se crea aunque la hoja no lo traiga.
- Se importa desde el admin (al guardar la version; accion "Volver a importar") o con
  `manage.py importar_listas_cuipo <archivo> --version 09-2026`, que no sube el archivo.
- Menu: "Versiones de las listas CHIP" en CUIPO y la seccion "Listas CHIP", en solo lectura.
- Migracion `cuipo/0002`.

**En la base local**, version 09-2026: 3.075 conceptos (79 con CPC), 231 fuentes, 30
secciones, 6 vigencias, 5.072 productos, 7.659 CPC, 167 detalles sectoriales, 2
situaciones de fondos, 87 politicas publicas y 5.736 terceros, en 4 segundos. Importarla
otra vez no cambia nada.

**Pruebas.** 428, todas pasan (`cuipo/tests/test_listas.py`, 20 nuevas).

## 21. CUIPO, fase 2: homologaciones y reglas (13 de noviembre)

Rama `cuipo-fase2-reglas`, sobre `cuipo-fase1-listas`.

- Cinco tablas en `cuipo`: homologacion de fuentes (recurso de SIIFWEB -> fuente CUIPO, por
  vigencia, con quien la valido), homologacion de rubros (excepciones), reglas de seccion por
  centro de costo, de tercero por rubro o centro de costo, y de situacion de fondos por
  prefijo de rubro y fuente. Migracion `cuipo/0003`.
- `cuipo/derivacion.py` resuelve cada fila del corte: concepto, fuente, seccion, situacion de
  fondos y tercero, con el origen de cada uno y lo que falta. Sin regla: seccion 16.0,
  situacion C y tercero 1 - NO APLICA.
- Pantalla **CUIPO -> Pendientes** por corte: recursos sin homologar, rubros sin concepto, BPIN
  sin PIIP y centros de costo en la seccion por defecto; con un boton para crear las 14 reglas
  iniciales del plan.
- En cada fuente CUIPO del admin se registran los recursos que la usan.

- Semillas: `cuipo/semillas.py` carga las homologaciones de fuentes y rubros validadas en el
  CUIPO del T3 (`Semillas_CUIPO_T3_2026.xlsx`, 62 recursos y 1 rubro), por comando
  (`cargar_semillas_cuipo`) o subiendo el libro en la pantalla de pendientes. Solo crea lo
  que falta. En local quedan 217 de 224 filas completas; faltan 7 recursos que no estan en
  las semillas (110, 125, 130, 160, 166, 35 y 91).
- Decision: la vigencia de gasto sera editable en la distribucion (fase 3), una o varias por
  fila, 1 por defecto.

**Pruebas.** 458, todas pasan (`cuipo/tests/test_derivacion.py` y `test_semillas.py`, 30 nuevas).

## 22. CUIPO, fase 3: distribucion por BPIN y precarga (13 de noviembre)

Rama `cuipo-fase3-distribucion`, sobre `cuipo-fase2-reglas`.

- `DistribucionBPIN`, `AsociacionFuenteProducto` y `LineaCUIPO` (con vigencia de gasto
  editable, 1 por defecto; una fila puede repartirse entre productos y vigencias). Migracion
  `cuipo/0004`.
- `cuipo/distribucion.py`: la precarga crea la distribucion de cada BPIN del corte con la
  regla del Power Query (un producto al 100 %, varios productos y un recurso por digitar
  desde el PIIP, manual, sin BPIN al producto 0) y los cualitativos por defecto o del
  trimestre anterior enviado. Solo corre sobre cortes del 1 de enero al cierre de un
  trimestre (periodo 10303, 10606, 10909 o 11212).
- Un corte con distribuciones no se reprocesa ni se borra.
- Admin: accion de precarga en los cortes y **Distribuciones por BPIN**, con el cuadre por
  fila y las lineas editables mientras llega la pantalla de la fase 4.

**Pruebas.** 477, todas pasan (`cuipo/tests/test_distribucion.py`, 19 nuevas).

## 23. CUIPO, fase 4: pantalla de distribucion por BPIN (13 de noviembre)

Rama `cuipo-fase4-pantalla`, sobre `cuipo-fase3-distribucion`. Sin migraciones.

- Pantalla **Distribuir** de cada distribucion: matriz de filas por productos con la
  diferencia contra SIIFWEB en vivo (HTMX, el que trae unfold), lineas por producto y
  vigencia del gasto, cualitativos por codigo con su origen, y los botones "Proporcional a
  compromisos" y "Todo a un producto". Muestra como referencia la distribucion enviada del
  periodo anterior del mismo BPIN.
- La logica de edicion va en `cuipo/distribucion.py`; el reparto proporcional cuadra al
  centavo por el metodo del mayor residuo.
- Solo se edita en borrador y con permisos sobre las lineas.
- La lista de distribuciones vacia explica que se crean con la precarga del corte.

**Pruebas.** 496, todas pasan (`cuipo/tests/test_pantalla.py`, 19 nuevas).

## 24. CUIPO, fase 5: validaciones y estados de la distribucion (13 de noviembre)

Rama `cuipo-fase5-validaciones`, sobre `cuipo-fase4-pantalla`. Sin migraciones.

- `cuipo/validacion.py`: errores que bloquean (fila que no cuadra al centavo, O > C o P > O en
  una linea, negativos, producto que no es del BPIN, cualitativos vacios o inactivos, lo que
  no deriva) y advertencias (CPC 0 en un concepto que exige CPC).
- Estados borrador -> validado -> enviado: solo se valida sin errores; una validada vuelve a
  borrador; una enviada no cambia. Lineas editables solo en borrador.
- Pantalla: panel de validacion en vivo y botones de estado. Admin: accion para validar varias.
- En la pantalla, CPC, detalle sectorial, tercero y politica publica pasan a listas
  desplegables con descripcion (CPC y tercero se buscan al escribir).

**Pruebas.** 518, todas pasan (`cuipo/tests/test_validacion.py`, 22 nuevas).

## 25. CUIPO, fase 6: plano CHIP y ajustes de la pantalla (13 de noviembre)

Rama `cuipo-fase6-plano`, sobre `cuipo-fase5-validaciones`. Sin migraciones.

- Pantalla Distribuir: se quitaron "Proporcional a compromisos" y "Todo a un producto" (el
  reparto es manual); los cualitativos se eligen en una ventana con buscador y la
  descripcion completa; cada fila muestra rubro, recurso y centro de costo con sus nombres
  completos y su concepto, fuente CUIPO y seccion; los productos con su nombre completo; y
  en globos de ayuda, las reglas de validacion y que significa cada estado. La vigencia del
  gasto tambien se elige con el buscador (cambiarla en la linea o repartir en otra).
- `cuipo/plano.py`: el bloque D_EJECUCION_DE_GASTOS de la inversion (encabezado, lineas de 15
  campos, resumenes por prefijo, enteros con mayor residuo por fila, agrupacion, sin ceros,
  orden vigencia -> seccion -> codigo) y su integracion en el plano completo de presupuesto
  (cambia solo las lineas 2.3 y el resumen 2 del bloque D).
- Pantalla **Plano** por corte: problemas, vista previa, descarga, integracion y "Marcar
  enviadas las validadas".

**Pruebas.** 534, todas pasan (`cuipo/tests/test_plano.py`, 18 nuevas).

## 26. CUIPO, fase 7: pruebas (13 de noviembre)

Rama `cuipo-fase7-pruebas`, sobre `cuipo-fase6-plano`.

- Los ayudantes de las pruebas del CUIPO pasan a `cuipo/tests/fabricas.py`.
- Prueba de punta a punta de 202500000039332 contra un plano esperado escrito a mano
  (`cuipo/tests/datos/plano_202500000039332.txt`), comparado byte a byte; `.gitattributes`
  conserva su fin de linea.
- Con esta fase quedan hechas las siete del plan del CUIPO (`PLAN_CUIPO.md`, seccion 5, con
  los pasos para usarlo en produccion).

- El enlace a las distribuciones pasa al menu **Seguimiento** como "Distribuciones por BPIN
  CUIPO" (sigue pidiendo el permiso de ver distribuciones: los roles del equipo no lo ven).

- Las homologaciones de fuente del T3 (62) pasan al boton de reglas iniciales de la pantalla
  de pendientes (`derivacion.FUENTES_T3_2026`); se quita el importador de semillas
  (`cuipo/semillas.py`, el comando `cargar_semillas_cuipo` y la carga del libro), porque es
  una carga de una sola vez.

- El enlace CUIPO -> Pendientes abre el corte mas reciente que cierra un trimestre (el que se
  distribuye), no el de fecha de fin mas reciente.

- Pendientes ya no lista los recursos sin fuente CUIPO ni los rubros sin concepto: solo los
  cuenta y enlaza a las listas de **Fuentes** y **Rubros** de SIIFWEB, que ahora traen la columna
  **Homologado** (si/no), la fuente o el concepto CUIPO, y los filtros "Homologado (CUIPO)" y
  "En el corte del CUIPO". La fuente cuenta como homologada si lo esta para la vigencia del corte
  que se reporta; el rubro, si tiene concepto valido por homologacion o por su mismo codigo.

- Pendientes ya no lista los BPIN con ejecucion sin formulacion PIIP: la lista de **Filas de
  ejecucion de gastos** trae la columna **Productos PIIP** (Si / No / No aplica para el BPIN 0),
  segun la tabla InfoGeneral, con su filtro. Sus valores (apropiacion definitiva, CDP, RP,
  obligacion y pago) van en formato de moneda, como en las demas listas.
- Boton para aplicar los filtros ("Apply Filters") en las listas del CUIPO con filtros
  desplegables y en Fuentes y Rubros.
- Se quita la pantalla **Pendientes** y lo que mostraba pasa a las listas: Cortes (columna
  "Filas completas"), Dependencias (columna "Seccion CUIPO" con filtros por seccion y por
  corte) y el boton "Crear las reglas iniciales" arriba de Homologacion de fuentes.
- La precarga toma solo los productos del PIIP con **meta distinta de cero en la vigencia del
  corte** (tabla InfoGeneral); un producto programado solo en otro anio no entra y la
  observacion lo dice. La validacion y la columna Productos PIIP de las filas usan el mismo
  criterio.
- La regla de la precarga cuenta **registros** del corte y no fuentes: varios productos y un
  registro queda por digitar desde AporteProductos; varios registros, manual. Migracion
  `cuipo.0005` (solo cambia las etiquetas de la regla; no toca datos).
- **Distribuciones por BPIN CUIPO** trae las columnas **Filas** (registros del corte del BPIN que
  entran al CUIPO) y **Productos programados** (del PIIP con meta en la vigencia del corte), que
  se pueden ordenar y filtrar; las opciones del filtro son las cantidades que hay y se pueden
  elegir varias a la vez (por ejemplo 2, 3 y 7 productos).
- Modelo nuevo **Recursos CUIPO** (`cuipo.RecursoCUIPO`, migracion `cuipo.0006`): descripcion,
  archivo (en `cuipo/recursos/` del bucket), fechas de creacion y actualizacion y activo. Esta en
  el menu CUIPO. Los activos aparecen en la ficha de distribucion, en "Recursos para el
  diligenciamiento". El enlace `/admin/cuipo/distribucionbpin/recursos/<id>/` pide un link
  firmado nuevo al abrir; lo usa quien ve las distribuciones (solo activos) o los recursos.
- **Nombres de archivo sin tildes en todas las cargas.** Supabase responde 400 (Bad Request) a
  las llaves con tildes o enes: un recurso llamado "Guia de diligenciamiento" con tilde no se
  podia guardar, y lo mismo pasaba con cualquier reporte, corte o lista CHIP. El almacenamiento
  ahora es `siifweb.almacenamiento.S3NombresSeguros` (en pruebas,
  `ArchivosLocalesNombresSeguros`), que limpia el nombre antes de guardar: sin tildes ni enes,
  espacios y simbolos a "_" y la extension en minusculas ("Guia ano 2026.PDF" con tildes queda
  "Guia_ano_2026.pdf"). Aplica a los FileField y a cualquier `save()` del almacenamiento. Los
  archivos que ya estan en el bucket no cambian.

- En la ficha de distribucion, la descripcion de lo elegido en CPC, detalle sectorial, tercero
  y politica publica se ve completa (antes se cortaba en dos lineas y el resto solo salia al
  pasar el cursor).
- **Obligaciones <= compromisos y pagos <= obligaciones en cada linea.** La validacion ya lo
  exigia con centavos. Faltaba el plano: redondea cada campo de la fila a pesos por separado, y
  una linea correcta con centavos podia quedar con obligacion mayor que su compromiso (C 1,40 y
  O 1,40 en una linea y C 1,60 y O 1,40 en la otra daban C 1 y O 2). `plano.respetar_orden` pasa
  ese peso a otra linea de la misma fila con margen; los totales no cambian. En la ficha, la
  casilla de obligaciones o pagos que rompe la regla se ve en rojo con su aviso al digitar.

**Pruebas.** 565, todas pasan (170 del CUIPO).

## 27. Detalle del proyecto y programacion financiera (19 de noviembre)

- **Detalle del proyecto sin textos de relleno.** Se quitan las descripciones de las secciones
  Proyecto y Responsables. La nota "Si registras aqui un proyecto nuevo..." pasa de la seccion
  Origen a un globo de ayuda al lado del BPIN (regla `.ayuda` en `static/css/admin_styles.css`).
- **Programacion financiera** (`siifweb.ProgramacionFinanciera`, migracion `siifweb.0023`):
  proyecto, vigencia, fuente de SIIFWEB, meta del plan y valor (20 digitos: 15 enteros y 5
  decimales), con sus fechas. Un valor por proyecto, vigencia, fuente y meta. El equipo programa
  a principios de anio o durante el anio cuanto va de cada fuente a cada meta; no se contrasta
  con SIIFWEB.
- **Valor programado del proyecto** (`Proyecto.valor_programado`, no editable): la suma de su
  programacion financiera en todas las vigencias. Lo recalculan las senales post_save y
  post_delete del modelo (tambien en un borrado masivo del admin). Se ve en el detalle del
  proyecto, seccion "Programacion financiera", con lo de cada vigencia.
- **Pantalla "Programacion financiera"**: boton en el detalle del proyecto (accion de detalle).
  Matriz con tres listados que arma el equipo: vigencias (un bloque cada una), fuentes (filas)
  y metas (columnas), con totales por fuente, por meta, por vigencia y del total. Se agregan
  con una ventana de busqueda con paginas (Anterior / Siguiente, 50 por pagina) y se quitan con
  la x. Al abrir salen las vigencias, fuentes y metas con valores y las metas en que el
  proyecto esta programado (Programacion de proyectos, por el BPIN), marcadas "programada".
  Nada se guarda hasta oprimir **Guardar**, que deja la programacion como se ve: crea, cambia y
  borra (vacios, ceros y lo quitado). Con un error en alguna casilla no se guarda nada y las
  casillas con error quedan en rojo. Hay aviso de cambios sin guardar. Los valores se escriben
  como en las casillas del CUIPO: sin separador de miles y con punto decimal (1500000.50), y se
  leen con `siifweb.cargas.decimal`; los totales se muestran como en la pantalla del CUIPO. Ver
  pide `view_programacionfinanciera`; guardar, agregar, cambiar y borrar.
  Logica en `siifweb/programacion_financiera.py`.
- La lista **Programacion financiera** del admin (`/admin/siifweb/programacionfinanciera/`)
  muestra todos los valores, con filtros por vigencia y fuente. No esta en el menu.

- **Radicacion, ejecucion y tramite del proyecto** (migraciones `siifweb.0024` y `0025`): fecha
  de radicacion, fecha de registro, tiempo de ejecucion (3 enteros y 2 decimales, punto decimal
  como los demas formularios del admin) con su medida de tiempo (`siifweb.MedidaTiempo`, con
  Dias, Meses y Anios) y contratacion directa. Diez pasos del tramite, cada uno con una casilla y
  su fecha (`TRAMITES` en models.py): decreto de liquidacion inicial, gestion de recursos en PIIP,
  asignacion de recursos ajuste a decreto ET, solicitud y concepto de traslado, decreto de
  traslado, asignacion de recursos ajuste con tramite presupuestal, cargado en SIIFWEB, estudios
  previos, radicado en contratacion y terminado. La fecha solo aparece con la casilla marcada
  (`conditional_fields` de unfold) y se borra si la casilla se desmarca (`Proyecto.save`).
- **Observaciones del proyecto** (`siifweb.ObservacionProyectoSiifweb`: proyecto, texto y
  fechas). Boton "Observaciones" en el detalle del proyecto (accion de detalle, no un inline: el
  detalle solo edita el proyecto): agregar arriba y la lista de la mas reciente a la mas antigua,
  con editar y borrar. Ver pide `view_observacionproyectosiifweb`; cada accion, su permiso.
- **Programacion financiera por vigencia:** cada vigencia es un bloque independiente, con sus
  propias fuentes y metas y sus botones "+ Fuente" y "+ Meta"; quitar una fuente o una meta la
  quita solo de esa vigencia (antes eran comunes y quitar la fuente en 2027 la quitaba de 2026
  con lo digitado). Las metas programadas del proyecto ya no se agregan solas al abrir: salen
  primero en el listado de "+ Meta", marcadas como programadas.
- **Observaciones: 3 dias para modificar o borrar.** Pasados 3 dias desde que se escribio
  (`ObservacionProyectoSiifweb.DIAS_EDITABLE`), una observacion queda como registro: la pantalla
  ya no ofrece editar ni borrar (y dice hasta cuando se puede) y el admin la deja de solo lectura,
  sin borrado masivo.
- Programacion financiera y Observaciones llevan el boton "Volver al detalle", como la ficha de
  ejecucion. La programacion financiera ya no tiene el globo de ayuda.
- **Programacion fisica** (`siifweb.ProgramacionFisica`, migracion `siifweb.0026`): proyecto,
  vigencia, meta y valor (20 digitos, 5 decimales), con sus fechas; un valor por proyecto,
  vigencia y meta. Va como pestana "Fisica" de la misma pantalla (`?panel=fisica`), al lado de
  "Financiera": era lo menos complejo, porque reutiliza el encabezado, la ventana para agregar,
  los avisos y el boton Guardar. Cada vigencia con sus metas y un valor por meta, con su unidad
  de medida y sin totales (cada meta tiene su unidad). No suma al valor programado del proyecto,
  que sigue siendo solo el financiero. El boton del detalle pasa a llamarse "Programacion". Cada
  pestana se ve con el permiso de ver de su modelo y se edita con agregar, cambiar y borrar; la
  lista `/admin/siifweb/programacionfisica/` no esta en el menu.
- **Mismas metas en la programacion financiera y la fisica** (por vigencia). No es un constraint
  de la base (son dos tablas) ni bloquea al guardar, porque se puede llenar primero cualquiera:
  cada pestana trae las metas que la otra tiene guardadas (al abrir y al agregar una vigencia),
  cada vigencia avisa que metas no coinciden y, al guardar, si falta una o sobra una, sale un
  mensaje de advertencia con cuales son. Quitar una meta o una vigencia en una pestana no borra
  la otra: si se quito por error, el trabajo de la otra queda intacto.
- **Distribuciones del CUIPO:** la ventana para elegir CPC, detalle sectorial, tercero, politica
  publica o vigencia del gasto muestra de 50 en 50 con Anterior / Siguiente (antes las primeras
  60 y "escriba para acotar").

- **Radicado, registrado y soportes del tramite** (migracion `siifweb.0027`). Las fechas de
  radicacion y de registro llevan su casilla ("Radicado" y "Registrado"), como los pasos del
  tramite, y cada uno de los doce pasos tiene un campo de archivo con su documento soporte (por
  ejemplo "Soporte gestion de recursos en PIIP"), guardado en `proyectos/<bpin>/soportes/` del
  bucket. Con la casilla marcada, la fecha y el soporte son obligatorios (`Proyecto.clean`) y
  aparecen en la misma linea; sin marcar solo se ocultan. **Desmarcar ya no borra la fecha ni el
  soporte** (antes la fecha se borraba al guardar): una casilla se puede desmarcar por error, y
  al volver a marcarla reaparecen. La lista de pasos es `PASOS` = `RADICACION` + `TRAMITES` en
  models.py.

- Los soportes no tienen la casilla "Limpiar" de unfold (`SoporteSinLimpiar` en admin.py): se
  descargan o se reemplazan cargando otro archivo, no se quitan; el servidor ignora la orden de
  limpiar si llegara.

- **Reporte de Excel por ODBC** (carpeta `sql/`): la vista `reportes.seguimiento_proyectos` (una fila
  por proyecto, columnas con los nombres del reporte, valores total y de la vigencia actual,
  soportes si/no y un aviso cuando un texto pasa de los 32.767 caracteres de una celda de Excel)
  y la consulta original del equipo con correcciones menores, para auditoria. La vista se crea a
  mano en Supabase; `test_sql_reportes.py` avisa si los scripts quedan desactualizados frente a
  los modelos. Ver `sql/README.md`.
- `CONCEPTOS_PRESUPUESTALES.md`: linea de apropiacion, partida, documento, imputacion y cadena de
  gasto, con ejemplos.

**Pruebas.** 622, todas pasan.

---

## 28. Regalias: base de proyectos y cargas de GESPROY (27 de noviembre)

App nueva `regalias`, en la rama `regalias-base`, **sin commit todavia**. Reemplaza la matriz de
seguimiento que arma el Streamlit "Consolidacion de regalias"
(`Estudio/python/Consolidacion Regalias`). Diseno, decisiones y fases en
`docs/PLAN_REGALIAS_CONSOLIDACION.md`, que tiene ademas el resumen de la carga de octubre y del
contraste de marzo a noviembre (secciones 14 y 15).

- **No toca `siifweb` ni `cuipo`.** Fuera de la app solo cambia `config/settings.py`:
  `regalias` en `INSTALLED_APPS` y la seccion Regalias del menu. La seccion va antes de
  "Configuracion y parametrizacion", porque `test_plan_desarrollo` exige que "Plan de Desarrollo"
  siga a "Seguimiento".
- **Modelos** (migraciones `regalias/0001` a `0011`):
  - `ProyectoRegalias`, una fila por BPIN, con proxies para Departamento, Descentralizadas y
    Municipios;
  - catalogos (clasificaciones, 8 estados de GESPROY, entidades ejecutoras, responsables del
    cargue);
  - `ContratoRegalias`, `CargaRegalias`, `CambioProyectoRegalias` (historial) y
    `ComentarioProyectoRegalias`.
  - Detalle en `ESTRUCTURA_BD.md`, seccion 12.
- **Rol Regalias** (`0003` y `0006`): ve, agrega y edita lo de regalias, sin borrar. De SIIFWEB
  solo los catalogos que pide el formulario, y agrega productos e indicadores PIIP.
- **Cargas:**
  - en el admin se suben CG-proy, CG-cttos y CG-carga;
  - la matriz se importa una sola vez con `manage.py cargar_regalias matriz`, nunca desde el
    sistema (decision del 27/11);
  - el mismo comando carga los reportes desde un archivo local sin subirlo al bucket.
- **Regla:** se actualizan los campos de los BPIN que vienen, y solo con valores llenos. Los
  contratos de cada BPIN que viene se reemplazan por los del reporte: con los reportes de marzo
  a noviembre, una llave BPIN + numero + fecha dejaba 12 contratos sobrantes.
- **Hallazgo en el Streamlit:** elige mal el contrato principal porque ordena VALOR TOTAL FUENTES
  SGR como texto. Pasa en 23 de 92 BPIN del CG-cttos de octubre. El sistema nuevo lo elige por
  valor.
- **Datos en la sqlite local:** reportes de marzo a noviembre cargados en orden, la matriz de
  junio como importacion inicial y al final la de octubre. Quedan 226 proyectos, 289 contratos y
  el historial desde marzo. Hay un usuario de prueba con el rol Regalias, `prueba_regalias`, que
  solo existe en la sqlite local.
- **Fase 2, calculos** (`regalias/calculos.py`):
  - los tres dias y las formulas de la matriz, con las cuatro correcciones del plan (§7.6);
  - se recalculan cada vez que se guarda un proyecto (formulario, cargas, importacion);
  - las listas tienen dos acciones nuevas: Recalcular y Asignar fecha de corte, esta ultima
    con una pagina intermedia que pide la fecha;
  - paridad con la matriz real de junio: en los 74 proyectos del departamento y de
    descentralizadas solo difieren las correcciones 3 y 4;
  - los proyectos de la sqlite local quedaron recalculados.
- **Fase 3, comentarios:**
  - boton "Comentarios" en el formulario de cada proyecto, con una pantalla copiada y adaptada
    de la de observaciones de SIIFWEB: solo el autor modifica o borra, durante 5 dias;
  - el rol suma los permisos de comentarios (migracion 0009) y es lo unico que puede borrar;
  - la lista general de comentarios es de consulta y no borra.
- **Commit `0ca566b`** en `regalias-base`, solo local: fases 1 a 5.
- **Fase 6, programacion** (migraciones 0010 y 0011, sin commit):
  - modelos `FuenteSGR` (con su clasificacion: SGR, Nacion, Otros u Otras fuentes no SUIFP),
    `ProgramacionFinancieraRegalias` (fuente por producto del catalogo PIIP) y
    `ProgramacionFisicaRegalias` (valor por indicador PIIP);
  - pantalla "Programacion" del proyecto, copia adaptada de la de SIIFWEB
    (`regalias/programacion.py` y sus plantillas; `siifweb/programacion_financiera.py` no se toca);
  - al guardar, el proyecto toma fuentes, valores por clasificacion, total e indicador MGA, y el
    historial lo registra con el usuario;
  - las listas de programacion del admin son de consulta;
  - las fuentes SGR tienen entrada en el menu;
  - las vigencias de la financiera y de la fisica no tienen que coincidir (caso real: fuentes en
    2025 y 2027 y la meta fisica en 2026). Cada pestana muestra solo sus vigencias, y el aviso de
    descuadre mira el producto en todo el proyecto;
  - la financiera va por entidad aportante, el catalogo de SIIFWEB (seccion 29): migraciones
    0012 (el campo) y 0013 (el rol ve y agrega entidades); el menu de Regalias trae Entidades
    aportantes;
  - en la pantalla, la clasificacion de la fuente (SGR, Nacion...) va en negrilla sin fondo, y
    las casillas no se colorean por tener valor o por haber cambiado; solo la de error, en rojo.
    El producto ya no lleva la etiqueta "en la fisica" ni el indicador la de "del producto"; en
    las listas para agregar, los de la otra pestana siguen saliendo primero.
- **Listas de proyectos:** al entrar no traen los CERRADO ni los DESAPROBADO. El filtro de estado
  abre en "Sin cerrados ni desaprobados" y tiene "Todos"; los proyectos siguen existiendo, se
  abren y salen en la matriz. Con los datos locales, Departamento abre con 58 de 106.
- **Fase 7, descarga de la matriz** (`regalias/excel.py`, sin commit):
  - boton "Descargar matriz" arriba de las tres listas de proyectos; da el mismo libro desde
    cualquiera de ellas;
  - misma estructura que la matriz de octubre: 3 hojas con su tabla de Excel, secciones en la
    fila 1, colores, formatos y columnas de apoyo ocultas;
  - las columnas de formula van como formulas de Excel, con las cuatro correcciones; el libro
    recalcula al abrir;
  - departamento sin CERRADO ni DESAPROBADO; descentralizadas y municipios, todos;
  - evaluadas con pycel, las formulas del archivo dan lo mismo que el sistema.
- **Produccion** (27/11 en la noche, a pedido del usuario y despues de su copia de Supabase):
  - **Despliegue:** push de `regalias-base` a `main` por avance rapido. Railway aplico
    `siifweb/0029` y `regalias/0001` a `0013` el 28/11 a las 03:06 UTC.
  - **Datos:** se cargaron con `cargar_regalias` contra Supabase, desde los archivos locales:
    primero la matriz de octubre (fecha 27/11/2026) y despues CG-proy, CG-cttos y CG-carga del
    20/11.
  - **Resultado,** igual que en la sqlite local:
    - 226 proyectos: 106 del departamento, 16 descentralizadas y 104 de municipios;
    - 289 contratos, 251 comentarios y el historial de las cuatro cargas.
  - **Municipios fuera del catalogo:** 55 en produccion y 57 en local, porque produccion ya
    tiene Barranquilla y San Andres.
- **Entidades ejecutoras:** la importacion habia creado "MUNICIPIO DE SINCE" y "MUNICIPIO DE
  SINCÉ".
  - La carga ahora reconoce la entidad por el nombre normalizado.
  - El comando `homologar_entidades_ejecutoras` las junto en local y en produccion: 4 proyectos
    movidos, con historial. Quedan 50 entidades.
- **Menu:** "Entidades aportantes" sale una sola vez, en Configuracion y parametrizacion, para
  quien puede ver el catalogo (tambien el rol Regalias).
- **Falta en la fase 8:**
  - un ciclo de reportes en paralelo con el Streamlit;
  - crear las entidades aportantes;
  - asignar la entidad a los 2 valores de SIIFWEB que no la tienen.

**Pruebas.** 740 en total (109 de `regalias`), todas pasan.

## 29. Programacion financiera: vigencias independientes y entidad aportante (27 de noviembre)

Pedidos del usuario mientras se hacia la programacion de regalias, en la misma rama
`regalias-base` y sin commit. Cambian `siifweb`; `regalias` aplica las mismas reglas.

- **Vigencias independientes.** Las metas de la financiera y la fisica coinciden en el proyecto,
  no en cada vigencia: hay proyectos con fuentes en 2025 y 2027 y la meta fisica en 2026.
  - Cada pestana muestra solo sus vigencias.
  - Una vigencia nueva trae las metas que la otra pestana tiene guardadas, de cualquier vigencia.
  - El aviso dice que metas tienen valor en una pestana y en la otra en ninguna vigencia.
- **Entidad aportante** (migracion `0029`):
  - catalogo `EntidadAportante` (nombre y NIT), en Configuracion y parametrizacion (la unica
    entrada del menu, que ve tambien el rol Regalias);
  - la financiera es la combinacion proyecto, vigencia, entidad, fuente y meta;
  - en la pantalla, las fuentes de cada vigencia van agrupadas por entidad, con su total, y se
    agregan desde la entidad (+ Fuente);
  - la ventana para agregar entidades trae el enlace "Agregar entidad aportante" (en negrilla y
    subrayado), que abre el catalogo.
- **Lo programado antes de la entidad.** La copia de Supabase de la tarde del 27/11 tenia 2
  valores, de un proyecto (pk 815), vigencia 2027. El campo va con `null=True, blank=False`:
  - esos valores salen como "Sin entidad aportante", con el boton "Asignar entidad";
  - asignarla pasa lo digitado a la entidad sin guardar;
  - mientras tengan valor, la pestana no se guarda y sale un aviso.
  - El catalogo empieza vacio en produccion: el equipo tiene que crear las entidades antes de
    asignarlas.
- **Encabezados:** el BPIN y el nombre del proyecto se separan con un guion, no con un punto
  intermedio (programacion y observaciones de SIIFWEB, y las pantallas de regalias).
- **Casillas:** como en regalias, ya no se colorean por tener valor (verde) ni por haber cambiado
  (ambar); solo la de error, en rojo. El aviso "Hay cambios sin guardar" sigue.

**Pruebas.** `siifweb/tests/test_programacion_financiera.py` suma las de vigencias
independientes y la clase `PorEntidadAportante`. Suite completa: 734, todas pasan.

## 30. Regalias: busqueda, filtros, contratos del proyecto y comparacion con el Streamlit (28 de noviembre)

En la rama `regalias-busqueda-con-cerrados`, desde `main`.

- **Busqueda en las listas de proyectos** (`regalias/admin.py`, `EstadoFilter`): al buscar por
  BPIN o nombre salen tambien los CERRADO y DESAPROBADO. Con una busqueda y sin estado elegido,
  el filtro de estado queda en "Todos"; si se elige un estado, se busca dentro de ese estado. Al
  entrar sin buscar, la lista sigue sin cerrados ni desaprobados.
- **Filtros de varias opciones:** estado, sector y dependencia o entidad (`EstadoFilter` sobre
  `MultipleDropdownFilter` y `VariosFilter` sobre `MultipleRelatedDropdownFilter`).
  - En el estado, las opciones se suman; sin nada elegido, la casilla muestra "Sin cerrados ni
    desaprobados" (o "Todos" al buscar).
  - La opcion "Todos" de sector y entidad no filtra, aunque se elija junto con otras.
- **Pantalla Contratos del proyecto** (`ProyectoRegaliasAdmin.contratos`,
  `regalias/contratos_proyecto.html`):
  - boton "Contratos" en el formulario del proyecto y una carpeta en la columna siguiente al
    BPIN de las tres listas, para quien puede ver los contratos;
  - una tabla a todo el ancho con los contratos del proyecto, el principal primero y en negrilla,
    sin colores; cada fila abre una ventana (`<dialog>`) con todos sus datos por grupos, como el
    detalle de la ficha de SIIFWEB, sin los campos vacíos; los valores con punto de miles;
  - "Agregar contrato", para quien tiene el permiso (el rol Regalias lo tiene), con el formulario
    por grupos. El contrato nuevo pone al dia los datos de contrato del proyecto con
    `cargas.actualizar_desde_contratos`, como el admin de contratos;
  - en el departamento avisa que la proxima carga de CG-cttos reemplaza los contratos del BPIN si
    viene en el reporte.
- **Separadores (siifweb, cuipo y regalias):** el punto medio se cambio por guion en todo lo que se
  ve: plantillas, el PDF de la ficha, los mensajes de las cargas y de la validacion del CUIPO, los
  nombres de los registros en el admin y el README. Pedido del usuario el 28/11; desde ahora se
  separa siempre con " - ".
- **Formulario del proyecto:** las fechas y los dias calculados van de a dos por fila. Con tres,
  las casillas de fecha se montaban sobre las etiquetas vecinas.
- **Comparacion con el Streamlit** (fase 8; plan, §16):
  - matriz de octubre y reportes del 20/11 en el Streamlit, contra la descarga del sistema con
    los datos de produccion (solo lectura);
  - los mismos proyectos en las tres hojas, y todas las diferencias tienen explicacion;
  - la mayor: fuentes, valores e indicadores salen vacios, porque vienen de la programacion y
    en produccion esta vacia.
- **Produccion, revisada en solo lectura:** ya estan la entidad aportante "Sucre", los 2 valores
  de SIIFWEB con su entidad y el nombre de la fundacion de Barranquilla corregido.
- **Produccion, a pedido del usuario:** la fecha de asignacion de recursos de 5 proyectos de
  municipios (29/12/1899, una celda vacia mal guardada en la matriz de octubre) quedo vacia, con
  `servicios.guardar_proyecto` y origen "Accion masiva" en el historial.
- **Pendiente:** EN PROCESO DE CONTRATACION en los calculos (el usuario lo esta consultando), los
  municipios de fuera de Sucre (55 nombres en 35 proyectos) y la programacion antes de apagar el
  Streamlit.

**Pruebas.** En `regalias/tests/test_roles.py`, 5 nuevas en `LaListaAlEntrar` y la clase
`FiltrosDeVarios`; `regalias/tests/test_pantalla_contratos.py`, nueva. Suite completa: 761, todas
pasan.

## 31. Programacion sin vigencia por defecto (28 de noviembre)

En la rama `programacion-sin-vigencia-por-defecto`, desde `main`. Pedido del usuario.

- **Al abrir la programacion de un proyecto sin nada guardado** ya no aparece el anio en curso
  como vigencia: la pestana dice "Sin vigencias" y el usuario agrega la que necesita con
  "+ Vigencia". Vale para la financiera y la fisica, en SIIFWEB (`estado_guardado` de
  `siifweb/programacion_financiera.py`) y en regalias (`regalias/programacion.py`).
- **Lo demas no cambia:** una vigencia nueva sigue trayendo las metas (o los productos) que la
  otra pestana tiene guardadas, y el aviso de descuadre sale igual, aunque no haya vigencias.

**Pruebas.** Las que contaban con el anio en curso al abrir ahora agregan la vigencia primero
(`siifweb/tests/test_programacion_financiera.py` y `regalias/tests/test_programacion.py`). Suite
completa: 761, todas pasan.

## 32. Lista propia de proyectos de regalias y matriz en Reportes (28 de noviembre)

En la rama `regalias-lista-de-proyectos`, desde `main`. Pedido del usuario: la lista de Unfold
mostraba pocos datos de cada proyecto. Esta a prueba: se ajusto varias veces con el usuario
mirandola.

- **La tabla de las tres listas es propia** (`regalias/templates/regalias/proyectos_lista.html`,
  datos en `ProyectoRegaliasAdmin._datos_de_la_lista`). Conserva la busqueda, los filtros, las
  paginas, las acciones con su casilla y los permisos de Unfold; en las ventanas emergentes queda
  la tabla de Unfold.
  - Proyecto: BPIN, la carpeta de los contratos con cuantos tiene (el numero, a prueba), nombre,
    dependencia o entidad y sector; en municipios, los municipios.
  - Estado y contrato: estado, "Horizonte vencido" si el horizonte paso sin terminar, y el
    contrato principal con su contratista.
  - Valores (total y SGR), avance fisico y financiero, y hasta ocho fechas en dos columnas.
  - Indicadores y programacion, a quien ve la programacion fisica: "codigo - nombre" y una linea
    por vigencia, "vigencia - valor unidad".
  - Arriba, cuantos proyectos hay por estado con lo filtrado.
  - Se ordena desde los encabezados; al entrar, los BPIN mas nuevos primero.
  - Se quitaron, a pedido del usuario: lo pagado, las barras de avance, la calificacion de
    ejecucion y las tarjetas de totales.
- **La matriz se descarga desde Reportes** (menu Seguimiento) y ya no es un boton de las listas.
  Reportes tambien le aparece al rol Regalias, que alli solo ve la matriz.

**Pruebas.** `regalias/tests/test_lista_proyectos.py`, nueva; en `regalias/tests/test_roles.py`
el menu del rol Regalias trae Reportes. Suite completa: 778, todas pasan.

## 33. Lista propia de proyectos de SIIFWEB (28 de noviembre)

En la rama `siifweb-lista-de-proyectos`, desde `main`. Pedido del usuario: la lista de regalias,
replicada en los proyectos de SIIFWEB.

- **Lo comun a las dos listas** paso a `siifweb/lista_propia.py` (`ListaPropiaMixin`: datos de
  cada fila, enlaces para ordenar y conteos) y a `siifweb/templates/siifweb/lista/` (tabla y
  estilos, encabezados, conteos, fechas y programacion). La de regalias usa lo mismo y se ve igual.
- **Columnas de SIIFWEB** (`siifweb/templates/siifweb/proyectos_lista.html`), ajustadas con el
  usuario mirandola:
  - Proyecto: BPIN, la carpeta del expediente con cuantos contratos de SIIFWEB tiene, nombre,
    dependencia responsable y clasificaciones (en gris oscuro).
  - Contratos: el que inicio primero (por su fecha de inicio) y el ultimo en terminar (por su
    fecha final), con numero y fecha.
  - Valores: programado, CDP, RP y obligado.
  - Fechas: radicacion, registro, primer CDP, primer RP, primera obligacion, estudios previos,
    radicado en contratacion y terminacion; solo las que tienen fecha, en una columna (con la
    ficha PIIP, en dos no cabia sin desplazarse).
  - Metas y programacion, a quien ve la programacion fisica: "MT - descripcion" y una linea
    por vigencia, "vigencia - valor unidad".
  - Ficha PIIP: los indicadores de la formulacion, "codigo - nombre" y una linea por vigencia
    con su meta y la UMI.
- **Sin conteos arriba** (los de los pasos del tramite se quitaron). **Orden**: los BPIN mas nuevos
  primero y los sin BPIN al final; se ordena desde los encabezados por BPIN, valores y primeras
  fechas.
- **Lo programado** se escribe con hasta tres decimales y sin ceros de sobra (3,5 y no 3,500),
  tambien en regalias.
- Sin columna de avance: SIIFWEB no trae un avance fisico y financiero como GESPROY.
- **Ficha de ejecucion:** sin "Ejecuta:" en el encabezado, como el PDF. En el panel Ficha PIIP, de
  "Plan de desarrollo (homologado)" queda solo el codigo del indicador, en negrilla y sin el fondo
  azul (ya no van sector, programa, producto, indicador ni la nota de como se homologo).
- **Negrillas:** `static/css/admin_styles.css` fuerza peso 400 en div, td, th y span, asi que la
  negrilla de esos elementos va con `!important`. Asi quedaron el codigo del plan, "Horizonte
  vencido" y, en la pantalla de contratos de regalias, el numero y "Principal", que hasta ahora
  no salian en negrilla.

- **Excel sin formato** (pedido del usuario): los tres reportes de la pagina Reportes y los Excel
  por tabla de la ficha salen como Tabla de Excel con su estilo de tabla y nada mas: encabezados
  en la fila 1, sin la fila de grupos combinada, colores, bordes, alineaciones ni formatos de
  numero (`reportes.a_excel(con_formato=False)`). En la ficha, la tabla, el BPIN, el periodo y el
  centro de costo pasan al titulo del archivo (propiedades). La matriz de regalias no cambia.
- **PDF sin formato** (pedido del usuario): los PDF por tabla de la ficha quedan en negro, sin el
  fondo verde del encabezado, el gris del total ni textos grises; queda la tabla con sus lineas
  (`siifweb/pdf_ficha.py`).
- **Ficha:** los botones "Descargar Excel" y "Descargar PDF" ya no se ponen verdes al pasar el
  mouse; se ponen grises.
- **Pagina de cada reporte:** sin la seccion "Columnas del reporte"; quedan los filtros y la
  descarga.
- **Mas listas con la misma vista** (pedido del usuario), sobre `ListaPropiaMixin`:
  - **Distribuciones por BPIN del CUIPO** (`cuipo/lista.py`, `cuipo/distribuciones_lista.html`):
    BPIN con el enlace "Distribuir" y el nombre del proyecto; estado, regla y quien valido;
    corte (vigencia, periodo y fecha); registros (filas, productos programados y lineas), y el
    cuadre con SIIFWEB ("No cuadra" con cuantas filas). Arriba, cuantas hay en cada estado. La
    columna de productos y lo distribuido se probo y se quito.
  - **Metas** (`ListaDeMetas`, `siifweb/metas_lista.html`): la MT con la carpeta de su ficha y
    cuantos proyectos la programan; plan de desarrollo (linea, sector, programa e indicador PDD); cadena
    MGA (sector, programa, producto e indicador), y la meta del cuatrienio y de cada vigencia.
    Sin la columna de proyectos programados ni el desplegable.
  - **Programacion de proyectos** (`ListaDeProgramacion`, `siifweb/programacion_lista.html`):
    BPIN con la carpeta del expediente de SIIFWEB si el BPIN esta alla, nombre, tipo de banco y
    municipios; vigencias, metas, ultimo reporte de seguimiento y observaciones, y las metas
    con su valor por vigencia ("sin meta" si la vigencia no tiene valor).
- **Filtros de metas de seleccion multiple:** las dos jerarquias y la dependencia responsable
  (`VariosFilter`, que paso de regalias a `siifweb/admin.py` y ahora usan los dos); la MT sigue
  de texto y el estado, de si o no.
- **Avance financiero:** sin los atajos de periodo (esta semana, este mes...), quedan Desde, Hasta
  y los demas filtros; junto a Aplicar dice "Ultimo cargue realizado: ..." en vez de la leyenda
  del periodo.
- **Ficha de la meta, modal "Programar proyecto":** sin la seccion "Proyecto existente"; solo crea
  un proyecto nuevo con su programacion, y el boton aparece a quien puede crear proyectos
  programados. Un BPIN repetido avisa que se programe desde Programacion de proyectos.

**Pruebas.** `siifweb/tests/test_lista_proyectos.py`, nueva; ajustadas las de la ficha
(`test_ficha_proyecto.py`, `test_formulacion_piip.py`, `test_pdf_ficha.py`) y de los reportes
(`test_reportes.py`, con la clase `SinFormato`), de metas y programacion
(`test_plan_desarrollo.py`, `test_programacion_proyectos.py`), del tablero (`test_tablero.py`) y
del CUIPO (`test_distribucion.py`). Suite completa: 793, todas pasan.

## 34. Catalogo MGA completo por versiones en el catalogo PIIP (29 de noviembre)

En la rama `catalogo-mga-consolidado`, desde `main`. Pedido del usuario: el catalogo
consolidado de 2021, 2025 y 2026 (`modelos-metas/ConsolidadoCatalogoMGA2021-2025-2026_20261129.xlsx`),
con la descripcion del producto como modelo relacionado, porque cambia entre versiones. Detalle
en `docs/CATALOGO_PIIP.md`, seccion 13.

- **Migraciones:** `0030` (esquema: `VersionCatalogoMGA`, `DescripcionProductoCatalogo`, y
  `principal` y `versiones` en `IndicadorCatalogo`) y `0031` (datos, desde
  `siifweb/migrations/datos/catalogo_mga_consolidado.json.gz`). **Llevan datos a Supabase:
  respaldar antes del push.**
- **Datos:** 6.760 productos, 15.655 indicadores (todas las versiones, tambien los 1.942 que solo
  estan en 2021) y 14.604 descripciones. Lo que ya estaba se actualiza en su lugar, con su
  homologacion; los que coinciden por codigo con el plan se homologan solos.
- **Unidades y "medido a traves de" unificados** (decision del usuario): sin diferencias de
  mayusculas o tildes ("Héctareas" queda "Hectáreas", "Volúmen" queda "Volumen").
- **Pantallas:** descripciones por version en el producto PIIP, en su propia pestana del
  formulario; principal y versiones en el indicador, con filtros; el buscador de la programacion
  de regalias ofrece todas las versiones y dice en cuales esta cada uno; en la Ficha PIIP, el
  nombre del producto abre una ventana con todas sus descripciones, una por version.

**Pruebas.** `siifweb/tests/test_catalogo_consolidado.py`, nueva; en
`regalias/tests/test_programacion.py`, la clase `ElBuscadorDiceLaVersion`; ajustadas las de
`test_formulacion_piip.py` al catalogo completo. Suite completa: 802, todas pasan.

## 35. Fuente unica para SIIFWEB, regalias y otras (29 de noviembre)

En la rama `fuentes-unificadas`, desde `main`. Pedido del usuario: que las fuentes de los
proyectos queden homologadas en un solo listado, para que un proyecto de regalias pueda programar
con una fuente SIIFWEB o con una externa, y que las fuentes SIIFWEB tengan una clasificacion
propia (ICDE, ICLD, SGP Educacion...). Decisiones del usuario:

1. Un solo campo "Tipo de fuente" (SIIFWEB, Regalias u Otra) en lugar de tres casillas.
2. En la matriz de regalias, la fuente de regalias suma en la columna de su clasificacion; la
   SIIFWEB, en Valor otros; la de otro tipo, en Valor otras fuentes no SUIFP. La regla se explica
   en un globo de ayuda en la tarjeta de la matriz, en Reportes.
3. Las clasificaciones de `modelos-metas/ClasificacionFuentesSiifweb.xlsx` se suben; las demas
   fuentes las clasifica el equipo en el admin.
4. La fuente "Nación" de regalias se deja como esta. El rol Regalias solo ve las fuentes.

- **Modelo.** `siifweb.Fuente` gana `tipo`, `clasificacion_siifweb` (FK al catalogo nuevo
  `ClasificacionFuenteSiifweb`) y `clasificacion_regalias` (SGR, Nacion, Otros, Otras no SUIFP);
  `codigo` pasa a ser opcional. Una restriccion de la base exige un solo tipo con lo suyo: las
  SIIFWEB con codigo y sin clasificacion de regalias; las de regalias sin codigo, con su
  clasificacion de regalias y sin la SIIFWEB; las otras sin codigo ni clasificacion. Las que no
  tienen codigo no se repiten por nombre. `Fuente.clean` da los mismos mensajes en el formulario.
- **Por que sin codigo las de regalias y las otras:** el cargue de SIIFWEB busca la fuente por
  codigo y el CUIPO la homologa por codigo. Sin codigo, nunca se confunden con una que llegue en
  un reporte. El cargue sigue igual: lo nuevo entra como SIIFWEB sin clasificar.
- **Migraciones.** `siifweb/0032` (esquema), `siifweb/0033` (las 7 clasificaciones, con
  "CRÉDITO" aunque ninguna fuente la tiene todavia, y las 72 fuentes del archivo, por codigo),
  `cuipo/0007` (la homologacion solo ofrece fuentes SIIFWEB; no cambia la tabla) y
  `regalias/0014` a `0016` (columna nueva, paso de las 8 `FuenteSGR` a fuentes de tipo regalias
  con su nombre y clasificacion, la programacion apuntando a ellas, y borrado de `FuenteSGR`).
  `regalias/0011` deja de exigir los permisos de `FuenteSGR` en una base nueva. **Llevan datos a
  Supabase: respaldar antes del push.** Para volver atras, la copia de Supabase.
- **Revision antes de migrar (produccion, solo lectura).** 4 proyectos de regalias con 6 filas
  de programacion, todas con fuentes SGR: sus valores por clasificacion y su total dan igual con
  la fuente unica. 1 proyecto de SIIFWEB con 2 filas (fuentes 1, ICLD, y 7, Cofinanciacion
  Nacion): no cambia, la fuente es la misma fila.
- **Pantallas.**
  - Fuentes (Configuracion): tipo en opciones de radio, y los campos de cada tipo aparecen segun
    el tipo; columnas de tipo y clasificacion, y filtros por tipo y por cada clasificacion.
    Clasificacion de fuentes, con cuantas fuentes tiene cada una. El rol Regalias ve el listado
    en su seccion del menu, sin las columnas ni los filtros del CUIPO.
  - Programacion de regalias: el buscador ofrece todas las fuentes, primero las de regalias,
    luego las SIIFWEB y las otras; antes del nombre va la clasificacion de regalias, el codigo o
    "Otra".
  - Programacion de SIIFWEB: primero las SIIFWEB por codigo, luego las demas por nombre.
  - Reportes: globo de ayuda en la tarjeta de la matriz de regalias.
- **Permisos.** Regalias: `view_fuente` y `view_clasificacionfuentesiifweb`; se le quitan los de
  `FuenteSGR`. Seguimiento y Consulta siguen viendo solo su modulo en el menu.

**Pendiente (anotado para despues, a pedido del usuario).** Si alguien cambia una fuente SIIFWEB
existente a "regalias" u "otra", el formulario la rechaza porque conserva el codigo, pero el error
sale en el campo Codigo, que se oculta al cambiar el tipo. El caso no debe pasar (una fuente del
cargue no se vuelve de regalias); si se atiende, el mensaje va en el campo Tipo: "Una fuente con
codigo de SIIFWEB no cambia de tipo".

**Pruebas.** `siifweb/tests/test_fuentes.py`, nueva; ajustadas `regalias/tests/test_programacion.py`
(fuentes de la tabla unica, columnas de la matriz por tipo, orden del buscador) y
`regalias/tests/test_roles.py`. Suite completa: 817, todas pasan.

## 36. Programacion de SIIFWEB por el catalogo PIIP, igual a regalias (30 de noviembre)

En la rama `programacion-por-catalogo-piip`, desde `main`. Pedido del usuario: en la programacion
de los proyectos de SIIFWEB, la financiera por producto y la fisica por indicador del catalogo
PIIP, en lugar de la meta del plan, "para que este alineado con regalias y porque ademas, haya
proyectos formulados con indicadores que no estan en pdd".

- **Modelos.** `ProgramacionFinanciera.meta` pasa a `producto` (FK `ProductoCatalogo`) y
  `ProgramacionFisica.meta` a `indicador` (FK `IndicadorCatalogo`), los mismos campos de regalias.
  Las combinaciones unicas son proyecto, vigencia, entidad, fuente y producto, y proyecto,
  vigencia e indicador.
- **Migraciones.** `0034` (columnas nuevas), `0035` (datos) y `0036` (sin la meta). La `0035` lleva
  cada meta al indicador del catalogo homologado con el indicador del plan de la meta (o al de su
  mismo codigo): la fisica a ese indicador y la financiera a su producto. Si una meta no tiene
  indicador en el catalogo, se detiene; si dos metas caen en el mismo producto o indicador, suma.
- **Revision en produccion antes de migrar (solo lectura).** Un proyecto con programacion, el
  202600000028417 (PAE 2027): meta MT065, indicador del plan 220102800 "Raciones contratadas",
  producto 2201028. En el catalogo PIIP esta el indicador 220102800 del producto 2201028, homologado
  con ese indicador del plan, y es el mismo de la ficha PIIP del proyecto (meta 2027: 1.804.013,
  igual a la programacion fisica). Quedan 2 filas financieras en el producto 2201028 (fuentes 1 y
  7) y 1 fisica en el indicador 220102800. Ninguna meta del plan tiene mas de un indicador del
  catalogo homologado.
- **Una sola pantalla para SIIFWEB y regalias.** La logica de regalias (que era una copia adaptada
  de la de SIIFWEB) paso a `siifweb/programacion_financiera.py` y trabaja con las dos apps; las
  vistas, a `siifweb/programacion_admin.py` (`ProgramacionDelProyectoMixin`, que usan
  `ProyectoAdmin` y `ProyectoRegaliasAdmin`); las plantillas parciales son las de `siifweb/`, y
  `regalias/programacion.html` extiende la pagina de SIIFWEB y solo cambia el encabezado.
  `regalias/programacion.py` queda con el orden de las fuentes (primero las de regalias). Las
  direcciones de cada app no cambian.
- **Lo que cambia en SIIFWEB al programar.** Columnas por producto, filas de la fisica por
  indicador con su producto y unidad; el buscador ofrece todo el catalogo con sus versiones; salen
  primero (marcados) los de la otra pestana; una vigencia financiera nueva trae los productos de la
  fisica; el aviso de descuadre es por producto. Ya no se marcan las metas de "Programacion de
  proyectos" (ese modulo sigue por meta y no cambia).
- **Otras pantallas.** La lista de proyectos de SIIFWEB: la columna "Metas y programacion" pasa a
  "Indicadores y programacion". Los listados de programacion del admin, por producto e indicador.
- **Reporte de Excel.** `sql/vista_seguimiento_proyectos.sql`: PROGRAMACION FINANCIERA lleva el
  codigo del producto y META VIGENCIA PROGRAMADA el del indicador (los nombres de las columnas no
  cambian); `sql/auditoria_consulta_original.sql`, igual. **La vista usa `meta_id`: hay que
  borrarla en Supabase antes del push (si no, el migrate de Railway falla) y crearla otra vez
  despues, con el grant a `reporte_excel`.**

**Pruebas.** `siifweb/tests/test_programacion_financiera.py` reescrita por producto e indicador
(con una prueba de un indicador que no esta en el plan); ajustada `test_lista_proyectos.py`.

## 37. Modulo de convocatorias (app `convocatorias`, 30 de noviembre)

En la rama `modulo-convocatorias`, desde `main`. Pedido del usuario: una app aparte con los modelos
de convocatorias y proyectos de la app del equipo (`Estudio/Django/convocatorias`, app
`contenido`), adaptada a este sistema.

- **Cambios a los modelos (decisiones del usuario):**
  - la dependencia es `siifweb.DependenciaResponsable` (varias en la convocatoria, una en el
    proyecto); los sectores, `siifweb.SectorMGA`;
  - la ubicacion pasa a paises (catalogo `Pais`); quienes pueden participar y el publico
    priorizado, de texto a catalogos (`Participante` y `Publico`);
  - los indicadores MGA del proyecto van por meta del plan (`siifweb.MetaIndicador`), y las
    fuentes son las del listado unico (`siifweb.Fuente`);
  - los valores (monto, comprometido y pagado) son `Decimal(20,5)` con un campo de moneda (COP,
    USD, EUR), sin la libreria djmoney.
- **Adaptaciones al sistema:** los municipios son `siifweb.Municipio`; la vigencia, las del
  sistema (`listado_vigencias_metas`) y no un catalogo; los catalogos propios de la app original
  (dependencias, sectores, municipios, vigencias, indicadores y fuentes) no se traen; el estado
  de la convocatoria (abierta, proxima, cerrada o fechas incompletas) y la etapa del proyecto
  (el ultimo paso con fecha) se calculan, no se guardan; una convocatoria con proyectos no se
  borra; los comentarios guardan quien los escribio. Nombres en singular: `Convocatoria`,
  `ProyectoConvocatoria`, `BeneficiarioProyecto`, `MetaProyectoConvocatoria`,
  `FuenteProyectoConvocatoria`, `ComentarioProyectoConvocatoria`, `TipoBeneficiario`...
- **Pantallas:** solo el admin (decision del usuario). Convocatorias y proyectos con lista propia,
  como las de proyectos de SIIFWEB y regalias, con conteos por estado y por etapa; el proyecto
  lleva en pestanas beneficiarios, indicadores MGA, fuentes y comentarios. Los reportes publicos y
  la tarjeta de la convocatoria de la app original quedan para despues.
- **Acceso:** el rol Convocatorias (migracion `0002`) ve todo el modulo (la app original filtraba
  por las dependencias del usuario). Agrega, cambia y ve convocatorias, proyectos y catalogos;
  no borra convocatorias ni proyectos. De SIIFWEB solo ve lo que piden los campos.
- **Datos:** la app original solo tenia datos de prueba (2 convocatorias, 2 proyectos): no se
  migran.

**Pruebas.** `convocatorias/tests/test_convocatorias.py`: reglas de los modelos, listas, filtros,
formulario con pestanas, autor de los comentarios y el rol.

## 38. Programacion del proyecto de convocatorias en pantalla propia (30 de noviembre)

Pedido del usuario: los beneficiarios, los indicadores MGA y las fuentes de financiacion del
proyecto de convocatorias, que eran pestanas en linea del formulario, en una vista propia como la
programacion fisica y financiera de regalias y SIIFWEB, con un solo boton "Programacion".

- **Pantalla:** `<id>/programacion/` con tres pestanas (`?panel=beneficiarios|metas|fuentes`).
  Beneficiarios: un numero entero por tipo. Indicadores MGA: bloques por vigencia con la meta del
  plan, su unidad y el valor. Fuentes: bloques por vigencia con comprometido, pagado y moneda; una
  fuente sin valores se borra. Agregar o quitar no guarda; Guardar deja la pestana como se ve.
- **Codigo:** `convocatorias/detalle.py` (logica) y las vistas en `ProyectoConvocatoriaAdmin`
  (`programacion`, `pf_matriz`, `pf_guardar`, `pf_elegir`). Reutiliza de la programacion la ventana
  de agregar (que ahora acepta `titulo`, `placeholder` y `enlace_agregar`) y los estilos y el
  script, que pasaron a `siifweb/_programacion_estilos.html` y `siifweb/_programacion_script.html`.
- **Formulario del proyecto:** quedan General y Comentarios. Sin migraciones.

**Pruebas.** En `convocatorias/tests/test_convocatorias.py`, la clase `PantallaDelProyecto`.

## 39. Comentarios del proyecto de convocatorias en pantalla propia (30 de noviembre)

Pedido del usuario: los comentarios del proyecto de convocatorias tambien como boton del detalle.

- **Pantalla compartida:** la de comentarios de regalias paso a `siifweb/comentarios_admin.py`
  (`ComentariosDelProyectoMixin`) y `siifweb/comentarios_proyecto.html`; la usan regalias y
  convocatorias. Solo su autor modifica o borra un comentario, y solo durante 5 dias.
  Regalias conserva "Importado de la matriz" para los comentarios sin autor.
- **Convocatorias:** `ComentarioProyectoConvocatoria` gana `DIAS_EDITABLE`, `editable` y `es_de`
  (sin migracion). El formulario del proyecto queda sin pestanas en linea; el detalle lleva los
  botones Programacion y Comentarios.

**Pruebas.** En `convocatorias/tests/test_convocatorias.py`, la pantalla de comentarios, un
comentario ajeno o de mas de 5 dias y el rol; las de regalias siguen igual.

## 40. Monedas de la Matriz de Convocatorias (30 de noviembre)

Pedido del usuario: agregar las monedas que faltan para migrar la matriz, sin campos nuevos.

- `Moneda` suma GBP, AUD, JPY y NOK (montos en libras, dólares australianos, yenes y coronas
  noruegas). `0003_monedas_de_la_matriz` solo cambia las opciones de `moneda` en la convocatoria y
  en las fuentes del proyecto: no toca datos.
- Plan de la migración en `docs/PLAN_MIGRACION_CONVOCATORIAS.md`; propuesta de homologación en
  `modelos-metas/homologacion_convocatorias.xlsx`.

**Pruebas.** `test_las_monedas_de_la_matriz` en `convocatorias/tests/test_convocatorias.py`.

## 41. Comentarios de la convocatoria (30 de noviembre)

Pedido del usuario: comentarios tambien en la convocatoria, para migrar ahi lo de la Matriz de
Convocatorias SDP que no tiene campo.

- **Modelo:** `ComentarioConvocatoria` (convocatoria, texto, usuario). La logica de los 5 dias pasa
  a `ComentarioConPlazo` (abstracto), que comparte con `ComentarioProyectoConvocatoria` sin cambiarle
  la tabla. Migracion `0004_comentarios_de_la_convocatoria`, que tambien da los permisos al rol
  Convocatorias.
- **Pantalla:** boton "Comentarios" en el detalle de la convocatoria, con la pantalla compartida de
  `siifweb/comentarios_admin.py`, que ahora acepta otro objeto (`CAMPO_DE_COMENTARIOS` y
  `TEXTO_VOLVER`). En convocatorias los comentarios sin autor salen como "Importado de la matriz".
- **Migracion de la matriz:** el plan y la homologacion quedan con las respuestas del usuario
  (Juventud en Inclusion Social, Macroproyectos en Proyectos Estrategicos, alcaldias sin
  dependencia, la Subregion Sabanas con sus 9 municipios, "Sucre" como municipio; no migran los 21
  proyectos con varias metas posibles ni las 7 filas que no son proyecto).

**Pruebas.** `test_los_comentarios_de_la_convocatoria` y `test_agrega_comentarios_de_la_convocatoria`;
la del rol cuenta los permisos de la `0004`.

## 42. Convocantes y carga de la Matriz de Convocatorias SDP (30 de noviembre)

Pedido del usuario: la entidad que abre la convocatoria (columna FUENTES de la matriz) como aliado
"Convocante" con su pais, en un campo propio; sacar el proyecto "INICIATIVA"; cargar la matriz.

- **Campo:** `Convocatoria.convocantes`, M2M a `Aliado` (`0005_convocantes`). Son varios porque dos
  convocatorias las abren dos o tres entidades. En el formulario va despues del nombre; en la lista,
  "Convoca: ..." debajo del nombre, un filtro que solo ofrece los aliados que abren alguna
  convocatoria, y la busqueda por su nombre.
- **Carga:** `0006_datos_matriz_de_convocatorias` lee `migrations/datos/matriz_convocatorias_sdp.json`
  (lo genera `modelos-metas/generar_homologacion_convocatorias.py`):
  - 117 convocatorias con 83 convocantes (clasificacion "Convocante"), su pais (13) y un comentario
    sin autor con el ID de la matriz, las fechas escritas como texto, las observaciones y el texto
    de quienes pueden participar;
  - 21 proyectos con dependencia, responsable, municipios, aliados, beneficiarios, meta del plan y un
    comentario sin autor con lo que no tiene campo. No van los 21 con varias metas posibles, las 7
    filas que no son proyecto ni "INICIATIVA". Tres proyectos traen la meta sin valor: queda en el
    comentario;
  - a la convocatoria digitada por el usuario (ID 136) le pone su convocante (Minciencias).
  Catalogos por nombre sin mayusculas ni tildes (usa los que ya estan); dependencias, municipios y
  metas por nombre o codigo, y si falta uno no carga nada. Convocatorias por nombre y proyectos por
  nombre dentro de su convocatoria: correrla otra vez no duplica. Las fechas de la matriz son dias:
  apertura a las 00:00 y cierre a las 23:59. En una base sin reportes de SIIFWEB (pruebas o
  instalacion nueva) no carga. Revertirla borra solo lo que trajo.

**Pruebas.** `convocatorias/tests/test_matriz.py`: la carga con datos pequenos (campos, catalogos que
ya estan, no duplica, se detiene si falta una referencia, no carga sin reportes, deshacer), el
archivo (cuanto trae y las decisiones del usuario) y los convocantes en la lista, el filtro y la
busqueda.

## 43. Fichas de la convocatoria y del proyecto (30 de noviembre)

Pedido del usuario: una ficha en el detalle de la convocatoria y del proyecto, como la ficha de
ejecucion de SIIFWEB, con lo diligenciado en el formulario.

- **Boton "Ficha"** (`<id>/ficha/`, el primero del detalle) en los dos. Pide el permiso de ver.
- **Carpeta en las listas** (pedido despues): en cada fila de convocatorias y de proyectos, el icono
  de carpeta con "Ficha" abre la ficha, como la carpeta de contratos en regalias.
- **Contenido:** las secciones del formulario en su orden, campo y valor por renglon (los vacios con
  guion). El monto sale con su moneda solo si la convocatoria lo especifica; la convocatoria suma su
  estado y los dias para el cierre, y el proyecto su etapa. En la del proyecto, la convocatoria lleva
  a su ficha.
- **Convocatoria:** la tabla de sus proyectos (dependencia, responsable, etapa y postulacion). El
  nombre abre una ventana con el detalle del proyecto, sin salir de la pagina, con enlaces a su ficha
  y a su formulario.
- **Proyecto:** beneficiarios, indicadores MGA y fuentes (cada uno si el usuario lo puede ver) y los
  comentarios, en solo lectura.
- Logica en `convocatorias/ficha.py`; plantillas `convocatorias/ficha.html`, `_ficha_secciones.html`
  y `_ficha_programacion.html`.

**Pruebas.** `convocatorias/tests/test_fichas.py`: el boton, la carpeta de las listas, el contenido de las dos fichas, la
ventana del proyecto, el permiso y el rol Convocatorias.

## 44. Programacion financiera de regalias sin producto (30 de noviembre)

Pedido del usuario: quitar el producto de la programacion financiera de regalias; revisandolo con
el equipo se determino que no es necesario. La de SIIFWEB sigue por producto.

- **Modelo:** `ProgramacionFinancieraRegalias` sin `producto`. La fila es unica por proyecto,
  vigencia, entidad aportante y fuente (`programacion_financiera_regalias_por_fuente`).
- **Migraciones:**
  - `0017_datos_financiera_suma_por_fuente`: lo que una fuente tenia en varios productos (mismo
    proyecto, vigencia y entidad) queda en una fila con la suma. Queda la fila mas antigua. El
    total del proyecto y sus valores por clasificacion no cambian. No se puede deshacer: el
    producto de cada valor queda en la copia de la base sacada antes de subir.
  - `0018_financiera_sin_producto`: quita el campo y cambia la restriccion.
  - Van separadas para que el cambio de datos y el de la tabla no queden en la misma transaccion
    en Postgres.
- **Pantalla:** la logica compartida (`siifweb/programacion_financiera.py`) lee del modelo si la
  financiera va por producto (`con_producto`).
  - Sin producto, cada vigencia muestra las entidades con sus fuentes y una sola columna "Valor
    <vigencia>", con el total de la entidad en su renglon y el total abajo.
  - No estan el boton "Producto" ni su ventana (`pf_elegir` responde 400).
  - Las casillas se llaman `v-<vigencia>-<entidad>-<fuente>`.
- **Entre las pestanas:** sin producto en la financiera, la financiera y la fisica de regalias no
  se cruzan. Una vigencia nueva no trae productos de la fisica, no hay aviso de descuadre y la
  ventana de indicadores no marca ninguno.
- **Admin de consulta** (`/admin/regalias/programacionfinancieraregalias/`): sin la columna
  producto.
- **Produccion antes del cambio:** 24 filas en 13 proyectos, todas con entidad. En 3 combinaciones
  la misma fuente tenia valor en varios productos:
  - 2020000020058, 2026, SGR 40%: tres productos que suman 14.525.812.035;
  - 2025002700021, 2025 y 2027, Asignaciones directas: dos productos con valor 1 en cada vigencia,
    que quedan en 2.
  - Quedan 20 filas.

**Pruebas.** `regalias/tests/test_programacion.py`:
- la financiera sin producto (casillas, columna, ventana y agregar producto);
- sin espejo ni descuadre;
- la suma de la migracion 0017.

Probado en la sqlite local con dos filas de prueba en otros productos de una misma fuente. La
suma quedo en la fila original y despues se le devolvio su valor.

## 45. Fuentes de regalias: Incluida SUIFP (30 de noviembre)

Pedido del usuario: en el formulario de las fuentes de regalias, una casilla "Incluida SUIFP". En
GESPROY las fuentes que no son de regalias se marcan con Si cuando hacen parte del SUIFP.

- **Campo:** `Fuente.incluida_suifp` (booleano, por defecto no).
  - El formulario de Fuentes solo lo muestra cuando el tipo es "Fuente de regalias", como la
    clasificacion de regalias.
  - La lista de fuentes tiene la columna "Incluida SUIFP", vacia en las que no son de regalias.
- **Decisiones del usuario:**
  - Es **informativo**: la columna de la matriz de regalias sigue saliendo de la clasificacion.
  - Solo en las de regalias.
- **Reglas:**
  - Una fuente de "Otras fuentes no SUIFP" no se puede marcar: `Fuente.clean` lo dice en el campo, y
    la base lo exige con la restriccion `fuente_incluida_suifp_solo_regalias`, que tampoco lo deja en
    las SIIFWEB ni en las de otro tipo.
  - `Fuente.clean` lo desmarca si la fuente cambia a otro tipo.
- **Migraciones:**
  - `siifweb/0037_fuente_incluida_suifp`: el campo y la restriccion.
  - `0038_datos_incluida_suifp`: marca la fuente de regalias "Propios incluidos en SUIFP". Las demas
    quedan sin marcar para que el equipo las revise.

**Pruebas.** `siifweb/tests/test_fuentes.py`:
- la restriccion y `clean`;
- que no cambia la columna de la matriz;
- la migracion de datos;
- el formulario (marcar, y el error en "Otras fuentes no SUIFP") y la columna de la lista.

## 46. Lista de regalias: todos los valores por clasificacion (30 de noviembre)

Pedido del usuario: la columna Valores de la lista de proyectos de regalias mostraba el total y el
SGR. Ahora muestra tambien Nacion, Otros y Otras no SUIFP, para ver que proyectos tienen cuales.

- El total sale si el proyecto lo tiene. Cada clasificacion sale solo con valor: sin el cero, que
  queda en las que no usa un proyecto con programacion. El SGR en cero ya no sale.
- Cada etiqueta lleva el nombre completo del campo al pasar el mouse ("Valor otras fuentes no
  SUIFP").
- El encabezado ordena tambien por Nacion, Otros y Otras no SUIFP.
- `ProyectoRegaliasAdmin.VALORES_DE_LA_LISTA` y `regalias/proyectos_lista.html`.

**Pruebas.** `regalias/tests/test_lista_proyectos.py`: las clasificaciones que salen (sin las que
estan en cero), la etiqueta y el orden.

## 47. Regalias: seguimiento fisico con evidencias (1 de diciembre)

Pedido del usuario: un seguimiento de la ejecucion fisica de los proyectos de regalias, por vigencia
y mes de reporte, con sus evidencias. Se ajusto en la misma sesion:
- el avance no es un porcentaje de 0 a 100, es el avance de la meta de cada indicador;
- no todos los indicadores se reportan cada mes;
- el seguimiento se modifica durante un plazo, como las observaciones, y ese plazo es un modelo;
- la vigencia del reporte puede no ser una programada: va hasta la del año en curso (despues del
  despliegue de `cbd9830`, sin migracion);
- cada seguimiento lleva tambien la vigencia programada sobre la que se reporta, porque un indicador
  puede programarse en varias vigencias (migraciones 0023 a 0025). Lo unico pasa a ser el avance de un
  indicador por proyecto, vigencia del reporte, mes y vigencia programada: el mismo indicador se
  reporta dos veces en un mes solo sobre vigencias programadas distintas (correccion del usuario).

- **Modelos** (`regalias/models.py`, migracion 0019):
  - `SeguimientoFisicoRegalias`: proyecto, vigencia del reporte (hasta el año en curso), mes,
    vigencia programada y usuario. La restriccion `seguimiento_fisico_regalias_por_mes` (uno por
    proyecto, vigencia y mes) salio con la 0023: en un mes puede haber varios, sobre distintas
    vigencias programadas.
  - Migraciones 0023 a 0025: la 0023 agrega `vigencia_programada` vacia y quita la restriccion; la 0024
    la llena en los que ya habia (en produccion, ninguno): la del reporte si esta programada, si no la
    mas reciente anterior, si no la mas reciente; la 0025 la deja obligatoria.
  - `AvanceIndicadorRegalias`: el avance de cada indicador en el seguimiento, en la unidad del
    indicador, con `_valor_programado` (20 digitos, 5 decimales) y sin negativos. Uno por indicador en
    cada seguimiento (`avance_indicador_regalias_unico`).
  - `EvidenciaSeguimientoRegalias`: seguimiento, descripcion y la evidencia (FileField en
    `regalias/evidencias/<bpin>/<vigencia>-<mes>/`), con el nombre original, el hash y el usuario.
  - `PlazoModificacion` (migraciones 0021 y 0022): por reporte (por ahora, el seguimiento fisico), hasta
    cuantos dias despues de creado su autor lo puede modificar. La 0022 deja 5 dias; si falta, son 5.
    Esta en el menu de Regalias; el rol Regalias lo ve y no lo cambia.
- **Decisiones del usuario:**
  - El avance va por indicador dentro del seguimiento: uno por cada indicador programado en la
    vigencia programada elegida, al lado de su meta.
  - Es acumulado: se compara directo con la meta de la vigencia programada (`12,5 de 20 Kilometros
    (62,5 %)`).
  - Un indicador tiene un solo avance por proyecto, vigencia del reporte, mes y vigencia programada,
    en cualquier seguimiento. Lo revisa el formulario: esos datos estan en el seguimiento y el
    indicador en el avance.
- **Reglas** (`regalias/seguimiento.py`):
  - La vigencia del reporte va de 2017 hasta la del año en curso (`listado_vigencias`), programada o
    no. La vigencia programada es una de la programacion fisica del proyecto, y el formulario muestra
    solo los indicadores programados en ella, con su meta (un bloque por vigencia programada; el
    script muestra el de la elegida). Sin programacion fisica no hay indicadores: la pantalla lo
    avisa y no ofrece agregar.
  - Un indicador puede no reportarse en un mes (queda vacio), pero va al menos uno. El avance puede
    pasar la meta.
  - Al cambiar un seguimiento se cambian las dos vigencias, el mes y los avances. Vaciar un avance lo
    quita. Si cambia la vigencia programada, salen los avances de los indicadores que no estan en la
    nueva; si no, el avance de un indicador que se quito de la programacion se conserva, sin meta.
  - Como las observaciones: solo quien lo reporto lo modifica (mes, avances, cargar o borrar
    evidencias, borrarlo), y solo durante los dias de su plazo de modificacion. La ventana dice hasta
    cuando.
  - Las evidencias se pueden repetir, por nombre o por contenido. Al principio no se dejaba (ni por
    nombre ni por hash, en todo el proyecto); el usuario lo quito despues del despliegue de `2f4729d`.
    Con el mismo nombre en la misma carpeta, el almacenamiento le agrega un sufijo al archivo, asi
    que ninguno reemplaza a otro. El hash queda como registro.
  - Un seguimiento con evidencias no se borra: primero sus evidencias. Borrar una evidencia borra su
    archivo del almacenamiento.
  - No toca el avance fisico del proyecto, que sigue llegando con CG-carga.
- **Pantalla:** boton "Seguimiento fisico" en el formulario del proyecto y un "+" sin texto junto al
  BPIN en la lista (el ultimo mes reportado, al pasar el mouse). La casilla del archivo lleva su recuadro
  y el boton de elegir visible: el preflight de Tailwind les quitaba borde y fondo. Arriba el formulario para agregar (vigencia, mes, avances de los indicadores
  de la vigencia elegida y evidencias, con "Otra evidencia"); abajo los seguimientos, con el avance de
  cada indicador en la fila, y cada uno abre una ventana con sus evidencias para cargar mas, cambiar o
  borrar. La ventana no repite el avance de los indicadores (pedido del usuario). Una linea separa cada
  indicador en los formularios (pedido del usuario), y la tabla tiene la columna Programada.
- **Lista de proyectos** (pedido del usuario): columna "Ultimo avance reportado", a quien ve el
  seguimiento. Por indicador, una linea por vigencia del reporte con el avance del ultimo mes
  reportado en ella (`2025 - 20 Kilometros`), en el formato de "Indicadores y programacion". Si ese mes
  tiene avances sobre varias vigencias programadas, una linea por cada una, con la programada
  (`2026 (programada 2025) - 5 Kilometros`). `regalias.seguimiento.ultimo_avance_por_vigencia`.
- **Permisos** (migracion 0020): el rol Regalias agrega, cambia, ve y borra el seguimiento; agrega, ve
  y borra evidencias.

**Pruebas.** `regalias/tests/test_seguimiento_fisico.py`: la vigencia programada y sus indicadores,
un avance por indicador en el mes y la vigencia programada, la migracion 0024, los avances (no todos, al menos uno), las evidencias repetidas (se dejan, sin
reemplazar el archivo anterior), cambiar y borrar, el plazo y el autor, la lista y los permisos. `test_roles.py`, con los permisos nuevos.

## 48. Gunicorn con hilos (1 de diciembre)

Pedido del usuario, despues de revisar por que demoraba cargar una evidencia: cada carga hace unas
20 consultas a la base y 2 operaciones sobre el bucket de Supabase. Medido desde el equipo del
usuario, cada consulta tarda unos 110 ms y cada operacion del bucket de 150 ms a 1,5 s; en local
con disco y sqlite, la misma carga tarda 0,01 s. Con 2 procesos sincronos, mientras uno esperaba a
Supabase no atendia a nadie mas.

- `railway.toml`: `--worker-class gthread --threads 4` (2 procesos, hasta 8 solicitudes a la vez).
- Cada hilo guarda su conexion a la base (`conn_max_age=600`): hasta 8 conexiones al pooler de
  Supabase en modo sesion (puerto 5432), que tiene un tope por plan. Si aparece "max clients
  reached", bajar `--threads`.
- Quedan sin hacer: revisar la region de Railway frente a la base (us-east-1) y medir en produccion
  el tiempo de cada paso.

## 49. Ficha de ejecucion, avance financiero y CUIPO sin textos de ayuda (1 de diciembre)

Pedido del usuario:

- Las tarjetas de totales (SIIFWEB y SECOP II) quedan solo con la etiqueta y la cifra, sin la nota
  de debajo ("cupo apartado en CDP", "contratos electronicos adjudicados", etc.). En
  `siifweb/admin.py`, `totales_tarjetas` es `(etiqueta, valor)` y `secop_tarjetas`
  `(etiqueta, valor, es_dinero)`.
- Sin la linea bajo los titulos de Contratos y Reservas.
- Sin los globos de ayuda de Indicadores de producto, Cadena de ejecucion por vigencia y, en el
  avance financiero, Periodo y filtros (los demas siguen).
- "Causada(s)" pasa a "registrada(s)": "Sin obligaciones registradas", el globo de Obligaciones
  ("Se registra contra un RP") y el inline del RP ("Obligaciones registradas contra este RP").
- Las clasificaciones de arriba (por ejemplo POAI 2027) van como texto en negrilla, sin recuadro.
- Seguimiento fisico de regalias: sin la nota "Al menos uno; el que no se reporta este mes queda
  vacio" bajo "Avance acumulado de cada indicador" (la regla la sigue revisando el formulario).
- Avance financiero: las tarjetas sin nota (`tarjetas` es `(etiqueta, valor, es_dinero)`) y sin la
  linea bajo "Proyectos de ...".
- Distribucion del CUIPO: la validacion ya no muestra "N errores y M advertencias"; la lista sigue,
  y el globo dice que los errores van en rojo y las advertencias en cafe.
- Formularios de metas ODS, indicadores PDD y metas: sin el texto de ayuda de Productos MGA, Programas
  PDD e Indicadores PDD. Lo que explicaban queda como comentario en `siifweb/models.py`. Migracion
  `siifweb/0039_sin_textos_de_ayuda_en_metas` (solo estado; `sqlmigrate` no da SQL).
- Divisores un poco mas oscuros en el tema claro, en todas las pantallas del admin. Primero se
  probo base-300 y se vio demasiado oscuro; quedo `--color-divisor`, a medio camino entre base-200
  y base-300 (`color-mix`), definido en `admin_styles.css`:
  - `static/css/admin_styles.css`: el borde por defecto de Unfold y la clase `border-base-200` pasan
    a `--color-divisor`. Va dentro de las capas de Tailwind (`base` y `utilities`) para que las clases de
    color de Unfold sigan mandando; como esta hoja carga antes que la de Unfold, empieza fijando el
    mismo orden de capas.
  - En los estilos propios de cada pantalla (ficha, seguimiento fisico, contratos, CUIPO,
    convocatorias, tablero, listas, programacion, comentarios y observaciones), base-200 pasa a
    `var(--color-divisor)` y base-100 (entre filas) a base-200. Los bordes que ya eran base-300
    siguen igual.

## 50. Reportes sin columnas ni formato en las tarjetas (2 de diciembre)

Pedido del usuario: las tarjetas de la pagina de Reportes quedan con el icono y el titulo, sin la linea
"N columnas - Excel" (ni "Tres hojas con fórmulas - Excel" en la matriz de regalias). El globo de la
matriz sobre como se agrupan las fuentes sigue.

## 51. Ficha de la meta: responsable y ODS en texto (2 de diciembre)

Pedido del usuario, en `siifweb/ficha_meta.html`:

- Las dependencias responsables van como en la ficha de ejecucion: "Responsable: ..." en gris bajo el
  titulo, una debajo de la otra, sin recuadros.
- Los ODS quedan en texto normal bajo su etiqueta, uno por linea, sin recuadro.

## 52. Reporte de seguimiento fisico de regalias (2 de diciembre)

Pedido del usuario: un cuarto reporte en la pagina Reportes, **Seguimiento físico de regalías**
(`regalias/reporte_seguimiento.py`; la pagina y la descarga son las de los otros, `_pagina_reporte`).

- Columnas: BPIN, Entidad o Secretaría, Nombre del Proyecto, Código Producto, Producto, UMP (el "medido a
  través de" del producto), Código Indicador, Indicador, UMI (unidad del indicador), Tipo de Indicador
  ("Principal" o "Secundario" segun `IndicadorCatalogo.principal`), Vigencia Programada, Meta Vigencia,
  Vigencia Reportada, Mes Reportado, Número Mes Reportado (de apoyo, pedido despues) y Avance Ejecutado.
- Una fila por indicador programado en cada vigencia (programacion fisica) y por cada avance reportado
  sobre esa vigencia programada, del reporte mas antiguo al mas reciente. Un indicador programado sin
  reportes sale una vez, con el reporte vacio. Un avance cuyo indicador ya no esta programado en su
  vigencia programada tambien sale, con la meta vacia.
- Entidad o Secretaría: la dependencia del proyecto; si no tiene, la entidad ejecutora.
- Filtros: vigencia programada (todas las del sistema, no solo las ya programadas; sin ninguna elegida
  trae todas), clasificacion, entidad o secretaria, BPIN y nombre.
- Permiso: `regalias.view_seguimientofisicoregalias`, y solo las hojas de la matriz (departamento,
  descentralizadas, municipios) que el usuario ve.
- Excel como rango, sin formato de tabla (pedido del usuario): `a_excel(..., como_tabla=False)`. Los
  otros tres reportes siguen como Tabla de Excel.

## 53. Avance financiero sin filtro de vigencia ni aviso de periodo vacio (2 de diciembre)

Pedido del usuario: el corte es por fechas (Desde y Hasta), asi que se quita el filtro de vigencia; un
`?vigencia=` de un enlace viejo se ignora para que no recorte sin que se vea (`tablero.Filtros` conserva
el parametro). Tambien se quita el aviso "El periodo elegido no registra movimientos..."; queda "Último
cargue realizado".

## 54. Una sola lista de vigencias, desde 2010 (2 de diciembre)

Pedido del usuario: `listado_vigencias` y `listado_vigencias_metas` (`siifweb/models.py`) quedan en una
sola, `listado_vigencias`, de **2010** (regalias tiene proyectos de 2012) a **tres años despues del año en
curso** (el mismo tope que tenia la de metas: `range(2010, año + 4)`).

- Todas las referencias pasan a `listado_vigencias`, tambien en las migraciones viejas: es solo el nombre de
  la funcion de choices, que no va a la base; `makemigrations --check` no detecta cambios.
- La vigencia del reporte del seguimiento fisico de regalias sigue llegando solo al año en curso: el
  formulario corta las futuras.
- Revisado en produccion (solo lectura, 2/12/2026): en los 21 campos con estas choices ninguna fila queda
  fuera de 2010-2029 (los valores van de 2017 a 2027).

## 55. Seguimiento fisico sin la nota de la vigencia programada (2 de diciembre)

Pedido del usuario: se quita "Elija la vigencia programada para ver sus indicadores." de
`regalias/_avances_por_indicador.html` (y la linea del script que la mostraba u ocultaba). Mientras no se
elige la vigencia programada, el bloque de indicadores queda vacio.

## 56. Vistas de regalias para Excel en Supabase (2 de diciembre)

Pedido del usuario: como `reportes.seguimiento_proyectos`, una vista por hoja de la matriz de regalias para
el Excel por ODBC: `reportes.regalias_departamento`, `reportes.regalias_descentralizadas` y
`reportes.regalias_municipios` (scripts `sql/vista_regalias_*.sql`).

- Las columnas de la hoja en el mismo orden, sin las de formula: el equipo las pone en Excel con las formulas
  de la matriz.
- META PROGRAMADA (programacion fisica: vigencia - indicador - meta) y AVANCE META (seguimiento fisico:
  vigencia del reporte - mes - vigencia programada - indicador - avance) despues de SECTOR; en el
  departamento reemplazan al INDICADOR DE PRODUCTO MGA. La vigencia programada va en el avance porque 42 de
  los 45 reportes de hoy son sobre lo programado en otra vigencia.
- Un nombre de columna se acorto (limite de 63 bytes de Postgres).
- Creadas en produccion el 2/12/2026 con el usuario principal, con `grant select` para `reporte_excel`, despues
  de comparar las tres consultas con la matriz del aplicativo en solo lectura (58, 16 y 104 proyectos, sin
  diferencias).
- `regalias/tests/test_vistas_regalias.py` falla si la matriz cambia sus columnas y los scripts no;
  `siifweb/tests/test_sql_reportes.py` ahora revisa tambien las tablas `regalias_`.
- Como con la otra vista: una migracion que cambie o borre una columna que usan hace fallar el migrate de
  Railway; hay que borrar la vista antes de subirla y crearla de nuevo despues (`sql/README.md`).

## 57. Filtro de vigencia como desplegable en los reportes (2 de diciembre)

Pedido del usuario: en Reporte Financiero del proyecto, Proyectos programados y Seguimiento fisico de regalias
la vigencia pasa de una fila de casillas sueltas a un desplegable con casillas, junto a los demas filtros,
para elegir varias. Cerrado muestra las elegidas ("2025, 2026") o "Todas"; se cierra al hacer clic fuera.

- `siifweb/templates/siifweb/reporte.html`: `<details class="multi">` con las casillas `vigencia` de siempre,
  asi que los enlaces y la descarga no cambian.
- `ProyectoAdmin._reportes`: un solo `selector_de_vigencias(disponibles, etiqueta)` para los tres (antes
  `chips` y un diccionario aparte en regalias); el valor va ordenado y solo con vigencias de la lista.
- `siifweb/tests/test_reportes.py`: `test_la_vigencia_es_un_desplegable_con_casillas`.

## 58. Avance financiero: sin la ayuda de la gestion por dependencia (2 de diciembre)

Pedido del usuario: se quita el globo de ayuda ("Que muestra la tabla") del titulo "Gestion por dependencia
responsable" en `siifweb/tablero.html`. Prueba: `SinAyudaEnLaGestionPorDependencia` en
`siifweb/tests/test_tablero.py`.

## 59. Grupos del menu lateral sin mayusculas forzadas (2 de diciembre)

Pedido del usuario: los nombres de los grupos del panel lateral (Seguimiento, Regalías, Convocatorias...) ya no
se muestran en mayusculas, sino como estan escritos, con la primera letra en mayuscula.

- `static/css/admin_styles.css`: `#nav-sidebar h2` sin `text-transform: uppercase` ni espaciado de letras; la
  letra sube de 0.72rem a 0.8rem para que se lea en minusculas.
- "Plan de Desarrollo" pasa a "Plan de desarrollo" (`config/settings.py` y las pruebas que buscan el grupo por
  nombre). Las siglas se conservan: SIIFWEB, CUIPO, Catálogo PIIP, Listas CHIP.
- Prueba: `test_los_grupos_del_menu_lateral_sin_mayusculas_forzadas` en `siifweb/tests/test_admin_y_sistema.py`.

## 60. Ficha del proyecto: "Ejecución por vigencia", descargas en gris y sin la nota de fechas (2 de diciembre)

Pedido del usuario, en el panel SIIFWEB de `siifweb/ficha_proyecto.html`:

- "Cadena de ejecucion por vigencia" pasa a "Ejecución por vigencia".
- Los botones Descargar Excel y Descargar PDF de CDPs, RPs y obligaciones van en gris (borde base-300, texto e
  icono base-500) y no cambian al pasar el mouse; antes eran verdes con fondo gris al pasar.
- Se quita la nota "CDPs por fecha de disponibilidad, RPs por fecha de registro y obligaciones por fecha de
  obligación" del filtro de fechas (el usuario eligio quitarla).
- Prueba: `test_sin_la_nota_de_fechas_y_las_descargas_en_gris` en `siifweb/tests/test_ficha_proyecto.py`.

## 61. Vigencias hasta el año en curso + 11 (4 de diciembre)

Pedido del usuario: `listado_vigencias` (`siifweb/models.py`), la lista unica de vigencias del sistema, va de
2010 al año en curso + 11 (hoy 2037); antes llegaba a + 3 (2029). Motivo: un proyecto tiene meta fisica
programada en 2032 y puede haber posteriores.

- Sin migracion: los campos usan la funcion como `choices`, y Django guarda la referencia, no la lista
  (`makemigrations --check` sin cambios).
- Se amplian con ella los selectores y validaciones que la usan: programacion financiera y fisica, regalias,
  convocatorias, CUIPO, metas y el filtro de vigencia programada del reporte de seguimiento fisico. La
  vigencia del reporte del seguimiento fisico sigue cortada en el año en curso.
- Prueba: `test_el_filtro_ofrece_todas_las_vigencias` (`regalias/tests/test_reporte_seguimiento.py`) espera
  2010..año + 11 e incluye 2032.

## 62. Regalias: indicadores con meta total y acumulacion (4 de diciembre)

Pedido del usuario: un indicador puede no acumular (un centro de investigacion fortalecido en 2023, 2024 y
2025, 1 cada año, meta 1), y la programacion fisica no lo consideraba. Se agrega un modelo entre el proyecto y
la programacion fisica, solo en regalias por ahora (SIIFWEB tiene el mismo caso: en la formulacion PIIP hay 54
indicadores no acumulativos con varias vigencias).

- `ProgramacionIndicadorRegalias`: proyecto, indicador, `acumula` y `meta_total`. Unico por proyecto e
  indicador; meta mayor que cero (CHECK).
- `ProgramacionFisicaRegalias`: `indicador_programado`, vigencia y valor; unica por indicador programado y
  vigencia; valor mayor que cero (CHECK). Se quitan `proyecto` e `indicador` (salen del indicador programado;
  el modelo tiene propiedades con esos nombres).
- Cuadre al guardar (decision del usuario: exacto, revisado en la aplicacion dentro de la transaccion): si
  acumula, la suma de las vigencias es la meta total; si no, el maximo o el promedio (cualquiera de los dos,
  pedido del usuario). Un indicador sin vigencias se guarda: queda por programar.
- Pantalla (pedido del usuario, como las plataformas del gobierno): primero los indicadores con Acumula y Meta
  total (y lo programado: la suma, o "Maximo x - Promedio y"), despues las vigencias, cada una con todos los
  indicadores. Plantilla propia `regalias/_programacion_fisica.html`; `ProgramacionDelProyectoMixin` tiene
  `PLANTILLA_FISICA`. En el estado de la pestana la clave 0 es el bloque de indicadores.
- Migraciones 0026 (modelo nuevo y llave), 0027 (datos: cada par proyecto/indicador queda como que acumula,
  con la meta igual a la suma, decision del usuario; permisos del rol Regalias) y 0028 (quita las columnas
  viejas). En la sqlite local: 106 indicadores, todos cuadran, 113 filas conservadas. En produccion hay 137
  pares; 18 con varias vigencias para revisar.
- Se ajustan la lista de proyectos, el seguimiento fisico, el reporte de seguimiento fisico, el indicador MGA
  de la matriz, el admin (solo lectura, con el indicador programado) y las tres vistas de Excel
  (`sql/vista_regalias_*.sql`).
- Despliegue: la 0028 borra columnas que leen las vistas de regalias en Supabase. Antes de subir, respaldo de
  Supabase y borrar las tres vistas; despues, volver a crearlas.

## 63. Regalias: tipo de acumulacion en el seguimiento fisico y reporte de indicadores (5 de diciembre)

Pedidos del usuario, despues de desplegar el indicador programado (§62):

- Reporte "Seguimiento físico de regalías": columna "Tipo de Acumulación" despues de "Tipo de Indicador", con
  Acumulativo o No acumulativo, el del indicador programado. En un avance sobre una vigencia que ya no esta
  programada sale el del indicador en el proyecto, si sigue programado en otra vigencia.
- Reporte nuevo "Indicadores proyectos regalías" en la pagina Reportes (`regalias/reporte_indicadores.py`): una
  fila por indicador programado con BPIN, nombre del proyecto, responsable, codigo y nombre del producto, codigo
  y nombre del indicador, tipo de acumulacion y meta total. Responsable: la entidad o secretaria (en municipios,
  la entidad ejecutora), como "Entidad o Secretaría" del seguimiento fisico. Filtros: clasificacion,
  responsable, BPIN y nombre. Como el de seguimiento fisico: solo las hojas de la matriz que el usuario ve, y el
  Excel como rango sin formato de tabla. Pide ver los indicadores programados (el rol Regalías lo tiene).

## 64. Regalias: el cero se guarda en la programacion fisica (5 de diciembre)

Pedido del usuario: "el cero tambien es indicacion que una vigencia no se programo". Hasta ahora el cero se
leia como casilla vacia y no se guardaba, y una vigencia con solo ceros desaparecia al guardar.

- Migracion 0029: la restriccion de `ProgramacionFisicaRegalias.valor` pasa de mayor que cero a cero o mas
  (`programacion_fisica_regalias_no_negativa`). No toca columnas: las vistas de Excel no cambian.
- Pantalla (`regalias/programacion.py`): un 0 escrito deja fila; una casilla vacia no. El 0 guardado se ve
  como 0 y la vigencia sigue al abrir. En el cuadre el cero no cuenta (ni en la suma ni en el promedio, como ya
  hacia `ProgramacionIndicadorRegalias.cuadres`); un indicador con solo ceros no tiene que cuadrar. La
  sincronizacion es propia (`_sincronizar_vigencias`): la de SIIFWEB borra el cero.
- Una vigencia en cero es una vigencia programada como las demas (usuario: en PIIP hay un proyecto con 0
  programado en una vigencia y ejecucion reportada en ella): en el seguimiento fisico se le reporta avance (sin
  porcentaje, la meta es 0) y sale con 0 en la lista de proyectos, el reporte de seguimiento fisico y META
  PROGRAMADA de las vistas de Excel.

## 65. Programacion: el encabezado sin lo de cada vigencia y con el nombre completo (5 de diciembre)

Pedido del usuario: en el encabezado de la pantalla de programacion, "Valor programado (guardado)" ya no lleva lo
de cada vigencia entre parentesis (SIIFWEB y regalias, `_programacion_totales.html`; la logica solo calcula el
total). En regalias el nombre del proyecto sale completo (antes se cortaba en 120 caracteres; en SIIFWEB ya salia
completo).

## 66. Programacion: los avisos de guardado y de cambios pendientes en gris (5 de diciembre)

Pedido del usuario: "Guardado: ..." y "Hay cambios sin guardar." conservan su fondo (verde y amarillo) con el
texto en negro y en negrilla (primero se pidio gris), en todas las pestanas de programacion (`_programacion_estilos.html`, compartido con SIIFWEB y
convocatorias). Los errores siguen en rojo.

## 67. Comillas inglesas en lugar de las latinas y avisos en negrilla (5 de diciembre)

Pedido del usuario: los textos del sistema usan comillas dobles inglesas ("") en lugar de las latinas. Se eligieron
las dobles y no las simples porque las simples cierran atributos de HTML (`hx-vals='...'`) y codigo JavaScript de
las plantillas, y se confunden con el apostrofe. Cambian "Nada coincide con ..." de las ventanas de agregar
(programacion y CUIPO), el aviso del boton "Asignar entidad" y la salida del comando
`homologar_entidades_ejecutoras`. Los comentarios del codigo quedan como estaban. Los avisos de guardado y de
cambios sin guardar de la programacion van en negrilla (600), en negro (§66).

## 68. Indicadores proyectos regalias: indicador principal y hora en el nombre del archivo (5 de diciembre)

Pedido del usuario: el reporte trae la columna "Indicador Principal" despues de "Indicador", con "Sí" para el
indicador principal del producto y "No" para los secundarios (el campo `principal` del catalogo). El archivo se
descarga con la fecha y la hora de la descarga, `indicadores_proyectos_regalias_AAAAMMDD_HHMMSS.xlsx` (hora de
Bogota); los demas reportes siguen solo con la fecha (`archivo_con_hora` en la lista de reportes de
`siifweb/admin.py`).

## 69. Revision de codigo: los cuatro hallazgos importantes (5 de diciembre)

Pedido del usuario, despues de la revision de codigo del 5/12/2026:

- **Cada hoja de regalias es un permiso aparte tambien en las pantallas del proyecto.** Quien solo veia
  municipios abria por la URL la programacion, el seguimiento fisico, los contratos, los comentarios y el
  historial de un proyecto del departamento (el detalle si respondia 403). Ahora cada pantalla pide, ademas de
  su permiso, poder ver la hoja del proyecto (`ProyectoRegaliasAdmin._ve_la_hoja`).
- **Las cargas de ejecucion solo ofrecen vigencias hasta el año en curso.** La lista unica de vigencias llega a
  once años adelante; al cargar un consolidado de SIIFWEB o un corte del CUIPO con un año futuro por error,
  toda la ejecucion quedaba en esa vigencia. Los dos formularios usan `vigencias_hasta_hoy()` y rechazan un año
  futuro. Las metas y la programacion siguen con la lista completa.
- **El seguimiento fisico ya no deja de guardar por las casillas ocultas.** Las de las otras vigencias
  programadas llegan con el formulario; un texto o un negativo en una de ellas impedia guardar y el error
  quedaba oculto. Ahora no cuentan ni su valor ni su error.
- **Un indicador no queda con dos avances en el mismo mes y vigencia programada por dos guardados a la vez.**
  La revision se repite al guardar, con el proyecto bloqueado (`select_for_update` en Postgres), y cubre
  tambien los avances que el seguimiento conserva de indicadores que ya no estan programados cuando cambia el
  mes o la vigencia del reporte.

## 70. Revision de codigo: seguridad, pantallas y orden del codigo (5 de diciembre)

Pedido del usuario: de la revision de codigo del 5/12/2026, los puntos 5, 6, 11, 12, 15, 18, 19, 20, 22, 23, 25,
26, 28, 30, 31, 32 y 34. Los puntos 10, 24, 27 y 29 quedan explicados, sin cambios todavia.

Seguridad:

- **El .env ya no conecta por su cuenta a produccion (5).** Settings toma del `.env` todo menos `DATABASE_URL` y
  las llaves del bucket, salvo con `USAR_PRODUCCION=si` en el entorno (`config/entorno.py`). Sin ellas, la base es
  la sqlite local y los archivos van a `media/` (`ArchivosLocalesNombresSeguros`), servidos con DEBUG. Lo que ya
  esta en el entorno manda, como antes: Railway y los scripts de respaldo no cambian. Los archivos de registros
  viejos de la sqlite local estan en el bucket y en local ya no abren.
- **Limite de intentos de ingreso (6).** Con cinco intentos fallidos del mismo usuario en quince minutos, el
  ingreso de ese usuario queda bloqueado (aun con la clave correcta) hasta que pasa la ventana. Cuenta por
  usuario y no por IP, porque detras del proxy de Railway la IP no es confiable; la guarda para consulta. Tabla
  nueva `IntentoFallidoDeIngreso` (migracion 0040); se borra lo del usuario al ingresar bien y lo de mas de 30
  dias. `siifweb/ingreso.py`, formulario en `UNFOLD["LOGIN"]["form"]`. Sin doble factor por ahora.
- **Guardar la programacion fisica de regalias pide tambien los permisos del indicador programado (11).** Guardar
  crea, cambia y borra filas de `ProgramacionIndicadorRegalias` (meta total, si acumula), y solo se revisaban los
  permisos de la programacion por vigencia.
- **Un id que no es numero responde 404 y no 500 (12).** `entero_o_none` en `siifweb/comun.py` para los id de los
  POST (seguimiento fisico, comentarios, filas y productos del CUIPO, programacion). `isdigit()` pasa a
  `isdecimal()`: `isdigit` acepta "²" y despues `int()` fallaba.
- **Una sola entrada al admin (28).** Estaba montado en `/admin/` y en la raiz (aviso `urls.W005`). Queda en
  `/admin/`; las direcciones de la raiz redirigen a la misma pagina dentro de `/admin/`, con su consulta.

Pantallas:

- **Pesos con punto de miles (18).** `pesos()` daba `$9,561,661` en las listas y los detalles que lo usan; ahora
  `$9.561.661`, como las fichas.
- **"Valor programado" del detalle del proyecto sin el detalle por vigencia (19).**
- **Seguimiento fisico: en el año en curso, el mes del reporte va hasta el mes en curso (20).** Un mes futuro
  quedaba como el ultimo avance y tapaba los reales.
- **Reportes: una vigencia que el selector no ofrece no filtra (22).** Un enlace viejo con `?vigencia=1999`
  dejaba el reporte vacio con el selector en "Todas".
- **El icono de la ficha cerraba el enlace sin cerrar el `<i>` (23).**

Orden del codigo:

- **`siifweb/comun.py` (25, 26).** `pesos`, `hash_archivo`, `SoloLectura`, `VariosFilter` y `entero_o_none` salen
  de `siifweb/admin.py`: las otras apps los importaban de un admin, que al importarse registra modelos y a su vez
  importa regalias y el CUIPO. Las funciones de la programacion que usan regalias y convocatorias dejan el guion
  bajo (`ids_de`, `leer_o_none`, `mensaje_de_guardado`).
- **Dependencias (15; el 31 se deshizo, §72).** pandas, polars y pyarrow quedan en el grupo `analisis` del
  `pyproject.toml` de la raiz, que el despliegue no instala. Para los scripts del analisis en local:
  `uv sync --group analisis`.
- **Scripts a mano en `seguimiento_poai/herramientas/` (30),** con su LEEME.md.
- **La hoja de estilos sin `?v=` (32):** WhiteNoise ya pone un hash del contenido en el nombre.
- **Comentarios corregidos (34):** el de `listado_vigencias` y los "cuatro reportes".

Pruebas: `test_entorno_y_urls.py` y `test_limite_de_ingreso.py` nuevas, y casos en la programacion y el
seguimiento fisico de regalias y en los reportes.

**La migracion 0040 crea una tabla: respaldo de Supabase antes de llevarla a `main`.**

## 71. Revision de codigo: confirmaciones, plantillas, reportes, HSTS y CSP (5 y 6 de diciembre)

Pedido del usuario: los puntos 24, 27 y 29 de la revision de codigo, y por ultimo el 10.

- **Confirmacion antes de borrar con la ventana del sistema (24).** Borrar una evidencia o un seguimiento
  fisico, un comentario o una observacion preguntaba con el `confirm()` del navegador (distinto en cada
  navegador, con el nombre del sitio y "Aceptar"). Ahora es una ventana como las demas, con "Cancelar" y
  "Borrar": un formulario con `data-confirmar="¿Borrar ...?"` pregunta antes de enviarse
  (`static/js/confirmar.js`, cargado en todas las paginas con `UNFOLD["SCRIPTS"]`; estilos en
  `admin_styles.css`).
- **Las fichas en partes (29).** `ficha_proyecto.html` (1.268 lineas) y `ficha_meta.html` (859) llevaban dentro
  sus estilos y su JavaScript, que el navegador volvia a bajar con cada ficha. Pasan a `static/css/` y
  `static/js/`, y cada pestana o ventana a su plantilla (`ficha_proyecto/`, `ficha_meta/`). La ficha del
  proyecto queda en 80 lineas y la de la meta en 189; la mas larga, la pestana de ejecucion, en 435. El
  JavaScript de la meta recibe la meta, `?abrir=` y `?ver=` en los `data-*` de `#ficha-meta`. Sin cambios en
  pantalla.
- **Los reportes en clases (27).** Los cinco reportes eran diccionarios con funciones anonimas dentro de
  `ProyectoAdmin`, incluidos los de regalias. Ahora cada uno es una clase en el modulo de su app
  (`siifweb/registro_reportes.py`, `regalias/reporte_seguimiento.py` y `regalias/reporte_indicadores.py`), y el
  admin arma con la lista `REPORTES` las URL, el indice y la pagina. Las direcciones no cambian.
- **HSTS de un dia por defecto (10).** Antes apagado. El navegador recuerda que el sitio va solo por HTTPS.
  Para subirlo a un año: `SECURE_HSTS_SECONDS=31536000` en Railway. Sin subdominios ni preload.
- **CSP en modo solo reporte (10).** El navegador no bloquea nada: lo que iria contra la politica llega a
  `/csp-reporte/` y queda una linea en el registro del servidor (`config/reporte_csp.py`). Se permiten las
  fuentes de Google de `admin_styles.css`. En local, los avisos iniciales fueron los esperados: los scripts
  dentro de las plantillas, los manejadores `onclick`/`onchange` y el `eval` de Alpine (unfold). Con esos
  avisos se decide la politica obligatoria (`SECURE_CSP`).

## 72. El despliegue de la revision de codigo fallo: las dependencias vuelven al pyproject de la raiz (6 de diciembre)

El primer despliegue de §70 y §71 fallo en el build: `psycopg2` no compilo ("pg_config executable not found").
El builder de Railway (nixpacks) lee el `pyproject.toml` de la raiz para saber que paquetes del sistema
instalar, y al ver `psycopg2` instala PostgreSQL, que trae `pg_config`. Al pasar las dependencias de la app al
`pyproject.toml` de `seguimiento_poai` (punto 31 de la revision), dejo de verlo. En Windows `psycopg2` viene
compilado, por eso la prueba local de la instalacion no lo detecto.

Las dependencias que la app usa en produccion vuelven al `pyproject.toml` de la raiz, como estaban; el de
`seguimiento_poai` queda como antes. Se mantiene el punto 15: pandas, polars y pyarrow siguen en el grupo
`analisis`, que el despliegue no instala. Como el build fallo, produccion siguio con la version anterior y
la migracion 0040 no se aplico hasta el despliegue siguiente.

## 73. Verificacion de los puntos hechos de la revision de codigo (6 de diciembre)

Se reviso cada punto hecho contra el codigo y sus pruebas, en la sqlite local. Todos seguian resueltos salvo
el 26: convocatorias (`convocatorias/detalle.py`) usaba `_agregar_o_quitar` y `_orden_de_fuente` de
`siifweb.programacion_financiera`. Las dos pasan a llamarse `agregar_o_quitar` y `orden_de_fuente`, sin
guion bajo, porque se usan desde otra app. Lo que no se eligio y lo que quedo abierto esta en
`docs/PENDIENTES_REVISION_DE_CODIGO.md`.

## 74. Municipios de otros departamentos y catalogo de municipios en el aplicativo (6 de diciembre)

La importacion de la matriz de regalias (28/11) solo vinculo los municipios que ya estaban en el catalogo:
los 26 de Sucre, "Todo el departamento", Barranquilla, Garzon y San Andres. Los demas quedaron solo en el
comentario "Datos de la matriz anterior" de 35 proyectos de la hoja de municipios; 24 no tenian ningun
municipio. Ademas Barranquilla, Garzon y San Andres tenian a Sucre como departamento.

Con el listado que aprobo el usuario, `herramientas/registrar_municipios_dane.py`:

- crea 16 departamentos (17 con Sucre), con la region del Sistema General de Regalias;
- crea 55 municipios con su departamento y corrige el de Barranquilla (Atlantico), Garzon (Huila) y San
  Andres (Archipielago);
- deja los nombres como en la DIVIPOLA del DANE: "San Juan de Betulia", "San Luis de Sincé" y "San José de
  Toluviejo" pierden la "De" mayuscula, y "Todo el departamento de sucre" pasa a "Todo el departamento de
  Sucre";
- agrega a los 35 proyectos los municipios de la matriz que les faltaban, sin quitar ninguno, y lo deja en
  su historial de cambios como una edicion.

Los nombres que existen en varios departamentos se resolvieron con el nombre del proyecto: San Andres es la
isla en los cuatro proyectos; Cienaga, la de Magdalena; La Paz y El Paso, los del Cesar; Morales y Santa
Catalina, los de Bolivar; Valencia, la de Cordoba.

Por pedido del usuario no es una migracion ni una carga: el script se corre una vez en cada base y desde
entonces el catalogo de municipios se lleva en el admin. El formulario del municipio pide el departamento.
No se agregaron equivalencias de nombres a la importacion de la matriz, que ya no se usa.

Se corrio en la sqlite local y en produccion el 6/12/2026, con el mismo resultado en las dos.

## 75. Reporte de indicadores de regalias: todos los proyectos (6 de diciembre)

El reporte "Indicadores proyectos regalías" (`regalias/reporte_indicadores.py`) trae ahora todos los proyectos
de las hojas que el usuario ve, tengan o no indicadores programados (pedido del usuario: le sirve para revisar
cuales no tienen). El que no tiene sale en una sola fila con BPIN, nombre y responsable, y las columnas del
producto y del indicador vacias. Los filtros aplican igual. El reporte arma las filas en dos consultas, sin
importar cuantos proyectos haya.

## 76. Seguimiento fisico de regalias: metas y avances con todos sus decimales (6 de diciembre)

La pantalla del seguimiento fisico redondeaba la meta de la vigencia y los avances a tres decimales: una meta
de 3,0495 salia como 3,05. Ahora muestra el numero completo, como se digito (hasta cinco decimales, los del
campo), en el formulario ("Meta 2022: 3,0495") y en la lista de seguimientos ("1,23456 de 3,0495"). El
porcentaje de avance sigue con hasta tres decimales. `siifweb.lista_propia.cantidad` recibe `decimales=None`
para no redondear; las listas de proyectos siguen con tres.

## 77. Listas de proyectos de SIIFWEB y de regalias: programacion y avances sin redondear (6 de diciembre)

Como el seguimiento fisico (§76), por pedido del usuario las listas de proyectos muestran los numeros con
todos sus decimales:

- regalias: "Indicadores y programación" (la meta de cada vigencia) y "Último avance reportado";
- SIIFWEB: "Indicadores y programación" y la meta por vigencia de la columna "Ficha PIIP".

Una meta de 3,0976 salia como 3,098. El unico numero que sigue con hasta tres decimales es el porcentaje de
avance del seguimiento fisico.

## 78. Regalias: entidad o secretaria y entidad ejecutora por separado (6 de diciembre)

Pedidos del usuario:

- En el formulario del proyecto, "Entidad o secretaría" y "Entidad ejecutora" iban lado a lado y la lista
  desplegable de una tapaba la otra. Ahora cada una va en su linea.
- Los reportes "Indicadores proyectos regalías" y "Seguimiento físico de regalías" traen las dos columnas,
  "Entidad o Secretaría" y "Entidad Ejecutora". Antes habia una sola ("Responsable" en el de indicadores,
  "Entidad o Secretaría" en el de seguimiento) que mostraba la entidad ejecutora cuando faltaba la secretaria.
  El filtro del de indicadores se llama ahora "Entidad o secretaría", como en el otro.

Ademas, el commit de §77 habia cambiado el fin de linea de cuatro archivos completos (`regalias/admin.py`,
`siifweb/lista_propia.py` y las dos pruebas de las listas). Quedaron como estaban antes.

## 79. Regalias: el avance fisico, amarrado al listado de indicadores del proyecto (7 de diciembre)

Decision del usuario: el listado de indicadores del proyecto (`ProgramacionIndicadorRegalias`) es la base
de la programacion y del seguimiento. La programacion por vigencia y el avance cuelgan de el, sin llave
entre ellos, porque la programacion va a cambiar mucho.

- `AvanceIndicadorRegalias` tiene dos llaves. El seguimiento dice el proyecto y el periodo: vigencia y
  mes del reporte, y vigencia programada. El indicador programado dice en que indicador del listado se
  reporta. Antes la segunda iba al catalogo PIIP (`IndicadorCatalogo`), y nada amarraba el avance al
  listado del proyecto. El indicador del catalogo sale ahora del indicador programado (`avance.indicador`).
- Un indicador con avances no se puede quitar del listado. La base lo impide (`RESTRICT`), venga de
  donde venga. La pestana Fisica no le muestra el boton de quitar, y si llega una peticion sin el (una
  pagina vieja) no guarda nada y dice cual es. Al borrar el proyecto completo si se van, con sus
  seguimientos.
- Las vigencias del indicador se siguen cambiando o quitando libremente. Un avance sobre una vigencia
  que se quito queda, sin meta, como antes.
- Migraciones 0030 a 0032, como la 0026 a la 0028: agregar la llave, llenarla y quitar la del catalogo.
  La 0031 se detiene, con la lista, si algun avance no tiene su indicador en el listado del proyecto; no
  inventa el indicador programado. En la base local, los 71 avances quedaron con el mismo proyecto,
  indicador y valor, y la vuelta atras los deja como estaban.
- Las tres vistas de Excel de regalias (`sql/vista_regalias_*.sql`) leian `indicador_id` del avance:
  AVANCE META llega ahora al catalogo por el indicador programado. Hay que borrarlas antes de desplegar
  y volver a crearlas despues (`sql/README.md`).
- Los nombres de las casillas del formulario de seguimiento no cambian (`avance_<vigencia>_<indicador
  del catalogo>`): el indicador no se repite en el listado del proyecto.

## 80. Regalias: la meta del PDD de cada indicador del proyecto (7 de diciembre)

Pedido del usuario: desde el listado de indicadores del proyecto se hace la homologacion con las metas del
plan de desarrollo.

- `ProgramacionIndicadorRegalias.meta_pdd`: llave a `siifweb.MetaIndicador` (las MT del plan), opcional
  mientras se homologa y PROTECT (una meta con indicadores de regalias no se borra). Migracion 0033: solo
  agrega la columna, no toca las vistas de Excel.
- En la pestana Fisica, la tabla de indicadores tiene la columna "Meta PDD": la meta elegida, el boton
  Elegir (o Cambiar) y la x para quitarla. Elegir abre la misma ventana con buscador y paginas de agregar un
  indicador (`pf_elegir` con `tipo=meta_pdd&indicador=<id>`, en `siifweb/programacion_admin.py`; la logica,
  `opciones_elegir` de `regalias/programacion.py`). Busca por codigo de la meta, indicador MGA (codigo o
  nombre) y sector, y lista en el orden del plan (MT001, MT002...; MT085MS junto a MT085). Elegir o quitar
  no guarda: cambia la casilla oculta `meta_pdd-<indicador>` y marca la pestana con cambios sin guardar.
- Nada la asigna ni la sugiere (decision del usuario): una primera version, con una lista desplegable que
  mostraba primero las metas del mismo indicador MGA, se cambio el mismo dia por la ventana y sin
  sugerencias. La etiqueta lleva el sector, que separa las metas con el mismo consecutivo e indicador MGA.
  Una meta que no existe no se guarda.
- `docs/ESTRUCTURA_BD.md` no tenia el listado de indicadores y describia la programacion fisica como antes
  del 4/12: quedo al dia.

## 81. Revision de codigo de los cambios del 7 de diciembre

Revision de los commits 3f87c9b, e3597bc y b6ccc6b (avance amarrado al listado y meta PDD). Arreglado:

- La 0032 empieza por llenar los avances que hayan quedado sin indicador programado. Cada migracion va en
  su propia transaccion: si la 0032 fallara despues de la 0031, o si el codigo anterior (en servicio mientras
  se migra) guardara avances entre las dos, el cambio a obligatorio fallaria en cada despliegue. En una
  corrida normal no hace nada. Probado en la sqlite local con dos avances sin la llave.
- Guardar la pestana Fisica sin la casilla de la meta PDD (una pestana abierta desde antes de la columna)
  conserva la meta guardada; antes la borraba. Solo la casilla vacia la quita.
- La ventana de elegir solo ofrece metas activas, como la de convocatorias. Una inactiva ya elegida se sigue
  viendo y guardando.
- El error de la meta PDD tiene su propio aviso; ya no cuenta como "casilla con error (en rojo)".
- Un indicador con avances que llega quitado (pagina vieja o al mismo tiempo que un seguimiento) vuelve a la
  tabla con lo guardado; antes habia que agregarlo de nuevo.
- La pestana Fisica bloquea el proyecto al guardar, como el seguimiento fisico, y vuelve a revisar los
  avances ya bloqueada. El seguimiento, ya bloqueado, revisa que el indicador siga en el listado. Antes, un
  guardado al mismo tiempo daba error 500.
- Una meta sin codigo o sin sector ya no sale con "None" en la etiqueta, y un id de mas de 18 cifras no da
  error 500 en sqlite. Pruebas nuevas para cada arreglo; la 0032 con avances sin llave se probo a mano en la
  sqlite local (su rama de Postgres, SET CONSTRAINTS ALL IMMEDIATE, no se puede probar aqui).

Decisiones del usuario (7/12/2026):

- Un indicador con avances de hace mas de 5 dias: el administrador (superusuario) modifica y borra cualquier
  seguimiento, sin importar autor ni plazo; asi borra o corrige el avance y despues quita el indicador en la
  pestana Fisica. La pestana no borra los avances con el indicador (sin borrados en cascada entre datos del
  equipo). El reporte sigue a nombre de su autor y el cambio queda en el registro (log). El aviso y el titulo
  del codigo en la pestana dicen como seguir.
- Desplegar fuera del horario de uso (mientras corre la 0032, el codigo anterior falla al leer los avances).
- Cambiar la vigencia de la programacion fisica en lugar de quitarla: por ahora no.

## 82. Regalias: el cuadre de la programacion fisica, con el boton Verificar (7 de diciembre)

Pedido del usuario: hay proyectos viejos de los que no se sabe con exactitud lo programado en vigencias
pasadas; mientras se consigue el dato, se programa con lo que se tiene.

- Guardar la pestana Fisica ya no exige que las vigencias cuadren con la meta total (la suma si acumula; si
  no, el maximo o el promedio). Sigue pidiendo Acumula y la meta total de cada indicador.
- Boton Verificar (gris, entre "+ Indicador" y Guardar): vuelve a pintar la pestana con lo digitado, sin
  guardar, con la meta en rojo y la explicacion de cada indicador que no cuadra, y un aviso: "N indicadores
  no cuadran con su meta total (en rojo). Se puede guardar igual", o que todo cuadra. Un indicador con
  valores pero sin Acumula o sin meta dice que le falta para verificar. Va por `pf_matriz` con
  `verificar=1` (solo si la logica trae `VERIFICAR_FISICA`; SIIFWEB no lo tiene).

## 83. Reportes de regalias: Codigo Meta PDD (7 de diciembre)

Pedido del usuario: en "Indicadores proyectos regalias" y "Seguimiento fisico de regalias", la columna
"Codigo Meta PDD" despues de "Tipo de Acumulacion": el codigo de la meta del plan que el equipo eligio para
el indicador programado (vacio si aun no se homologa). En el de seguimiento sale tambien en las filas de
avances sin programacion. Las vistas de Excel por ODBC no la tienen.

## 84. Regalias: el aviso de Verificar en negro (7 de diciembre)

Pedido del usuario, siguiendo la convencion de los avisos de guardado y de cambios sin guardar: el aviso "N
indicadores no cuadran con su meta total" va con el texto en negro y en negrilla (fondo rojo claro), y la
casilla de la meta total que no cuadra lleva borde negro de 2 px en lugar del rojo. El aviso dice "(casilla con
borde negro)". Los errores de Guardar siguen en rojo.

La explicacion de cada indicador que no cuadra ("Acumula: la suma de las vigencias...") tambien va en negro
(pedido del usuario, 7/12/2026); en la misma fila, los errores de Guardar siguen en rojo.

## 85. Regalias: el seguimiento fisico muestra todos los indicadores (7 de diciembre)

Pedido del usuario, para que sea transparente y evitar confusiones al reportar:

- El formulario de agregar y de modificar un seguimiento muestra todos los indicadores del listado del
  proyecto, y debajo de cada uno la meta de cada vigencia en que esta programado: "Meta 2025: 8 Kilometros -
  Meta 2026: 20 Kilometros", o "Sin vigencias programadas". Antes habia un bloque por vigencia programada y se
  veia solo el de la elegida (el script que los cambiaba se quito).
- La vigencia programada sigue en el seguimiento (decision del usuario): el porcentaje, los reportes y las vistas
  comparan contra su meta.
- Un indicador sin meta en la vigencia programada elegida (no programado en ella, o sin vigencias) no recibe
  avance: al guardar sale "No tiene meta en 2025: elija otra vigencia programada o programelo en la pestana
  Fisica", en negro y en negrilla, con la casilla de borde negro. Se revisa otra vez al guardar, con el proyecto
  bloqueado. Una vigencia en cero si es meta.
- El avance ya guardado cuyo indicador quedo sin meta en esa vigencia (se quito la programacion despues) se ve en
  su casilla con el aviso "Sin meta en 2026: revise este avance.": se conserva mientras no se cambie, cambiarlo da
  el mensaje y vaciarlo lo quita. Antes quedaba oculto y no se podia corregir.
- Cambiar la vigencia programada de un seguimiento ya no borra los avances de los indicadores que no estan en la
  nueva: dan el mensaje y se vacian a mano.
- Las casillas se llaman `avance_<id del indicador>` (antes `avance_<vigencia>_<id>`).

## 86. Regalias: Codigo Meta PDD en las vistas y filtro de metas PDD en las listas (7 de diciembre)

Pedido del usuario:

- Las tres vistas de Excel por ODBC (`sql/vista_regalias_*.sql`) traen "CÓDIGO META PDD" despues de AVANCE
  META: los codigos de las metas del plan elegidas para los indicadores del proyecto, uno por linea y sin
  repetir. Como la columna va en medio, en Supabase se borran y se crean de nuevo, con su grant (sql/README.md,
  segundo bloque de "Actualizar la vista"). Ninguna migracion cambia.
- Las listas de proyectos de las tres hojas tienen el filtro "Meta PDD", de varias opciones a la vez
  (`MetaPDDFilter`). Ofrece solo las metas que el equipo eligio en algun indicador de los proyectos de la hoja,
  con su codigo, sector e indicador MGA; sale el proyecto que tiene alguna de las elegidas, una sola vez.

## 87. Regalias: vistas de Excel de los dos reportes (7 de diciembre)

Pedido del usuario: dos vistas mas en Supabase, `reportes.regalias_indicadores` (el reporte "Indicadores
proyectos regalias") y `reportes.regalias_seguimiento_fisico` (el reporte "Seguimiento fisico de regalias",
el avance de ejecucion), en `sql/vista_regalias_indicadores.sql` y `sql/vista_regalias_seguimiento_fisico.sql`.
Las mismas columnas de los reportes, en el mismo orden, con "Clasificación" al final; los proyectos de las tres
hojas en todos los estados. El SQL corre igual en sqlite y en Postgres: en la sqlite local dio las mismas filas
que los reportes, en el mismo orden (266 y 121). `test_vistas_regalias.py` amarra sus columnas a las de los
reportes. Las crea el usuario en el editor SQL de Supabase.

## 88. Regalias: la meta PDD antes del indicador en la lista (7 de diciembre)

Pedido del usuario: en las columnas "Indicadores y programación" y "Último avance reportado" de las listas de
las tres hojas, el codigo de la meta PDD va antes del codigo del indicador: "MT047 - 2402114 - Vía urbana
mejorada". Sin meta, como antes. La lista de SIIFWEB no cambia (`regalias.seguimiento.codigo_con_meta_pdd`).

## 89. Regalias: vista de Excel de proyectos con sus indicadores (7 de diciembre)

Pedido del usuario: `reportes.regalias_proyectos_indicadores` (`sql/vista_regalias_proyectos_indicadores.sql`), una
fila por proyecto de las tres hojas, en todos los estados: BPIN, nombre, entidad o secretaria, entidad ejecutora,
clasificacion, estado, avance fisico y financiero; productos, indicadores (con la meta PDD y su indicador MGA, principal,
acumulacion y meta total), programacion y avances, uno por linea; "Coincidencia indicadores MGA - PDD" (Sí, No o Sin meta
PDD) y "Tiene Evidencias" (verdadero o falso). El avance sobre lo programado en otra vigencia lleva "(programada
...)". En la sqlite local, con chr y trim_scale dados a sqlite, dio lo mismo que los modelos en los 226 proyectos.
La crea el usuario en el editor SQL de Supabase.

## 90. Regalias: la coincidencia MGA - PDD en cuatro columnas (7 de diciembre)

Pedido del usuario: en `reportes.regalias_proyectos_indicadores` la columna "Coincidencia indicadores MGA - PDD" se
cambio por cuatro: "Cuántos Coinciden MGA - PDD", "Cuáles Coinciden MGA - PDD", "Cuántos No Coinciden MGA - PDD" y
"Cuáles No Coinciden MGA - PDD". Comparan el codigo del indicador del proyecto con el del indicador MGA de su meta
PDD; solo cuentan los indicadores con meta. Los que no coinciden llevan el indicador de la meta entre parentesis.
En la sqlite local sigue dando lo mismo que los modelos.

## 91. Regalias: enlaces de las evidencias en la vista de proyectos (7 de diciembre)

Pedido del usuario, con el bucket `media` de Supabase ya publico: `reportes.regalias_proyectos_indicadores` lleva al final
"Enlaces de las Evidencias", una linea por evidencia del proyecto con vigencia, mes del seguimiento, nombre con que se
cargo y el enlace publico (`/storage/v1/object/public/media/<ruta>`). Se probo que un enlace de una evidencia cargada abre.
`test_vistas_regalias.py` compara el enlace con el proyecto y el bucket de settings. El aplicativo sigue con enlaces
firmados.

## 92. Regalias: si el proyecto se formulo con cada indicador (8 de diciembre)

Pedido del usuario: `ProgramacionIndicadorRegalias.formulado` ("El proyecto se formuló con este indicador",
migracion regalias 0034). A veces se ve que el proyecto cumple otros indicadores que no quedaron en su formulacion
oficial: se agregan con No, para que quede claro que no son parte oficial del proyecto. Los que ya estaban son los de
la formulacion (decision del usuario): la migracion los deja en Si.

- Pestana Fisica: columna "Formulado" (Sí / No) junto a Acumula, sin valor al agregar un indicador; obligatoria al
  guardar ("Indique si el proyecto se formuló con este indicador."). Una pestana abierta desde antes, sin la casilla,
  conserva lo guardado. Los errores de cada fila salen en una lista (`notas`).
- Reportes de indicadores y de seguimiento fisico: "Indicador de la Formulación" (Sí / No), despues de Indicador
  Principal y de Tipo de Indicador.
- Vistas: la misma columna en las de los dos reportes; INDICADORES NO FORMULADOS (codigo - nombre, uno por linea)
  despues de CÓDIGO META PDD en las tres de la matriz; "Formulado" o "No formulado" en cada linea de Indicadores de
  `reportes.regalias_proyectos_indicadores`. En la sqlite local, con un indicador marcado No, las vistas de los
  reportes y la de proyectos dieron lo mismo que el aplicativo.
- Admin de indicadores programados: la columna y su filtro.
- Al desplegar: la migracion solo agrega la columna; las seis vistas se recrean despues.

## 93. Regalias: filtro de indicadores en las listas, sin fecha de corte ni revisar ejecucion (8 de diciembre)

Pedido del usuario: en las listas de las tres hojas se quitaron los filtros "Por Fecha de corte GESPROY" y "Por Revisar
ejecución", y se agrego uno de indicadores, como el de metas PDD (`regalias.admin.IndicadorFilter`): varios a la vez,
con solo los indicadores que tienen los proyectos de la hoja ("240204100 - Vía terciaria mejorada"), y sale el proyecto
que tiene alguno. Se ve tambien con un solo indicador (Django lo ocultaba). Los filtros de indicadores y de metas PDD
solo salen a quien ve la programacion fisica, como la columna "Indicadores y programación": sin ese permiso el filtro
de indicadores mostraba sus nombres.

## 94. Regalias: "formulado" sin valor por omision (8 de diciembre)

Pedido del usuario: el campo `ProgramacionIndicadorRegalias.formulado` ya no tiene `default=True`; no se puede suponer
que un indicador nuevo es de la formulacion. La migracion 0034 (aun sin desplegar) sigue dejando en True los que ya
existen, pero con `preserve_default=False`: el True es solo para esas filas. Crear un indicador programado sin decirlo
falla en la base; la pestana Fisica ya lo pedia (obligatorio, sin valor al agregar).

## 95. Regalias: un indicador del proyecto con una o varias metas PDD (10 de diciembre)

Pedido del usuario: un indicador del proyecto puede estar asociado a una o mas metas del plan de desarrollo.
`ProgramacionIndicadorRegalias.meta_pdd` (una) pasa a `metas_pdd` (varias), por la tabla nueva
`MetaPDDIndicadorRegalias` (indicador programado, meta; unica por los dos). La tabla conserva lo que hacia el campo:
la meta es PROTECT (una meta del plan con indicadores de regalias no se borra; una relacion varios a varios sin ella
borraria el enlace sin avisar) y la asignacion se va con el indicador.

- Migracion 0035: crea la tabla, pasa la meta de cada indicador (en produccion, 30 de 323 segun el respaldo del
  10/12) y borra la columna `meta_pdd_id`. Al revertir, cada indicador vuelve a su meta; si alguno tiene varias, no
  revierte (se perderian).
- Pestana Fisica, columna "Metas PDD": cada meta en su linea, con su x para quitarla; el boton "Elegir" (o "Agregar
  otra") abre la misma ventana con buscador y agrega la elegida. Viajan en el campo oculto `meta_pdd-<indicador>`
  separadas por comas; elegir manda `meta_pdd_mas-<indicador>` y la x `meta_pdd_menos-<indicador>`
  (`siifweb.programacion_admin` toma la casilla de la ventana de `ACCION_ELEGIR` de la logica). Al guardar, cada meta
  tiene que estar activa o ya guardada en el indicador; si una no, no se guarda nada ("Una meta del PDD elegida no
  existe o no está activa: quítela y elíjala de nuevo.").
- Listas: "MT047, MT050 - 2402114" en Indicadores y programacion y en Último avance reportado. El filtro de metas
  PDD sigue igual (sale el proyecto con alguna de las elegidas).
- Reportes de indicadores y de seguimiento fisico: "Código Meta PDD" con las metas separadas por comas, en el orden
  del plan.
- Vistas: las seis de regalias leian `meta_pdd_id` y se cambiaron. CÓDIGO META PDD (matriz) y "Código Meta PDD"
  (reportes) traen todas; en `reportes.regalias_proyectos_indicadores` las lineas de Indicadores dicen "Metas PDD:
  MT047 (...), MT050 (...)" cuando son varias, y la coincidencia MGA - PDD se cuenta por par indicador - meta. En la
  sqlite local, con dos indicadores con dos metas, las vistas de los reportes (266 y 121 filas) y la de proyectos
  (226) dieron lo mismo que el aplicativo.
- Al desplegar: borrar las seis vistas de regalias en Supabase ANTES de subir (la migracion borra una columna que
  leen) y crearlas de nuevo despues.

## 96. Cargas del reporte: sin textos de ayuda de mas (10 de diciembre)

Pedido del usuario: en el formulario de cargas se quitaron "El historial de contratos se descarga por rango completo:
dejar la vigencia vacia." (descripcion del grupo Archivo), "Los saldos del reporte son la foto de este dia" (fecha de
descarga) y "Detecta recargas del mismo archivo" (hash). La ayuda de la vigencia queda "Dejar vacia en el historial de
ordenes de gasto 2, en el consolidado de SECOP II y en la informacion general del PIIP", sin "no se descargan por
vigencia". Migracion siifweb 0041: solo textos de ayuda, no cambia la base.

## 97. Regalias: municipios en el reporte de indicadores y en su vista (11 de diciembre)

Pedido del usuario: el reporte "Indicadores proyectos regalías" y la vista `reportes.regalias_indicadores` llevan
"Municipios" despues de "Entidad Ejecutora": los municipios del proyecto separados por coma y espacio, por nombre
("Corozal, Sincelejo"), como MUNICIPIOS en las vistas de la matriz; vacio si no tiene. Van en cada fila del proyecto.
En la sqlite local la vista y el reporte dieron lo mismo (266 filas, en el mismo orden). En Supabase la vista se
borra y se crea de nuevo (la columna va en medio); ninguna migracion cambia.

## 98. Regalias: municipios tambien en la vista de proyectos e indicadores (11 de diciembre)

Pedido del usuario: `reportes.regalias_proyectos_indicadores` lleva "Municipios" despues de "Entidad Ejecutora", como
la de indicadores (§97): separados por coma y espacio, por nombre; vacio si no tiene. En la sqlite local la vista dio
lo mismo que los modelos (226 proyectos, en el mismo orden). En Supabase se borra y se crea de nuevo; ninguna
migracion cambia.

## 99. Pruebas del lote completo de cargas (12 de diciembre)

Pedido del usuario: comprobar que los consolidados, el historial, SECOP II y la ficha del PIIP se pueden procesar en
una sola tanda. `siifweb/tests/test_lote_de_cargas.py` sube ocho archivos pequenos con el mismo BPIN (CDP de 2024 y
2025, compromisos, obligaciones y reservas de 2025, historial, SECOP II y la ficha del PIIP), al reves del orden que
exigen los FK, y los procesa de verdad con la accion "Procesar": todos quedan Procesado y en el orden de los FK; el
RP apunta al CDP, la obligacion al RP, la reserva al CDP de 2024, la imputacion del contrato al RP, el proceso de
SECOP y la ficha al mismo proyecto; un BPIN que solo esta en el PIIP queda sin proyecto y sale en el mensaje; y
procesar el lote otra vez no duplica nada. La prueba del lote revuelto de `test_admin_y_sistema.py` incluye ahora la
ficha del PIIP, de ultima. El README decia que la ficha solo carga los BPIN con documentos en SIIFWEB: carga todos y
el proyecto que llega despues se enlaza solo; se corrigio.

## 100. Reporte Financiero: todos los proyectos (12 de diciembre)

Pedido del usuario: el Reporte Financiero del proyecto parte del modelo de proyectos y no de los documentos. Antes
armaba una fila por cada pareja proyecto - vigencia con algun CDP, RP, obligacion o reserva, y dejaba por fuera los
proyectos sin documentos (en la base local, 67 de 706: 66 del cruce POAI y uno creado a mano). Ahora salen todos:
los que tienen documentos, una fila por vigencia como antes; el que no tiene, una fila con BPIN, nombre,
clasificacion y dependencia, la vigencia vacia y los valores en cero. Con el filtro de vigencia, el proyecto sin
documentos en las vigencias elegidas tambien sale, en esa fila sin vigencia. Los filtros de BPIN y nombre se aplican
a los proyectos. En la base local: 774 filas (707 con vigencia, iguales a las de antes, y 67 sin vigencia), en 9
consultas.

Ajuste del mismo dia (decision del usuario): con vigencias elegidas en el filtro solo salen las parejas proyecto -
vigencia con documentos de esas vigencias, como antes; los proyectos sin documentos (la fila sin vigencia) salen solo
cuando no se filtra por vigencia. Los filtros de BPIN y nombre no cambian eso: sin vigencia, un BPIN sin documentos
sale en su fila en cero.

## 101. Listas: la barra de navegacion sin el conteo de resultados (16 de diciembre)

Pedido del usuario: en las listas, Unfold agregaba junto a la ruta de navegacion "13 resultados (16 total)" cuando
habia un filtro activo. En las listas de regalias salia siempre, porque abren sin CERRADO ni DESAPROBADO. Se oculta en
todas las listas con una regla de `static/css/admin_styles.css` (desde el §107, en la
plantilla). El numero de filas sigue al pie de la lista. El
"16 total" era un enlace que abria la lista sin filtros; para eso queda el boton de limpiar del panel de filtros.

## 102. El menu del usuario, en el encabezado (16 de diciembre)

Pedido del usuario: el menu del usuario pasa del pie de la barra lateral al encabezado, arriba a la derecha, como un
icono de persona que lo despliega, con el boton "+" de agregar a su izquierda. Trae el nombre, cambiar
contraseña y cerrar sesion (el tema no sale porque `UNFOLD["THEME"]` lo fija en claro); no sale en las ventanas
emergentes. Unfold 0.101 no tiene un ajuste para moverlo, asi que dos plantillas de
`seguimiento_poai/templates/unfold/helpers/` **reemplazan a las de unfold**: `navigation_user.html` (vacia) y
`userlinks.html` (la de unfold mas el menu). La carpeta va en `TEMPLATES["DIRS"]`, para que gane sin depender del orden
de `INSTALLED_APPS`. (Desde el §107 `userlinks.html` ya no existe: la reemplaza `header.html`.) Se quitaron de
`admin_styles.css` los estilos de la tarjeta del pie de la barra, que ya no existe. Pruebas: `MenuDelUsuario` en
`siifweb/tests/test_admin_y_sistema.py`.

## 103. Listas propias: encabezados sin subtitulos (16 de diciembre)

Pedido del usuario: debajo del titulo de cada columna iban los campos para ordenar (en Valores: Total, SGR, Nación,
Otros y Otras no SUIFP), que repetian lo que ya dice cada fila. Se quitaron en las listas que usan
`siifweb/lista/base.html`: proyectos de SIIFWEB, metas, programacion de proyectos, las tres de regalias, las dos de
convocatorias y distribuciones del CUIPO. El titulo de la columna es ahora el enlace para ordenar, por un solo campo
(`ORDEN_POR_COLUMNA`), y la flecha marca el orden activo:
- Regalias: BPIN, estado, total, avance fisico y fecha de aprobacion.
- SIIFWEB: BPIN, programado y primer CDP.
- Metas: MT, programa, producto y cuatrienio. Programacion: BPIN y numero de metas.
- Convocatorias: nombre, apertura, monto y numero de proyectos; sus proyectos, nombre y postulacion.
- CUIPO: BPIN, estado y filas.
Ya no se ordena por los demas (SGR, horizonte, CDP, obligado, metas de cada vigencia...).

## 104. Barra lateral: sin el subtitulo del logo (16 de diciembre)

Pedido del usuario: junto al logo queda solo "POAI". Se quito `UNFOLD["SITE_SUBHEADER"]` ("Integración POAI - SIIFWEB").

## 105. Ingreso directo por /admin/login/ (16 de diciembre)

Quien abria `/admin/login/` sin venir de otra pagina (un marcador, por ejemplo) llegaba, despues de ingresar, a
`/admin/accounts/profile/`, que no existe. El formulario de unfold no manda el campo "next" que trae el de Django, y
Django usaba su destino por omision. Se fijo `LOGIN_REDIRECT_URL = "admin:index"`: llega al inicio. Con una pagina
pedida (`?next=`) sigue llegando a esa pagina. Pruebas: `DestinoDelIngreso`.

## 106. Ingreso, salida y textos de unfold en español (16 de diciembre)

Pedidos del usuario:
- **Salida:** "You have been successfully logged out from the administration" pasa a "Ha cerrado la sesión
  correctamente", y se quita "Gracias por pasar un buen rato con el sitio web hoy.". Lo hace
  `templates/registration/logged_out.html`, que reemplaza a la de unfold y hay que revisar al actualizarlo, como las del
  menu (§102).
- **"Return to site"** (ingreso y salida) y **"Ver el sitio"** (menu del usuario) se quitan con `UNFOLD["SITE_URL"]`
  vacio: llevaban al mismo admin.
- **Textos en ingles:** "Welcome back to", "Type to search" y "Filters" pasan a "Bienvenido de nuevo a", "Buscar" y
  "Filtros". Unfold no los trae en español; se traducen en `locale/es/LC_MESSAGES/django.po`, con los demas textos de
  las listas, los filtros y los formularios que tenian el mismo problema. El `.mo` se compila con
  `herramientas/compilar_traducciones.py` y va en git: Railway no compila nada.

## 107. Revision de los cambios del 16 de diciembre (16 de diciembre)

Pedido del usuario: aplicar los diez puntos de la revision de §99 a §106. Lo que se ve no cambia.
- **Correccion, Reporte Financiero:** sin filtro de vigencia fallaba si un proyecto tenia una reserva sin CDP de origen
  (no se ha cargado el consolidado de CDP de la vigencia anterior) y ademas documentos con vigencia. Venia de §100 y no
  llego a produccion. Ahora la reserva sale en una fila sin vigencia, como antes.
- **Reporte Financiero:** los filtros de BPIN y nombre se escriben una sola vez, y con vigencias elegidas se leen solo
  los proyectos que salen (para 2025, 142 de 711). En local, con la vigencia 2025, pasa de 358 a 273 ms. Las filas son
  las mismas en los 8 casos comparados.
- **Encabezado:** `templates/unfold/helpers/header.html` extiende la de unfold y reemplaza a `userlinks.html`, que era
  una copia. Tambien quita el conteo de las listas, que antes se ocultaba con CSS.
- **Titulos de columna:** un campo de `ORDEN_POR_COLUMNA` que no este en `list_display` da error, en vez de dejar el
  titulo sin enlace y sin aviso.
- **Textos en español:** el catalogo queda en 30; se quitaron 22 de componentes de unfold que no se usan. Si se activa
  uno (el buscador del menu, las acciones por fila...), hay que agregar sus textos.
- **Pruebas:** `libro_plano`, `subir` y `procesar_con_la_accion` quedan en `siifweb/tests/fabricas.py` y reemplazan
  las copias que habia en las pruebas; el lote completo se procesa una vez y no en cada prueba.

## 108. Listas dobles sin textos de ayuda (16 de diciembre)

Pedido del usuario: en los campos con dos listas (`filter_horizontal`) se quitan "Elija ... seleccionándolos y luego use
el botón "Elegir"", "Eliminar ..." y "Mantenga presionado "Control" o "Comando"...". Son las clasificaciones del
proyecto, los ODS de la meta y del indicador MGA, los municipios de la programacion, los roles y permisos del usuario y
los permisos del rol. El de debajo lo quita `DobleListaSinAyuda` (`siifweb/comun.py`), que deben llevar los admin con
`filter_horizontal`; los de adentro los escribe el JavaScript de Django y los oculta `static/css/admin_styles.css`.
Prueba: `ListasDobles`, que falla si un campo nuevo trae el texto.
Tambien se ven mas altas, con unas doce opciones a la vista en vez de seis.

## 109. El formulario del proyecto, titulado con el BPIN (16 de diciembre)

Pedido del usuario: la ruta del encabezado y la pestana del navegador decian "BPIN - nombre"; ahora solo el BPIN, o el
id si el proyecto no tiene. Vale para los proyectos de SIIFWEB y las tres hojas de regalias. Sale del `identificador` de
cada modelo, que usan `templates/unfold/helpers/header_title.html` (la ruta) y `TituloConIdentificador`, en
`siifweb/comun.py` (la pestana). Las listas desplegables de otros formularios siguen con "BPIN - nombre", que sirve
para elegir. Pruebas: `TituloDelProyecto` y `ElTituloDelFormulario`.

## 110. Distribuciones por BPIN: el formulario sin textos de ayuda (16 de diciembre)

Pedido del usuario: se quitan "10909 = tercer trimestre, 11212 = cuarto" (periodo), "0 = inversión sin proyecto" (BPIN) y
la explicacion de los estados. Los del periodo y el BPIN siguen en el modelo y solo se quitan del formulario
(`DistribucionBPINAdmin.get_form`), para no necesitar una migracion. Los estados siguen explicados en el globo de ayuda
de la pantalla Distribuir. Prueba: `EnLaPantallaYElAdmin`.

## 111. CUIPO: desactivar un corte (17 de diciembre)

Pedido del usuario: al cargar un corte nuevo, sus distribuciones salian junto con las de los cortes anteriores. El corte
de ejecucion de gastos tiene ahora la casilla "Mostrar en Distribuciones por BPIN" (`activo`, migracion `0008` del
CUIPO), marcada al cargarlo, y la lista de cortes, las acciones para desactivar y activar varios a la vez. Las
distribuciones de un corte desactivado no salen en la lista ni en su filtro por corte. No se borra nada: el plano, las
distribuciones abiertas por su enlace y lo que aporta como antecedente siguen igual, y al activarlo vuelven a salir.
Pruebas: `CorteDesactivado`.

De paso se corrigio el formulario del corte: si ya tenia distribuciones, no dejaba guardar ningun cambio, porque tomaba
el archivo guardado como uno nuevo. Sigue sin dejar reemplazar el archivo en ese caso.

## 112. CUIPO: la ficha de distribucion sin "Manual" ni "Regla" (17 de diciembre)

Pedido del usuario: en el CPC, el detalle sectorial, el tercero y la politica publica, lo elegido a mano y lo que puso
una regla ya no llevan su etiqueta. Queda "Antecedente", en lo que se trajo de un corte anterior ya enviado. El origen
se guarda igual.

## 113. Metas: la matriz (17 de diciembre)

Otra vista de las metas, en `metaindicador/matriz/` (boton **Ver matriz** de la lista), como la hoja de Excel del
seguimiento: las metas en una sola pagina, una fila por meta, con el encabezado y el codigo fijos al desplazarse. Pide el
permiso de ver las metas. Modulo `siifweb/matriz_metas.py`. Sin migraciones.

- **Columnas**, en el orden del Plan Indicativo en Excel: codigo, plan de desarrollo, sector y programa MGA, producto,
  indicador, descripcion del producto, "Medido a traves de", unidad de medida, cuatrienio, dependencia, las metas de 2024
  a 2027, proyectos y, de cada vigencia, lo reportado y el avance. El indicador hace de nombre de la meta: son el mismo
  texto en las 436. Lo que programan los proyectos va solo en su detalle (pedido del usuario). Los grupos se prenden y se
  apagan en el boton **Columnas**, y el navegador recuerda cuales.
- **Encabezado de las vigencias**: "Meta" sobre los cuatro anos, y cada ano sobre lo reportado y el avance. Al descargar
  el Excel cada titulo lleva su ano.
- **Lectura**: el encabezado con los colores del Plan Indicativo en Excel: verdes el codigo y el plan de
  desarrollo, amarillos la cadena MGA, el producto y lo que sigue hasta la dependencia, azules la meta de cada vigencia
  y los proyectos, y naranja lo reportado; el codigo del producto y de la cadena MGA en su propio renglon, en gris; en gris tambien la
  vigencia con meta en cero; la fila en la que se hace clic queda marcada. Junto al total de metas se dice por que
  columnas se esta filtrando.
- **Filtros en cada columna**, sin la busqueda ni el panel de Unfold: se escribe un texto, o una condicion en los
  numeros (`50`, `>100`, `10-20`, `=` para las vacias), y la flecha de la casilla abre la lista de valores para elegir
  varios, como el filtro de Excel: buscar, seleccionar todo y las vacias. La lista trae los valores de las metas que
  dejan pasar los demas filtros. Los titulos ordenan.
- **Detalle de los proyectos** al desplegar la meta: BPIN, proyecto, tipo de banco, municipios, lo programado por
  vigencia y los reportes de cada mes cuando los haya.
- **Modal del proyecto**: el mismo de la ficha de la meta, al elegir un proyecto del detalle, con editar, agregar
  seguimiento y observaciones segun los permisos. Al guardar se actualizan las filas de las metas que cambiaron, sin
  recargar, y se vuelven a aplicar los filtros. Si mientras tanto se abrio otro proyecto, no se toca lo que se escribe en el. Los datos salen de `MetaIndicadorAdmin.datos_del_modal` y `formularios_del_modal`, para las dos pantallas.
- **Excel** con las columnas y las metas que esten a la vista.
- Sin avance del cuatrienio: en 32 metas las vigencias suman mas que el cuatrienio.

Todavia no hay seguimientos registrados, asi que lo reportado y el avance estan vacios y entran apagados.

Pruebas: `siifweb/tests/test_matriz_metas.py`.

## 114. CUIPO: revision de codigo del modulo (17 de diciembre)

Varias rondas de revision sobre todo el modulo, corrigiendo cada error comprobado. Pruebas en `cuipo/tests/test_revision.py`; lo que es del navegador se comprobo en Chrome.

- **Distribuir**: digitar casillas seguidas o corregir dos veces la misma ya no pierde valores; lo que no se guarda (sin
  conexion, sesion vencida, ya validada por otro) lo dice la fila; "+ vigencia" ofrece todas las disponibles; un numero
  fuera de rango avisa en vez de fallar.
- **Dos personas a la vez**: cada cambio bloquea la distribucion y mira su estado en la base. Un formulario abierto desde
  antes no devuelve valores viejos ni quita la validacion, y "Volver a precargar" no borra una ya validada.
- **Permisos**: con solo ver ya no se ejecutan acciones que escriben. "Volver a precargar" pide agregar, cambiar y borrar
  lineas y agregar distribuciones.
- **Cortes**: con distribuciones no cambian de vigencia ni de fechas; uno "Con error" no se precarga; si su archivo no
  esta o el almacenamiento no responde, avisa y queda como estaba.
- **Derivacion, listas y plano**: una seccion o situacion de fondos inactiva bloquea; el antecedente es el de la misma
  vigencia del gasto; una hoja de las listas CHIP sin codigos se rechaza; el plano con BOM o con un valor mal escrito se
  lee o dice la linea.
- **Fuentes CUIPO**: en orden de codigo, y "Recursos SIIFWEB" cuenta recursos y no homologaciones.
- `DATA_UPLOAD_MAX_NUMBER_FIELDS = 10_000`, para todo el sitio: una distribucion de 54 lineas pasa de los 1000 de Django.

Lo que cambia reglas del negocio quedo sin tocar en `PENDIENTES_REVISION_DE_CODIGO.md`.

## 115. CUIPO: otro corte del mismo periodo, enviar vuelve a validar y terceros segun las reglas (17 de diciembre)

Decisiones del usuario sobre los tres primeros pendientes de la revision (seccion 114). Pruebas: `cuipo/tests/test_decisiones.py`.

- **Otro corte con las mismas fechas**: se permite, con otro archivo (migracion `0009`). Su distribucion empieza de cero
  y la del anterior no se toca. Al cargarlo avisa que el anterior sigue en la lista, para desactivarlo. El nombre del
  corte lleva la fecha de cargue, que tambien sale en la lista y en Distribuir. El antecedente de un periodo con varios
  cortes enviados es el de la ultima descarga.
- **Enviar**: marcar como enviada repite la validacion, una por una o todas las del corte. Con errores queda validada y
  dice el primero; se devuelve a borrador para corregirla.
- **Tercero**: se guarda al crear la linea. Si no es el de las reglas actuales y nadie lo eligio a mano, sale un aviso en
  Distribuir, al validar desde la lista y en la pantalla del plano; no bloquea. La accion "Actualizar el tercero segun
  las reglas" de la lista lo corrige en las distribuciones en borrador sin tocar lo demas. En la copia de produccion de
  este dia habia 46 lineas asi, de 24 BPIN: se precargaron segundos antes de crear las reglas.

## 116. Programacion y seguimiento fisico: revision de codigo de regalias y lo mismo en SIIFWEB (17 de diciembre)

**Los nueve hallazgos de la revision**, con prueba de cada uno en `regalias/tests/test_revision_de_codigo.py`. Lo de la
programacion vale tambien para SIIFWEB:

1. Guardar desde una pagina abierta antes borraba lo que otra persona habia agregado. La pagina lleva la huella de lo
   guardado cuando se abrio: si cambio, no guarda, conserva lo digitado y pide abrirla de nuevo. Cada pestana tiene la suya.
2. Despues de un Guardar con errores se salia de la pagina sin la confirmacion y se perdia lo digitado.
3. Guardar devolvia al proyecto los datos de cuando empezo el guardado. Se bloquea y se vuelve a leer.
4. Si fallaba la subida de una evidencia quedaban las anteriores y salia error 500. Es todo o nada, con un mensaje.
5. Un seguimiento borrado mientras se guardaba en otra pestana volvia a aparecer.
6. Verificar decia que todo cuadraba con una casilla que no se podia leer.
7. La lista de proyectos no mostraba los indicadores sin vigencias. Salen con "Sin vigencias programadas".
8. Los botones de las pestanas enviaban todo en la direccion, que gunicorn corta en 4.094 bytes. Van por POST, tambien en
   convocatorias.
9. Las listas generales de programacion de regalias mostraban las tres hojas a quien solo ve una.

**En los proyectos de SIIFWEB**, la misma logica y las mismas pantallas de regalias:

- **Programacion fisica**: los indicadores del proyecto con su meta total, si acumulan, si el proyecto se formulo con
  ellos y sus metas PDD, y despues el valor de cada vigencia (el cero se guarda). Boton Verificar. La financiera sigue por
  producto, con el aviso cuando no coincide con la fisica.
- **Seguimiento fisico**: boton en el detalle del proyecto e icono en la lista, que tiene la columna "Último avance
  reportado". Un reporte por vigencia y mes, con el avance acumulado de los indicadores y sus evidencias
  (`proyectos/<bpin>/seguimiento/<vigencia>-<mes>/`). Su plazo para modificarlo es aparte del de regalias: 5 dias.
- **Permisos**: ningun rol los recibe con esta version; los asigna el equipo. Quien ya programaba la fisica recibio los
  del indicador programado.
- **Codigo**: la logica vive en `siifweb/programacion_fisica.py` y `siifweb/seguimiento_fisico.py`, y los campos comunes en
  modelos abstractos de `siifweb/models.py`; regalias los usa.
- **Migraciones** `siifweb.0042` a `0045` y `regalias.0036`. Lo que habia en la fisica quedo como que acumula, con la meta
  total igual a la suma de sus vigencias, y de la formulacion. En Postgres quedan sin uso las columnas `proyecto_id` e
  `indicador_id` de `siifweb_programacionfisica`, porque las lee la vista de Excel `seguimiento_proyectos`.
- **Vista de Excel** `reportes.seguimiento_proyectos`: hay que actualizarla en Supabase con
  `sql/vista_seguimiento_proyectos.sql`. Hasta entonces no muestra la programacion fisica nueva.

Pruebas: `siifweb/tests/test_seguimiento_fisico.py`, `test_programacion_financiera.py` y `test_lista_proyectos.py`. Las
migraciones se probaron ademas en un Postgres local con la vista creada.

## 117. Formularios de regalias y convocatorias: la etiqueta encima de la casilla (22 de diciembre)

Los proyectos de regalias (las tres hojas), los contratos de regalias, las convocatorias y sus proyectos llevan la etiqueta
encima de la casilla, como los proyectos de SIIFWEB (`compressed_fields = False` de Unfold). Antes iba al lado. Los demas
formularios siguen igual. Sin migraciones.

## 118. Programacion fisica de SIIFWEB desde el reporte de fichas (23 de diciembre)

`herramientas/cargar_programacion_fisica.py` carga los indicadores programados y sus vigencias desde la tabla InfoGeneral
(hoja IndicadoresPIIP) de `modelos-metas/ReporteSIIFWEB_20261219.xlsx`. Sin `--aplicar` solo muestra lo que haria.

- Se agrupa por BPIN, indicador y meta total (pedido del usuario): la meta sale de MetaTotalIndicador, no de sumar las
  vigencias. Acumula va como viene, formulado en Si y las metas PDD vacias. Las vigencias en cero se guardan.
- El mismo indicador en dos objetivos del proyecto es uno solo (202600000012790).
- Los proyectos sin registrar se omiten; al registrarlos se vuelve a correr. Lo que un proyecto ya tiene no se toca.
- Diez indicadores no cuadran con su meta total. Se cargan como vienen (decision del usuario).

Aplicado el 23/12/2026 en la sqlite local (384 proyectos, 456 indicadores y 540 vigencias) y en produccion (388, 460 y
544), con copia previa de las dos bases y comparacion fila por fila con el Excel, sin diferencias. En produccion se
omitieron 129 proyectos sin registrar. Sin migraciones. Pruebas: `siifweb/tests/test_cargar_programacion_fisica.py`.

## 119. Carga de la ejecucion de los indicadores reportada en PIIP (23 de diciembre)

Tipo de reporte nuevo en "Cargas de reporte": "Ejecucion de los indicadores de los proyectos en PIIP (por periodo)"
(`ejecucion_fisica`, `cargas.cargar_ejecucion_fisica`). Pasa el avance de cada indicador al seguimiento fisico del proyecto.

- **Cruce**: `Bpin`, `CodigoIndicador` y `VigenciaProgramada`. La vigencia que se indica al cargar es la reportada y tiene
  que ser la de la columna `VigenciaReportada`; `periodo` es el mes. Va sin evidencias y sin usuario: en la pantalla sale
  "Reporte PIIP".
- **Las dos vigencias van en el archivo** (pedido del usuario): lo programado en 2024 se pudo ejecutar en 2025, y el
  reporte del PIIP no lo dice. `herramientas/agregar_vigencias_ejecucion.py` las agrega a una copia, con una nota en las
  filas por revisar. La fila con `VigenciaProgramada` vacia se omite y se informa.
- **Revision previa**: al subir el archivo y otra vez al procesarlo. Columnas, y por fila BPIN, indicador, vigencia, mes
  (que ya haya llegado), meta y avance. Dos avances distintos del mismo indicador en el periodo son un error. Con
  cualquier error no se guarda nada y el mensaje dice las filas.
- **Reemplazo**: cargar un periodo reemplaza lo que dejo la carga anterior de ese periodo; los demas quedan igual. Si a
  un seguimiento cargado le agregaron evidencias, se conservan.
- **Lo que digita el equipo no se toca**: si ya reporto el indicador en el periodo, vale lo suyo y el mensaje lo dice.
- **Se omiten y se informan** los proyectos sin registrar y los indicadores sin programacion en la vigencia. Tambien se
  informan los avances mayores que la meta y las metas distintas de la programada, que si se cargan.
- **Migracion 0046**: `SeguimientoFisico.reporte`, la carga de la que viene. No altera columnas que lean las vistas.

Cargados en la sqlite local diciembre de 2024, diciembre de 2025 y noviembre de 2026, desde las copias con las vigencias
revisadas por el usuario y comparados con ellas sin diferencias. En produccion, pendiente. Pruebas: `siifweb/tests/test_ejecucion_fisica.py`.

En la ventana de un seguimiento, en las dos apps, ya no sale "Fuera del plazo o de otro usuario: lo modifica como
administrador" (pedido del usuario). El administrador lo sigue pudiendo modificar.
