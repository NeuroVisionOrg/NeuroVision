# NeuroVision — Ejemplos de intercambio HTTP v2

## PL05.2a.1 — Previsualizacion, segmentacion y estados de ejecucion

Base de referencia: `develop` en el merge `01d8a24` (PR #9). Este anexo
acompaña el primer incremento de preparacion de PL05. La numeracion de los
subincrementos es de trabajo, no sustituye el cronograma ni el plan de pruebas.

**Alcance:** se reutilizan los dobles de Traduccion, Metodos y Servicios de
las pruebas de Control. Las solicitudes pasan por las rutas multipart reales
de `create_app`, la orquestacion y los serializadores vigentes. No se ejecuta
el solver real, no se lee una imagen medica, no se construye una malla real y
no se acredita IN-01, IN-02 o la aceptacion en navegador. Los tiempos, residuos,
mascaras y triangulos son ejemplos de contrato, no resultados experimentales.

### 1. Obtener los ejemplos

Desde la raiz del repositorio, con el entorno Python 3.13 del proyecto activo:

```bash
python -m pytest -q tests/integration/test_fixtures_http_v2.py
python -m tests.integration.test_fixtures_http_v2 > "$HOME/Downloads/NeuroVision_HTTP_v2_preview_segment.json"
```

La ruta de destino es orientativa para Git Bash en Windows. Usar una carpeta
existente fuera del repositorio. El modulo escribe un documento JSON en stdout;
no altera archivos de codigo, el servidor principal ni el entorno. No necesita
Uvicorn, red, archivos medicos o dependencias adicionales. Se prueban los mismos
ejemplos que se generan. Compartir el JSON con Interfaz, no versionar el
artefacto generado ni los datos reales de pacientes. No cambiar Detect Secrets
ni su baseline para permitir hashes o Base64 de estos ejemplos.

Los UUID del ejemplo son fijos y exclusivos de pruebas. Cada modo tiene bytes
de entrada sinteticos distintos y un SHA-256 calculado sobre ellos; las entradas
del mismo modo comparten identidad. La reproducibilidad se comprueba dentro del
mismo entorno; los ultimos bits de calculos de punto flotante pueden variar
entre versiones de NumPy o plataformas. No exigir igualdad textual universal.

### 2. Formato de intercambio (solo para fixtures)

El JSON contiene `format`, `contract_version`, `scope`, `notice` y `examples`.
Cada elemento de `examples` contiene:

- `name`: nombre del escenario.
- `path` y `method`: ruta HTTP y metodo.
- `multipart.image`: nombre, tipo y `content_utf8` del archivo sintetico.
- `multipart.request`: objeto JSON de peticion. En el multipart real, enviar
  este campo como **texto JSON**, no como archivo ni como objeto separado.
- `response.status`, `response.headers` y `response.body`: estado HTTP,
  cabeceras de interes y JSON realmente devuelto por Control.

Este envoltorio de pruebas no es una nueva DTO HTTP ni un nuevo endpoint. En
Vitest se entrega `response.body` al validador/consumidor de la respuesta, no el
objeto del ejemplo completo. Si se necesita un doble de `fetch`, reproducir
tambien `status` y las cabeceras. La cadena `content_utf8` representa bytes
ficticios que solo aceptan los dobles: no enviarla al lector de MRI real. Para
el producto, el usuario selecciona un archivo PNG/JPEG o NIfTI admitido.

### 3. Escenarios generados

| Nombre | HTTP | Resultado esperado |
| --- | --- | --- |
| `preview_2d` | 200 | `PreviewDTO`, dominio 3x4, vista uint8 de intensidad constante |
| `preview_3d` | 200 | `PreviewDTO`, dominio (3,4,3), afines y ejes RAS+ |
| `segment_2d_ok` | 200 | SOR `CONVERGED`, reconstruccion `OK`, mascara y contorno locales, malla `NOT_APPLICABLE` |
| `segment_3d_partial` | 200 | SOR `CONVERGED`, mascara local, malla `PARTIAL`, grafica `OK` |
| `segment_3d_omega` | 200 | Mismo `system_id`, otro omega (1.5), otro `run_id` y `request_id` |
| `segment_2d_max` | 200 | `MAX_ITERATIONS`, reconstruccion `NOT_RUN`, diagnostico sin mascara |
| `segment_3d_initial_failure` | 200 | `NUMERICAL_FAILURE` inicial, historial vacio, residuos nulos, grafica `UNAVAILABLE` |
| `segment_3d_reconstruction_failed` | 200 | SOR convergente, reconstruccion `FAILED`, malla `NOT_RUN` |
| `segment_3d_secondary_failed` | 200 | Mascara valida conservada, malla y grafica `FAILED` |
| `segment_2d_invalid_omega` | 422 | `ErrorDTO`, `INVALID_SOLVER_CONFIG`, `request_id` nulo por DTO no aceptada |

Los ejemplos 2D usan ROI x=[1,3), y=[1,3); los 3D ROI i,j,k=[1,3). Las
mascaras estan en el dominio local, de formas (2,2) y (2,2,2). El ultimo
byte corresponde a la semilla foreground. El exterior no se evalua. En 3D
el plano axial global k se extrae de la vista en `[i,j,k]`; para visualizarlo
como `[fila j, columna i]` se transpone. Para la mascara local usar
`k - k_min`, y colocar la superposicion en el origen de ROI. No usar los
bytes ficticios como imagen original ni renormalizar el contenido de la vista.
La malla del doble contiene un triangulo con vertices en mm; no es un modelo
anatómico ni demuestra correspondencia con la mascara calculada.

La vista constante de estos ejemplos no sirve por si sola para descubrir todos
los errores de transposicion. FX-03/04 con patrones asimetricos y orientaciones
no triviales se prepararan como casos de aceptacion independientes.

### 4. Sincronizacion del contrato TypeScript

Interfaz debe usar las DTO Pydantic y ejemplos actuales como referencia, no
restaurar los tipos v1 de la rama prototipo. El archivo TypeScript de `develop`
(`capa_1_interfaz/src/shared/types/contracts.ts`) es una linea base anterior a
la finalizacion de PL03/PL04. Coordinacion con Johan pendiente; este incremento
no modifica sus archivos ni los contratos productivos.

| Tipo | Precisiones observadas en el backend vigente |
| --- | --- |
| `EffectiveSolverDTO` | Incluye `stopping_threshold`, ademas de `method`, `initialization` y parametros |
| `EffectiveModelDTO` | Incluye `normalization_policy` y `probability_atol` |
| `NormalizationRecordDTO` | Incluye `constant_intensity` |
| `ReconstructionDTO` | Publica `mask`, `boundary_mask`, `touches_boundary` explicitamente nulos cuando corresponda; en 3D no hay contorno 2D |
| `MeshDTO` | Publica `vertices`, `faces`, `frame`, `units`, `reason`, `warnings`; los arreglos/metadatos ausentes son null; no incluye `touches_boundary` propio (pertenece a reconstruccion) |
| `GraphDTO` | Publica `png_base64` y `reason`, nulos segun estado |
| `ArrayDTO` | `dtype`: uint8, float32_le o uint32_le; forma positiva; orden C; Base64 sin prefijo |

Validar JSON en tiempo de ejecucion antes de asignar arreglos o renderizar:
forma y limites de recursos, longitud exacta, endian, finitud y rango de
indices; mascara binaria. No convertir una ausencia en cero ni interpretar un
HTTP 200 como convergencia automatica. Las respuestas pueden contener una
mascara valida aunque falten malla o grafica. La comparacion de omega exige
identidad de sistema y condiciones controladas; no comparar los tiempos de
estos dobles como evidencia de rendimiento. Cada respuesta se asocia con su
solicitud; las respuestas antiguas no sustituyen la vista actual.

### 5. Cierre de este incremento

- `tests/integration/test_fixtures_http_v2.py`: diez casos reproducibles,
  comprobaciones de estados/nulos, identidad/geometria y bytes de transporte.
- Ejecutar primero las pruebas focales y despues `bash scripts/ci-local.sh todo`.
- No desactivar validaciones, pruebas o hooks. No incorporar nuevas
  dependencias ni implementar algoritmos de las capas hermanas en Control.
- PL05.2a.2 completara los ejemplos de evaluacion y exportacion (snapshot,
  association, MetricsDTO, CSV y PNG); no se presentan como cubiertos aqui.
- PL05.2b preparara fixtures de datos reales sinteticos (PNG/NIfTI) y oraculos
  de aceptacion; PL05 se cerrara solo con las implementaciones reales y
  la evidencia IN/AC correspondiente.

Referencias: `docs/contratos.md` (C-01, C-06, C-07),
`docs/Anexo_integracion_segmentacion.md`, `docs/plan_pruebas.md` (UI-01 a UI-07,
IN-01 a IN-04) y `docs/07_Cronograma.md` (PL-05). La firma concreta de cada DTO
se verifica en `capa_2_control/api/`. Los ejemplos no prueban autenticidad de
snapshots ni validez clinica.

## PL05.2a.2 — Evaluacion y exportacion de resultados

Este incremento completa los ejemplos de intercambio de Control, sin modificar
los archivos TypeScript de Interfaz ni las implementaciones productivas. Los
snapshots proceden de las respuestas reales de PL05.2a.1; no se crea otro
resultado de segmentacion para evaluar o exportar. Los casos usan las mismas
identidades, geometria, seleccion y diagnostico que las ejecuciones de origen.
La aplicacion de evaluacion/exportacion tiene una misma instancia de Traduccion
para sus dos rutas y no tiene operaciones de segmentacion o solver inyectadas.
Los casos de evaluacion reutilizan los dobles de referencia y metricas; los de
exportacion reutilizan los dobles de CSV y PNG. No acreditan TR-09, SV-03/05/06
ni IN-04 real. Las referencias ficticias usan un mismo contenido de prueba en
ambos modos; no son un par de archivos BRISC/NIfTI admitidos ni una autorizacion
para utilizar datos reales.

### 6. Generar el paquete completo

Desde la raiz del repositorio, con el entorno del proyecto activo:

```bash
python -m pytest -q tests/integration/test_fixtures_http_v2.py tests/integration/test_fixtures_resultados_http_v2.py
python -m tests.integration.test_fixtures_resultados_http_v2 > "$HOME/Downloads/NeuroVision_HTTP_v2_completo.json"
```

La salida incluye los diez ejemplos previos y dieciseis nuevos. No versionar el
JSON generado. Cada ejemplo nuevo incluye `source_example`, que indica el
nombre del resultado de segmentacion del que se obtiene su snapshot. El
formato del envoltorio sigue siendo `neurovision-http-examples-v1`; el campo
`scope` identifica ambos incrementos. `multipart.request` se envia como texto
JSON, `multipart.image` y `multipart.reference` como archivos cuando existan.
El navegador debe construir el `FormData` sin fijar manualmente el boundary.

| Nombre | HTTP | Resultado esperado |
| --- | --- | --- |
| `evaluate_2d` | 200 | MetricsDTO de `segment_2d_ok` |
| `evaluate_3d` | 200 | MetricsDTO de `segment_3d_partial` |
| `evaluate_3d_other_omega` | 200 | MetricsDTO de `segment_3d_omega`, mismo sistema y otra ejecucion |
| `evaluate_unconfirmed` | 422 | INVALID_REFERENCE, asociacion no confirmada |
| `evaluate_wrong_reference` | 422 | INVALID_REFERENCE, bytes de referencia distintos |
| `evaluate_not_converged` | 422 | INVALID_RESULT, no hay mascara convergente |
| `csv_with_metrics` | 200 | CSV asociado a la misma ejecucion y sus metricas |
| `csv_no_mask` | 200 | CSV diagnostico con arreglos omitidos |
| `csv_max_iterations` | 200 | CSV diagnostico de MAX_ITERATIONS |
| `csv_initial_failure` | 200 | CSV diagnostico de fallo inicial sin historial |
| `csv_wrong_run_metrics` | 422 | INVALID_RESULT, metricas de otra ejecucion |
| `png_2d` | 200 | PNG 2D, dimensiones de la imagen completa |
| `png_3d` | 200 | PNG del corte global k=1 de la ROI |
| `png_3d_outside_roi` | 422 | EXPORT_NOT_AVAILABLE, k igual al limite exclusivo |
| `png_wrong_original` | 422 | INPUT_MISMATCH, bytes del original distintos |
| `png_not_converged` | 422 | INVALID_RESULT, reconstruccion no disponible |

Las respuestas JSON conservan `response.body`. Las descargas exitosas tienen
`response.body_base64` en lugar de `body`, que representa los bytes exactos
entregados por el endpoint. El envoltorio incluye `content-type`,
`cache-control`, y para descargas `content-disposition` y `content-length`.
Para reproducir una respuesta de prueba en TypeScript, decodificar Base64 a
bytes y construir el Blob/Response con el tipo real; no guardar el texto
Base64 como archivo PNG/CSV. En el producto el servidor entrega directamente
los bytes, no el envoltorio JSON de fixtures. Las pruebas verifican identidad,
longitud, cabeceras, PNG decodificable y respuestas tipadas. El CSV del doble
contiene solo `run_id,status` y una fila; el PNG es una imagen negra de las
dimensiones esperadas. **No son el CSV final ni una superposicion real**. Las
columnas definitivas, historial, seguridad del CSV y dibujo corresponden a
Servicios. Las metricas del doble representan TP=1, FP=0, FN=1, Dice=2/3,
IoU=1/2; no son mediciones de calidad de segmentacion ni de rendimiento.

### 7. Contrato de evaluacion y exportacion para Interfaz

**Snapshot.** Proyectar `RunResultDTO` a `RunSnapshotDTO`: conservar los campos
`contract_version`, `request_id`, `run_id`, `input_id`, `preparation_version`,
`system_id`, `geometry`, `roi`, `seeds`, `effective_model`, `effective_solver`,
`normalization_record`, `solver` y `reconstruction`. No enviar `mesh`, `graph`,
`errors` ni `warnings` de nivel superior. Conservar las advertencias dentro de
`reconstruction`, asi como los nulos, configuracion efectiva y los indices
originales. No recalcular hashes del sistema ni fabricar diagnosticos. Para
CSV se permite omitir los dos arreglos de una reconstruccion OK mediante
`mask: null` y `boundary_mask: null`, manteniendo el contacto con frontera.
No usar esa proyeccion reducida para evaluar o exportar imagen. Conservar el
snapshot completo en memoria durante la sesion y derivar una copia para CSV;
no modificar el resultado original.

| Operacion | Campos multipart | JSON de request |
| --- | --- | --- |
| POST `/api/v1/evaluar` | image, reference, request | contract_version, snapshot, reference_policy, association |
| POST `/api/v1/exportar` CSV | request | contract_version, export_kind=numeric_csv, snapshot, metrics opcional |
| POST `/api/v1/exportar` PNG | image, request | contract_version, export_kind=processed_png, snapshot, slice_index en 3D |

`association` contiene `input_id`, `reference_id`, `evidence` (manifest o
documented_pair), `confirmed` y `authorized_use`. El hash de referencia se
calcula sobre los bytes originales. La confirmacion se solicita al operador,
no se presume verdadera por defecto. BRISC_BIN_128 es la politica 2D e
ITKSNAP_LABEL_2 la 3D. No enviar la antigua cadena `reference_association`.
`MetricsDTO` incluye `contract_version: "2"`, `run_id`, `mode`, `reference_id`,
`reference_policy`, `domain: "roi"`, conteos, `dice`, `iou` y `volume_mm3`
(nullable); conservar nulos como ausencia. Un error de evaluacion no borra la
mascara ni debe cambiar los resultados de SOR. El snapshot no es una prueba
autenticada de procedencia.

Para PNG 3D el indice `slice_index` es global, no el indice local de la
mascara. Debe estar en [k_min,k_max); en 2D no enviar un indice. Evaluacion y
PNG requieren el archivo original correspondiente y mascara valida, no una
imagen generada por el canvas. El CSV no recibe archivo; admite diagnostico
de no convergencia incluso con historial vacio. Solo adjuntar metricas de la
misma ejecucion cuando proceda; no reutilizar las de otro omega aunque el
system_id sea igual. En los ejemplos, `evaluate_3d` y
`evaluate_3d_other_omega` ilustran esta distincion. El identificador de
request de los errores es el del snapshot aceptado, no un UUID nuevo de
exportacion. La interfaz debe asociar operaciones con su contexto activo y
no cambiar la vista con una respuesta tardia.

### 8. Evidencia y pendientes

El modulo nuevo tiene 16 escenarios parametrizados y dos pruebas de
reproducibilidad y correspondencia con los snapshots originales. Acreditar
ambos incrementos con `bash scripts/ci-local.sh todo`; no modificar las
validaciones ni los controles de calidad para conseguir un resultado verde.
Los dos generadores son infraestructura de pruebas, no APIs publicas del
producto. Los ejemplos reales de PNG/NIfTI de entrada y los oraculos de
aceptacion pertenecen a PL05.2b. Mantener pendientes las integraciones reales
con Traduccion, Metodos y Servicios y las pruebas de navegador. No afirmar
que PL05 o el producto estan terminados por estas pruebas con dobles.
