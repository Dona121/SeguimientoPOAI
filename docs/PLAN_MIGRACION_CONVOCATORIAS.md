# Plan de migración: Matriz de Convocatorias SDP → app convocatorias

30/11/2026. Fuente: `modelos-metas/Matriz de Convocatorias SDP.xlsx`. Solo MIGRA = SI.
**Cargada** con la migración `convocatorias/0006_datos_matriz_de_convocatorias` (CAMBIOS §42).
Propuesta para revisar: `modelos-metas/homologacion_convocatorias.xlsx` (la genera
`modelos-metas/generar_homologacion_convocatorias.py` con la sqlite local).

## Alcance

- **Convocatorias:** 117 filas de "Consolidado Convocatorias" (81 con MIGRA = NO quedan fuera).
- **Proyectos:** 50 filas de "Seguimiento Proyectos" de esas convocatorias (23 convocatorias). Fuera:
  4 sin nombre y 19 de convocatorias que no migran o sin ID.
- **No se migran** las hojas de personas y contactos (Roles, Hoja1, Enlaces y Formuladores) ni el
  Flujograma. Parametrización se usa como regla.

## Decisiones del usuario (30/11)

- **Sin campos nuevos**, salvo `convocantes` (pedido después). Lo que no tiene campo va a un
  comentario sin autor ("Importado de la matriz"), del proyecto o de la convocatoria
  (`ComentarioConvocatoria`, `0004`, pedido el 30/11).
- **Convocante:** la columna FUENTES va al campo `convocantes` (aliados con clasificación
  "Convocante") y el país de la entidad a `paises` (`0005_convocantes`).
- **Proyectos:** no migran los 21 cuya meta tiene varias opciones (quedan pendientes en el Excel),
  las 7 filas que no son proyecto ni "INICIATIVA" (solo tiene el nombre). Migran 21.
- **Dependencias:** Subsecretaría de Juventud → Inclusión Social; Oficina Macroproyectos → Dirección
  de Proyectos Estratégicos; las alcaldías quedan sin dependencia.
- **Municipios:** Subregión Sabanas → Buenavista, Corozal, Los Palmitos, El Roble, Galeras,
  Sampués, San Juan de Betulia, San Pedro y Sincé; "Sucre" es el municipio.
- **Responsables:** "Alvaro Contreras" (matriz) no es "Alvaro Lopez" (producción): se crea aparte.
- **Monedas:** se agregan GBP, AUD, JPY y NOK (`0003_monedas_de_la_matriz`, solo opciones).
- **Reglas:** las de la convocatoria y el proyecto que el usuario digitó en producción (ID 136 de
  la matriz, MIGRA = NO):
  - nombre y objetivo en una línea; segmento con tilde ("Financiación Nacional");
  - SECTOR → sectores MGA por tema (agrobiodiversidad → Agricultura y Ambiente);
  - monto con bolsa y tope regional → No especifica, con el texto en observaciones del monto;
  - CONTACTO → enlace de la convocatoria; el enlace del actor es la página principal del mismo sitio;
  - "Organizaciones comunitarias y campesinas" → dos participantes;
  - proyecto: "Secretaría de Desarrollo Económico" → Secretaría de Desarrollo Económico y Medio
    Ambiente; aliados partidos por comas, con tildes corregidas; "112 familias ..." → Familias 112;
  - indicador de 7 dígitos (producto) → la meta del plan de ese producto (3202005 → MT288);
  - valor, contrapartida y estado del proyecto no se digitaron.

## Correspondencia

**Convocatoria**

| Excel | Sistema | Regla |
|---|---|---|
| ID | comentario | No hay campo: la carga busca la convocatoria por nombre para no duplicar; el ID queda en el comentario |
| NOMBRE, OBJETIVO | `nombre`, `objetivo` | En una línea |
| SEGMENTO | `segmentos` | 23 variantes → 10 segmentos; "Financiacion" se separa en nacional e internacional |
| FECHA APERTURA / CIERRE | `fecha_apertura`, `fecha_cierre` | Permanente o hasta agotar → 01/01/2026 a 31/12/2026, con el texto original en el comentario; 3 con fechas en el texto, leídas a mano |
| MONTO POR PROYECTO | `estado_monto`, `monto`, `moneda`, `observaciones_monto`, `que_ofrece` | Un valor → Especifica; rango → Especifica con el máximo y el texto en observaciones; bolsa o varios valores → No especifica con el texto; sin valores → qué ofrece. Moneda leída del texto |
| SECTOR | `sectores` y `dependencias` | Tema → sector MGA; nombres de dependencias (desarrollo, planeación, inclusión...) → dependencia y su sector |
| DEPENDENCIA | `dependencias` | 1 dato: Unidad de Riesgo |
| CONTACTO | `enlace_convocatoria`, `enlace_del_actor` | 1 ruta de archivo local se descarta |
| QUIENES PUEDEN PARTICIPAR | `quienes_pueden_participar`, `publico_priorizado` | Tipos de entidad y poblaciones; el texto original va al comentario |
| FUENTES | `convocantes` (aliados con clasificación Convocante) y `paises` (país del convocante) | 83 entidades, 13 países |
| OBSERVACIONES | comentario | Las 5 notas ("cerrada", "en inglés"...) |

**Proyecto**

| Excel | Sistema | Regla |
|---|---|---|
| ID CONVOCATORIA | `convocatoria` | Por el nombre de la convocatoria |
| NOMBRE DEL PROYECTO | `nombre` | Se busca por nombre dentro de la convocatoria |
| FECHA DE POSTULACIÓN | `fecha_postulacion` | 16 con fecha |
| AREA RESPONSABLE | `dependencia` | 17 variantes → 11 dependencias responsables |
| ENCARGADO | `responsable` | Dos personas: la primera; la otra al comentario |
| MUNICIPIO | `municipios` | Toluviejo → San José De Toluviejo, Tolú → Santiago de Tolú, departamento → Todo el departamento |
| INDICADOR + META | programación: indicadores MGA | Código → meta del plan de la dependencia del proyecto; vigencia del año de postulación |
| NÚMERO Y TIPO DE BENEFICIARIO | programación: beneficiarios | "410 personas" → Personas 410 |
| ALIADOS | `aliados` | "No aplica", "Por verificar" y "Consultor externo" no crean aliado |
| ESTADO, VALOR, CONTRAPARTIDA, LÍNEA DE INVERSIÓN, HITOS, OBSERVACIONES | comentario | Un comentario sin autor por proyecto con lo que no tiene campo |

## Pasos

1. El generador escribe el Excel de homologación y `convocatorias/migrations/datos/matriz_convocatorias_sdp.json`
   (valida nombres únicos, sectores, municipios y metas contra la sqlite).
2. `0006_datos_matriz_de_convocatorias`: idempotente (busca por nombre); revertirla borra solo lo
   importado. Antes de subirla se revisó en solo lectura que producción tuviera las dependencias,
   sectores, municipios y metas que pide.
3. Prueba en la sqlite local, pruebas, copia de Supabase, push y verificación en producción.

## Pendiente

- Los 21 proyectos con varias metas posibles, cuando el equipo escoja la meta.
