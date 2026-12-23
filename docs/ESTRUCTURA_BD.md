# Estructura de base de datos — app SIIFWEB (Django)

Diccionario de tablas para migrar los reportes de SIIFWEB. Campos, tipos y relaciones.
Traducir a modelos Django. Complementa `NOTAS_CRUCES.md` (reglas de las llaves) y
`esquema/esquema_siifweb.dbml`.

## Convenciones (aplican a todas las tablas)

- **PK**: `id` autonumérico (default de Django). Las llaves naturales van como
  `UniqueConstraint`, no como PK compuesta.
- **Identificadores** (números de documento, códigos): `CharField`, aunque parezcan
  números — normalizados sin sufijo `.0`. Solo `vigencia` es `IntegerField`.
- **Dinero**: `DecimalField(max_digits=18, decimal_places=2)`. Nunca float.
- **FK**: `on_delete=PROTECT` hacia catálogos y documentos (nada se borra en cascada
  en datos fiscales).
- **Los acumulados arrastrados** (compromisos/obligado/pagado que trae el CDP, etc.)
  NO se guardan: son derivables por agregación. Se conservan solo en `CargaReporte`
  para conciliar contra lo que reportó SIIFWEB.
- **Grano de las imputaciones**: se cargan las líneas tal como llegan (puede haber
  varias sobre la misma imputación); se agrega en las consultas.
- Toda fila de datos lleva FK opcional a `CargaReporte`.

---

## 1. Catálogos (dimensiones)

Se pueden empezar como `CharField` dentro de las imputaciones y promover a tablas
después. La versión normalizada:

### Rubro
| campo | tipo | nota |
|---|---|---|
| codigo | CharField, unique | clasificador (1.x ingreso / 2.x gasto) |
| nombre | CharField | limpiar encoding aquí una sola vez |
| tipo | CharField(choices) | ingreso / gasto |

### Fuente
Listado unico desde el 29/11/2026: fuentes SIIFWEB, de regalias y de otro tipo. Una restriccion
exige un solo tipo con sus campos.

| campo | tipo | nota |
|---|---|---|
| codigo | CharField, unique, null | unifica FONDO (gasto) y RECURSO (ingreso): mismo dominio. Solo las SIIFWEB lo llevan |
| nombre | CharField | unico entre las que no tienen codigo |
| tipo | CharField(choices) | siifweb / regalias / otra |
| clasificacion_siifweb | FK → ClasificacionFuenteSiifweb, null | solo en las SIIFWEB (ICDE, ICLD, SGP...); la asigna el equipo |
| clasificacion_regalias | CharField(choices), blank | sgr / nacion / otros / no_suifp; obligatoria en las de regalias, vacia en las demas |
| incluida_suifp | BooleanField, default False | "Incluida SUIFP" (30/11/2026), como en GESPROY. Solo en las de regalias y nunca con no_suifp (restriccion `fuente_incluida_suifp_solo_regalias`). Informativo: la columna de la matriz sale de la clasificacion |

### ClasificacionFuenteSiifweb
| campo | tipo | nota |
|---|---|---|
| nombre | CharField, unique | ICDE, ICLD, SGP EDUCACION, SGP SALUD, SGP APSB, COFINANCIACIÓN NACIÓN, CRÉDITO |

### Proyecto
| campo | tipo | nota |
|---|---|---|
| bpin | CharField, unique | '0' o null = funcionamiento/sin proyecto |
| nombre | CharField | de historial e IndicadoresProyectos |
| dependencia | CharField, null | |
| valor_programado | Decimal(20,5), no editable | suma de su `ProgramacionFinanciera` (todas las vigencias); la recalculan las señales del modelo (sección 11) |
| radicado + fecha_radicacion + soporte_radicacion | Boolean + DateField, null + FileField | como un paso del trámite (`RADICACION` en models.py) |
| registrado + fecha_registro + soporte_registro | Boolean + DateField, null + FileField | ídem |
| tiempo_ejecucion | Decimal(5,2), null | 3 enteros y 2 decimales, en la `medida_tiempo` |
| medida_tiempo | FK → MedidaTiempo, null, PROTECT | Días, Meses, Años |
| contratacion_directa | Boolean | |
| 10 pasos del trámite | Boolean + DateField, null + FileField (`soporte_*`) | `TRAMITES` en models.py: decreto de liquidación inicial, gestión de recursos en PIIP, asignación ajuste a decreto ET, solicitud y concepto de traslado, decreto de traslado, asignación ajuste con trámite presupuestal, cargado en SIIFWEB, estudios previos, radicado en contratación, terminado. Con la casilla marcada, fecha y soporte obligatorios (`Proyecto.clean`); sin ella solo se ocultan (no se borran). Los soportes van a `proyectos/<bpin>/soportes/` |

### Tercero
| campo | tipo | nota |
|---|---|---|
| nit | CharField, unique | |
| nombre | CharField | contratistas y beneficiarios |

---

## 2. Cadena de gasto (el núcleo)

Patrón cabecera + líneas. La relación entre documentos va SIEMPRE en las líneas.

### Cdp (cabecera)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | |
| nro_cdp | CharField | |
| fecha_disp | DateField | |
| objeto_cert | TextField | |
| centro_costo | FK → CentroCosto (o CharField solicitante) | |
| — | UniqueConstraint(vigencia, nro_cdp) | |

### CdpImputacion (líneas)
| campo | tipo | nota |
|---|---|---|
| cdp | FK → Cdp | |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | |
| proyecto | FK → Proyecto, null | |
| valor_certificado | Decimal | |
| valor_disponibilidad_def | Decimal | certificado − anulaciones |
| saldo_certf | Decimal | = disponibilidad_def − comprometido (identidad) |

### Compromiso (cabecera)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | |
| nro_rp | CharField | |
| fecha_reg | DateField | |
| acto_admon | CharField | |
| centro_costo | FK → CentroCosto | |
| — | UniqueConstraint(vigencia, nro_rp) | |

### CompromisoImputacion (líneas)
| campo | tipo | nota |
|---|---|---|
| compromiso | FK → Compromiso | |
| cdp | FK → Cdp | **la relación RP→CDP va aquí** (un RP puede tomar de varios CDP) |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | |
| proyecto | FK → Proyecto, null | |
| valor_registro | Decimal | |
| valor_compromiso_def | Decimal | |
| saldo_rp | Decimal | comprometido sin obligar |

### Obligacion (cabecera)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | |
| nro_obligacion | CharField | |
| fecha_obli | DateField | |
| tipo_orden_gasto | CharField(choices) | NOMINA / TRANSFERENCIA / CONTRATO... — sirve para clasificar naturaleza |
| nro_orden_gasto | CharField, null | número de contrato asociado |
| prefijo_orden | CharField, null | vigencia del contrato |
| orden_pago | CharField, null | número de la orden de pago (tesorería) |
| estado_orden_pago | CharField, null | opcional, del reporte de estados |
| centro_costo | FK → CentroCosto | |
| — | UniqueConstraint(vigencia, nro_obligacion) | |

### ObligacionImputacion (líneas)
| campo | tipo | nota |
|---|---|---|
| obligacion | FK → Obligacion | |
| compromiso | FK → Compromiso | **la relación obligación→RP va aquí** |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | |
| proyecto | FK → Proyecto, null | |
| valor_obligacion | Decimal | |
| saldo_obli | Decimal | obligado sin pagar = cuenta por pagar al cierre |
| pagos | Decimal | girado |

---

## 3. Cierre (reservas y cuentas por pagar — salto de vigencia)

El salto v−1 deja de ser aritmética: se vuelve un FK normal al documento de origen.

### Reserva (cabecera)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | vigencia de constitución |
| nro_reserva | CharField | |
| fecha_reserva | DateField | |
| beneficiario | FK → Tercero | |
| objeto_reserva | TextField | |
| acto_admon | CharField | |
| — | UniqueConstraint(vigencia, nro_reserva) | |

### ReservaImputacion (líneas)
| campo | tipo | nota |
|---|---|---|
| reserva | FK → Reserva | |
| cdp_origen | FK → Cdp | el CDP de la vigencia anterior (resuelve el v−1) |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | |
| proyecto | FK → Proyecto, null | |
| valor_reserva | Decimal | |
| valor_reserva_def | Decimal | |
| obligaciones_reserva | Decimal | |
| pagos_reserva | Decimal | |
| saldo_reserva | Decimal | lo que fenece si no se ejecuta |

### CuentaPorPagar (cabecera)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | vigencia de constitución |
| nro_cxp | CharField | hereda el número de la obligación de origen |
| fecha_cxp | DateField | |
| beneficiario | FK → Tercero | |
| objeto_cxp | TextField | |
| — | UniqueConstraint(vigencia, nro_cxp) | |

### CxpImputacion (líneas)
| campo | tipo | nota |
|---|---|---|
| cxp | FK → CuentaPorPagar | |
| obligacion_origen | FK → Obligacion, null | la obligación de v−1 (resuelve el v−1) |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | |
| proyecto | FK → Proyecto, null | |
| valor_cxp | Decimal | |
| valor_cxp_def | Decimal | |
| pagos | Decimal | |
| saldo_cxp | Decimal | |

---

## 4. Ingresos

### ComprobanteIngreso (transaccional, ~1,4M filas)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | |
| nro_comprobante | CharField | |
| tipo_comppptal | CharField(choices) | DERECHOS_APROBADOS / DERECHOS_ADICIONADOS / EFECTIVO / REVERSIONES |
| rubro | FK → Rubro | clasificador 1.x |
| fuente | FK → Fuente | del RECURSO |
| fecha | DateField | |
| valor | Decimal | significado según tipo (aforo/adición/recaudo/reversa) |
| concepto | TextField | |
| — | índices en (vigencia, tipo_comppptal, fecha) | tabla grande |

---

## 5. Bitácora

### ComprobantePresupuestal (log de eventos de gasto)
| campo | tipo | nota |
|---|---|---|
| vigencia | IntegerField | |
| nro_comprobante | CharField | |
| tipo_comppptal | CharField(choices) | 19 tipos: APROPIADO, COMPROMISO, OBLIGACION, PAGO, PAGO_CXP, RESERVA... |
| nrodoc | CharField | **polimórfico**: número del documento según el tipo |
| fecha | DateField | la fuente de fechas de pago |
| concepto | TextField | |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | |
| proyecto | FK → Proyecto, null | |
| tercero | FK → Tercero, null | |
| valor | Decimal | |
| cdp / compromiso / obligacion | FK nullable a cada uno | resueltos por el proceso de carga según el tipo; evita GenericForeignKey |

---

## 6. Contractual (del histórico de orden de gasto)

`Contrato` NO lleva vigencia en la llave: el contrato cruza años. La vigencia entra
por la imputación.

### Contrato (ficha)
| campo | tipo | nota |
|---|---|---|
| tipo_contrato | CharField | |
| nro_contrato | CharField | |
| fecha_firma | DateField | |
| tercero | FK → Tercero | contratista |
| interventor | CharField | único reporte que lo trae |
| descripcion | TextField | |
| valor_contrato | Decimal | |
| fecha_inicio | DateField | |
| fecha_final | DateField | |
| dependencia | CharField | |
| — | UniqueConstraint(tipo_contrato, nro_contrato, fecha_firma, tercero) | el nro solo es ambiguo |

### ContratoActa (eventos de pago del contrato)
| campo | tipo | nota |
|---|---|---|
| contrato | FK → Contrato | |
| nro_orden | CharField | |
| tipo_orden | CharField | PARCIAL / FINAL / ANTICIPO |
| concepto | TextField | |
| fecha_pago | DateField | |
| nrodoc_acta | CharField | |
| valor_pago | Decimal | |

### ContratoImputacion (líneas del contrato → cadena)
| campo | tipo | nota |
|---|---|---|
| contrato | FK → Contrato | |
| compromiso | FK → Compromiso | el vínculo a la cadena (NRODOC = nro_rp, 99,4%) |
| comprobante | FK → ComprobantePresupuestal, null | ancla a la bitácora (100%) |
| rubro | FK → Rubro | |
| fuente | FK → Fuente | del RECURSO |
| proyecto | FK → Proyecto, null | contrato → BPIN directo |
| vigencia | IntegerField | del PREFIJO |

---

## 7. Planeación (plan indicativo)

### Indicador
| campo | tipo | nota |
|---|---|---|
| codigo | CharField, unique | |
| nombre | CharField | |
| acumula | BooleanField | |

### MetaProyecto
| campo | tipo | nota |
|---|---|---|
| proyecto | FK → Proyecto | |
| indicador | FK → Indicador | |
| vigencia | IntegerField | |
| meta_total | Decimal | |
| meta_vigencia | Decimal | |
| avance_ejecutado | Decimal | |
| obligado_vigente | Decimal | autoreporte financiero |
| obligado_reserva | Decimal | |
| indicador_ejecutado | Decimal | |
| — | UniqueConstraint(proyecto, indicador, vigencia) | grano verificado |

---

## 8. Operación

### CargaReporte
| campo | tipo | nota |
|---|---|---|
| tipo_reporte | CharField(choices) | cdp / compromisos / obligaciones... |
| archivo | CharField | nombre del xlsx origen |
| fecha_descarga | DateField | **crítico**: los saldos son la foto de este día |
| vigencia | IntegerField, null | null para el histórico (rango) |
| filas | IntegerField | |
| hash | CharField | detectar re-cargas idénticas |

---

## Mapa de relaciones (FK principales)

```
Rubro, Fuente, Proyecto, Tercero  ← (catálogos, referidos por casi todas)

Cdp ──┬── CdpImputacion
      └── (referido por) CompromisoImputacion.cdp
                         ReservaImputacion.cdp_origen

Compromiso ──┬── CompromisoImputacion ── cdp → Cdp
             └── (referido por) ObligacionImputacion.compromiso
                                ContratoImputacion.compromiso

Obligacion ──┬── ObligacionImputacion ── compromiso → Compromiso
             └── (referido por) CxpImputacion.obligacion_origen

Reserva ── ReservaImputacion ── cdp_origen → Cdp   (salto v-1)
CuentaPorPagar ── CxpImputacion ── obligacion_origen → Obligacion  (salto v-1)

Contrato ──┬── ContratoActa
           └── ContratoImputacion ──┬── compromiso → Compromiso
                                    └── comprobante → ComprobantePresupuestal

ComprobantePresupuestal ── (cdp | compromiso | obligacion) nullable  (polimórfico resuelto)
ComprobanteIngreso ── rubro, fuente

Indicador ── MetaProyecto ── proyecto → Proyecto

CargaReporte ← (referido opcionalmente por toda fila de datos)
```

## Orden de construcción sugerido

1. Catálogos (o empezar con CharField y normalizar después).
2. `Cdp` + `CdpImputacion` — internaliza el patrón cabecera+líneas.
3. `Compromiso` + `CompromisoImputacion` (con FK a Cdp) — la primera relación entre documentos.
4. `Obligacion` + `ObligacionImputacion` — cierra la cadena.
5. `Reserva` y `CuentaPorPagar` — el salto de vigencia como FK.
6. `Contrato` + actas + imputaciones — el módulo contractual (histórico).
7. Bitácora, ingresos, planeación, carga — cuando los necesites.

---

## 9. Catálogo PIIP y formulación de los proyectos (noviembre de 2026)

Tablas agregadas después de este diccionario. El detalle (campos, relaciones, borrados,
carga y validaciones) está en `CATALOGO_PIIP.md`.

| Tabla | Llave natural | Relaciones |
|---|---|---|
| `ProductoCatalogo` | `codigo` | → `MedidoATravesDe` |
| `IndicadorCatalogo` | `codigo` | → `ProductoCatalogo`, → `UnidadMedida`, → `IndicadorMGA` (homologación con el plan) |
| `FormulacionProyecto` | `bpin` (del PIIP) | uno a uno con `Proyecto`, opcional (SET_NULL); → `CargaReporte`, ↔ `Municipio` |
| `IndicadorProyecto` | (`formulacion`, `indicador`) | → `FormulacionProyecto`, → `IndicadorCatalogo` |
| `MetaVigenciaIndicador` | (`indicador_proyecto`, `vigencia`) | → `IndicadorProyecto` |
| `Departamento` | `nombre` | ← `Municipio.departamento`. Desde el 6/12/2026 municipios y departamentos se registran en el admin, con los nombres de la DIVIPOLA del DANE; el departamento es obligatorio en el formulario |


## 10. CUIPO: ejecución de gastos por corte (noviembre de 2026)

App `cuipo`. Insumo del reporte CUIPO; no lo usa nada de `siifweb`. Los códigos van como
texto, tal como vienen en el reporte de SIIFWEB, sin llaves a los catálogos.

| modelo | llave natural | relaciones |
|---|---|---|
| `CorteEjecucionGastos` | (`vigencia`, `fecha_inicio`, `fecha_fin`) | `fecha_descarga`, archivo, `hash`, estado y mensaje de la carga |
| `FilaEjecucionGastos` | (`corte`, `rubro_id_siifweb`, `recurso`, `centro_costo`, `proyecto`) | → `CorteEjecucionGastos` (CASCADE) |

`FilaEjecucionGastos` guarda el detalle del reporte (filas con recurso): `rubro`, `recurso`,
`centro_costo` con sus nombres, `proyecto` (BPIN, "0" sin proyecto), `de_otra_vigencia`
(cuelga de un árbol de rubros de otra vigencia) y los valores en `Decimal(20,2)`:
apropiación inicial, adición, disminución, crédito, contracrédito, aplazamientos,
desaplazamientos, apropiación definitiva, solicitud en trámite, CDP, RP, obligación y pago.
Los subtotales del árbol no se guardan; la carga verifica que cuadren con el detalle.

### Listas CHIP (app `cuipo`, fase 1 del CUIPO)

| modelo | llave natural | campos propios |
|---|---|---|
| `VersionListas` | `nombre` ("09-2026") | archivo (opcional), hash, `cargado_por` → `auth.User`, estado, mensaje |
| `ConceptoCUIPO` | `codigo` | `nivel` (S/D), `habilitado_departamentos`, `requiere_cpc`, `notas` |
| `FuenteCUIPO`, `SeccionPresupuestal`, `VigenciaGasto`, `SituacionFondos`, `PoliticaPublica`, `TerceroCUIPO` | `codigo` | — |
| `ProductoCUIPO` | `codigo` | `sector`, `programa`, `aplica_territoriales` (texto) |
| `CPC` | `codigo` (largo 1, 5 o 7) | `seccion`, `division` |
| `DetalleSectorial` | `codigo` | `grupo`, `sector` |

Todos los catálogos heredan de `CatalogoCHIP` (abstracta): `codigo` único como texto exacto,
`descripcion`, `activo` y `version` → `VersionListas` (PROTECT; la última versión que trajo el
código). Lo que deja de venir queda inactivo; nada se borra.

### Homologaciones y reglas (app `cuipo`, fase 2 del CUIPO)

| modelo | llave natural | relaciones |
|---|---|---|
| `HomologacionFuente` | (`fuente_siifweb`, `vigencia`) | → `siifweb.Fuente`, → `FuenteCUIPO`, `validado_por` → `auth.User`, `fecha_validacion` |
| `HomologacionRubro` | `rubro` | uno a uno con `siifweb.Rubro`, → `ConceptoCUIPO` |
| `ReglaSeccion` | `centro_costo` | uno a uno con `siifweb.CentroCosto`, → `SeccionPresupuestal` |
| `ReglaTercero` | `rubro` o `centro_costo` (uno de los dos) | uno a uno con `siifweb.Rubro` o con `siifweb.CentroCosto`, → `TerceroCUIPO` |
| `ReglaSituacionFondos` | (`prefijo_rubro`, `fuente_cuipo`) | → `FuenteCUIPO` (opcional), → `SituacionFondos` |

Todas con `observacion`. Las FK a catálogos son PROTECT. Los valores por defecto (sección 16.0,
situación C, tercero 1 - NO APLICA) no se guardan: los aplica `cuipo/derivacion.py`.

### Recursos CUIPO (app `cuipo`)

| modelo | llave natural | relaciones |
|---|---|---|
| `RecursoCUIPO` | — | `descripcion`, `archivo` (en `cuipo/recursos/` del bucket), `activo` y fechas. Los activos se listan en la ficha de distribución |

### Distribución (app `cuipo`, fase 3 del CUIPO)

| modelo | llave natural | relaciones |
|---|---|---|
| `DistribucionBPIN` | (`corte`, `bpin`) | → `CorteEjecucionGastos` (PROTECT), ↔ `ProductoCUIPO` (productos del BPIN), `validado_por` → `auth.User`; `periodo`, `regla`, `estado`, `observacion` |
| `AsociacionFuenteProducto` | (`distribucion`, `fila`, `producto`) | → `DistribucionBPIN` (CASCADE), → `FilaEjecucionGastos` (PROTECT), → `ProductoCUIPO` |
| `LineaCUIPO` | (`distribucion`, `fila`, `producto`, `vigencia_gasto`) | → `DistribucionBPIN` (CASCADE), → `FilaEjecucionGastos` (PROTECT), → `ProductoCUIPO`, → `VigenciaGasto`, → `CPC`, `DetalleSectorial`, `TerceroCUIPO`, `PoliticaPublica` (opcionales); C, O y P en `Decimal(20,2)`; `origen_valores` y un `origen_*` por cualitativo |

Un corte con distribuciones no se borra (PROTECT) ni se reprocesa (lo impide el importador).


## 11. Programación y seguimiento del proyecto (noviembre de 2026)

App `siifweb`. Lo diligencia el equipo desde el detalle del proyecto; no viene de ningún reporte.

| modelo | llave natural | relaciones |
|---|---|---|
| `EntidadAportante` | `nombre` | `nit` (opcional). Quien pone los recursos de un proyecto; catálogo del equipo, que usa también `regalias` |
| `ProgramacionFinanciera` | (`proyecto`, `vigencia`, `entidad_aportante`, `fuente`, `producto`) | → `Proyecto` (CASCADE), → `EntidadAportante`, → `Fuente` y → `ProductoCatalogo` (PROTECT; hasta el 30/11/2026, → `MetaIndicador`); `valor` Decimal(20,5) (15 enteros, 5 decimales). `entidad_aportante` admite vacío solo para lo programado antes del campo (`null=True, blank=False`) |
| `ProgramacionIndicador` | (`proyecto`, `indicador`) | El listado de indicadores del proyecto (desde el 17/12/2026, como en regalías), base de la programación por vigencia y del avance: → `Proyecto` (CASCADE), → `IndicadorCatalogo` (PROTECT), `acumula`, `meta_total` Decimal(20,5) > 0, `formulado`, varios a `MetaIndicador` (`metas_pdd`, por `MetaPDDIndicador`, opcional) |
| `MetaPDDIndicador` | (`indicador_programado`, `meta`) | → `ProgramacionIndicador` (CASCADE), → `MetaIndicador` (PROTECT) |
| `ProgramacionFisica` | (`indicador_programado`, `vigencia`) | → `ProgramacionIndicador` (CASCADE); `valor` Decimal(20,5) ≥ 0. Hasta el 17/12/2026 iba al proyecto y al indicador: en Postgres esas dos columnas siguen en la tabla, sin uso, hasta actualizar la vista de Excel |
| `SeguimientoFisico` | — (la pantalla no deja dos avances de un indicador en el mismo proyecto, `vigencia`, `mes` y `vigencia_programada`) | → `Proyecto` (CASCADE), → `usuario` (SET_NULL), → `reporte` (`CargaReporte`, PROTECT; vacío si lo digitó el equipo). Desde el 17/12/2026, igual a `SeguimientoFisicoRegalias`. Su plazo está en `PlazoModificacion` (`seguimiento_fisico_siifweb`) |
| `AvanceIndicador` | (`seguimiento`, `indicador_programado`) | → `SeguimientoFisico` (CASCADE), → `ProgramacionIndicador` (RESTRICT: un indicador con avances no se quita); `avance_fisico` Decimal(20,5) |
| `EvidenciaSeguimiento` | — (se pueden repetir) | → `SeguimientoFisico` (CASCADE), → `usuario` (SET_NULL); `descripcion`, `evidencia` (FileField en `proyectos/<bpin>/seguimiento/<vigencia>-<mes>/`) |
| `MedidaTiempo` | `nombre` | ← `Proyecto.medida_tiempo` |
| `ObservacionProyectoSiifweb` | — | → `Proyecto` (CASCADE), → `usuario` (SET_NULL: quien la escribió); `texto` y fechas. Solo quien la escribió la modifica o la borra, y pasados 5 días (`DIAS_EDITABLE`) ya no se modifica ni se borra |

- La programación financiera guarda solo valores distintos de cero: vacío o cero borra la fila. En la física
  el cero se guarda (marca una vigencia no programada) y vacío la borra.
- `Proyecto.valor_programado` se recalcula con las señales `post_save` y `post_delete` de
  `ProgramacionFinanciera` (también en un borrado masivo). La física no suma: cada indicador
  tiene su propia unidad.
- La programación financiera y la física deben coincidir por producto en el proyecto (cada
  producto con valor financiero, con algún indicador con valor físico), no en cada vigencia: un
  proyecto puede tener las fuentes en 2025 y 2027 y la meta física en 2026. No es un constraint
  (son dos tablas, y se puede llenar primero cualquiera): lo avisa la pantalla
  (`programacion_financiera.descuadres`) y nada se borra en cascada entre las dos. Es la misma
  regla y la misma pantalla de regalías.
- **Entidad aportante** (migración `0029`, 27/11/2026). Lo programado antes no la tiene: en
  la copia de Supabase de esa tarde eran 2 valores, de un proyecto, vigencia 2027. La pantalla
  los muestra como "Sin entidad aportante" y no guarda la pestaña hasta que se les asigna.
- `ObservacionProyectoSiifweb` es distinta de `ObservacionProyecto`, que cuelga de
  `ProgramacionProyectos` (lo que vino del Access).


## 12. Regalías: base de proyectos (noviembre de 2026)

App `regalias`, en la rama `regalias-base`, todavía sin fusionar. Reemplaza la matriz de
seguimiento que arma el Streamlit de consolidación. Diseño completo en
`docs/PLAN_REGALIAS_CONSOLIDACION.md`. Usa catálogos de `siifweb` sin modificarlos.

| modelo | llave natural | relaciones |
|---|---|---|
| `ClasificacionRegalias` | `codigo` (departamento, descentralizada, municipio) | — (los crea la migración 0002) |
| `EstadoProyectoRegalias` | `codigo` | `nombre`, `orden`. Los 8 estados de GESPROY, creados por las migraciones 0002 y 0005 |
| `EntidadEjecutora` | `nombre` | `nit`. Ejecutores de los proyectos de municipios |
| `ResponsableGesproy` | `nombre` | Quien carga el proyecto en GESPROY |
| `ProyectoRegalias` | `bpin` (CharField 25) | → `ClasificacionRegalias`, → `EstadoProyectoRegalias` (nulo en la base, obligatorio en el formulario), → `siifweb.SectorMGA`, → `siifweb.DependenciaResponsable`, → `EntidadEjecutora` (todas PROTECT); ↔ `siifweb.Municipio`, ↔ `ResponsableGesproy` |
| `ProyectoDepartamento`, `ProyectoDescentralizada`, `ProyectoMunicipio` | — | Proxies de `ProyectoRegalias`: una entrada del admin y sus permisos por hoja de la matriz |
| `ContratoRegalias` | — (sin llave: se reemplazan por BPIN en cada carga de CG-cttos) | → `ProyectoRegalias` (CASCADE); `es_principal` |
| `CargaRegalias` | `hash` por `tipo` | `tipo` (matriz, proyectos, contratos, cargue), archivo (vacío si se cargó con el comando), `usuario`, estado y mensaje |
| `CambioProyectoRegalias` | — | → `ProyectoRegalias` (CASCADE), → `usuario` y → `CargaRegalias` (SET_NULL); `campo`, `valor_anterior`, `valor_nuevo`, `origen` |
| `ComentarioProyectoRegalias` | — | → `ProyectoRegalias` (CASCADE), → `usuario` (SET_NULL). Solo su autor lo edita, durante 5 días |
| `ProgramacionFinancieraRegalias` | (`proyecto`, `vigencia`, `entidad_aportante`, `fuente`) | → `ProyectoRegalias` (CASCADE), → `siifweb.EntidadAportante` y → `siifweb.Fuente` (desde el 29/11/2026; antes `FuenteSGR`) (PROTECT); `entidad_aportante` con `null=True, blank=False`, como en SIIFWEB; `valor` Decimal(20,5). Sin producto desde el 30/11/2026 (migraciones 0017 y 0018: lo de varios productos de la misma fuente se sumo) |
| `ProgramacionIndicadorRegalias` | (`proyecto`, `indicador`) | El listado de indicadores del proyecto (desde el 4/12/2026), base de la programación por vigencia y del avance: → `ProyectoRegalias` (CASCADE), → `siifweb.IndicadorCatalogo` (PROTECT), `acumula`, `meta_total` Decimal(20,5) > 0, `formulado` (desde el 8/12/2026, sin valor por omisión), varios a `siifweb.MetaIndicador` (`metas_pdd`, por `MetaPDDIndicadorRegalias`, opcional; las metas del plan a las que aporta, las elige el equipo a mano: una desde el 7/12/2026, varias desde el 10/12/2026, migración 0035) |
| `MetaPDDIndicadorRegalias` | (`indicador_programado`, `meta`) | Desde el 10/12/2026: una meta PDD de un indicador programado. → `ProgramacionIndicadorRegalias` (CASCADE), → `siifweb.MetaIndicador` (PROTECT: una meta del plan con indicadores de regalías no se borra) |
| `ProgramacionFisicaRegalias` | (`indicador_programado`, `vigencia`) | → `ProgramacionIndicadorRegalias` (CASCADE); `valor` Decimal(20,5) ≥ 0 (el cero marca una vigencia no programada) |
| `SeguimientoFisicoRegalias` | — (la pantalla no deja dos avances de un indicador en el mismo proyecto, `vigencia`, `mes` y `vigencia_programada`) | → `ProyectoRegalias` (CASCADE), → `usuario` (SET_NULL). Desde el 1/12/2026: el reporte; `vigencia` (del reporte, hasta el año en curso), `mes` y `vigencia_programada` (una de la programación física, sobre la que se reporta) |
| `AvanceIndicadorRegalias` | (`seguimiento`, `indicador_programado`) | → `SeguimientoFisicoRegalias` (CASCADE: el proyecto y el periodo), → `ProgramacionIndicadorRegalias` (RESTRICT: el indicador del listado del proyecto; desde el 7/12/2026, antes iba al catálogo PIIP). Un indicador con avances no se quita del listado; al borrar el proyecto se van con sus seguimientos. Sin llave a la programación por vigencia, que se cambia libremente. `avance_fisico` Decimal(20,5), acumulado y en la unidad del indicador, frente a la meta de la vigencia programada; no todos los indicadores cada mes |
| `PlazoModificacion` | `reporte` | Desde el 1/12/2026: `dias` que tiene el autor para modificar un reporte despues de creado (seguimiento físico: 5). Si falta, 5 |
| `EvidenciaSeguimientoRegalias` | — (se pueden repetir, por nombre o por `hash`) | → `SeguimientoFisicoRegalias` (CASCADE), → `usuario` (SET_NULL); `descripcion`, `evidencia` (FileField en `regalias/evidencias/<bpin>/<vigencia>-<mes>/`) |

- **`ProyectoRegalias` tiene tres grupos de campos:**
  - **Los que traen los reportes:** nombre, sector, estado y pagos (CG-proy); estado, tipo y
    fechas del contrato principal (CG-cttos); avances y fecha de aprobación (CG-carga).
  - **Los manuales:** entidad, alcance, CPI, SPI, horizonte, fecha de corte, información
    solicitada y recibida, externalidades, calificaciones, municipios y responsables.
  - **Los calculados** (`editable=False`): días, desempeños, columnas de apoyo, brecha,
    calificación de ejecución y `ejecucion_revisar` (el "Revisar" de Excel). En el departamento
    también la calificación de información a tiempo. Los escribe `regalias/calculos.py` antes de
    cada guardado.
  - **Los de la programación** (`editable=False`):
    - las fuentes, los valores por clasificación y el total salen de la programación financiera;
    - el indicador MGA sale de la programación física.

    Los escribe `servicios.valores_de_programacion` antes de cada guardado. Sin programación
    financiera, los valores quedan vacíos.
- **Decimales:**
  - avances, índice de eficiencia y calificaciones: `Decimal(6,3)`;
  - CPI y SPI: `Decimal(5,3)`;
  - pesos: `Decimal(20,5)`;
  - plazo del contrato: `Decimal(8,2)`.
- **Historial:** todo lo que guarda un proyecto pasa por `regalias/servicios.py`, que compara
  los valores como texto y deja una fila de `CambioProyectoRegalias` por campo que cambió.

## 13. Convocatorias (noviembre de 2026)

App `convocatorias`: las convocatorias y los proyectos que el departamento les presenta. Todos
heredan `Fechas`.

| modelo | llave natural | relaciones |
|---|---|---|
| `Pais`, `Participante`, `Publico`, `Segmento`, `ClasificacionAliado`, `Responsable`, `TipoBeneficiario` | `nombre` | catalogos que mantiene el equipo |
| `Aliado` | `nombre` | → `ClasificacionAliado` (PROTECT, opcional) |
| `Convocatoria` | — | M2M a `Aliado` dos veces (`convocantes`: quien la abre; `aliados`), a `siifweb.DependenciaResponsable`, `Segmento`, `siifweb.SectorMGA`, `Pais`, `Participante` y `Publico`; `monto` Decimal(20,5) con `moneda` (COP, USD, EUR, GBP, AUD, JPY, NOK) y `estado_monto` (especifica o no); `imagen` |
| `ProyectoConvocatoria` | — | → `Convocatoria` (PROTECT), → `siifweb.DependenciaResponsable` y → `Responsable` (PROTECT); M2M a `siifweb.Municipio` y `Aliado`; cuatro fechas de trazabilidad |
| `BeneficiarioProyecto` | (`proyecto`, `tipo`) | → `ProyectoConvocatoria` (CASCADE), → `TipoBeneficiario` (PROTECT); `numero` |
| `MetaProyectoConvocatoria` | (`proyecto`, `vigencia`, `meta`) | → `ProyectoConvocatoria` (CASCADE), → `siifweb.MetaIndicador` (PROTECT); `valor` Decimal(20,5) |
| `FuenteProyectoConvocatoria` | (`proyecto`, `vigencia`, `fuente`) | → `ProyectoConvocatoria` (CASCADE), → `siifweb.Fuente` (PROTECT); `valor_comprometido` y `valor_pagado` Decimal(20,5) con `moneda` |
| `ComentarioProyectoConvocatoria` | — | → `ProyectoConvocatoria` (CASCADE), → `usuario` (SET_NULL: quien lo escribio) |
| `ComentarioConvocatoria` | — | → `Convocatoria` (CASCADE), → `usuario` (SET_NULL; sin autor los de la matriz) |

- El estado de la convocatoria y la etapa del proyecto no se guardan: salen de las fechas.
- Una convocatoria con proyectos no se borra (PROTECT); borrar un proyecto borra lo de sus
  pestanas.
