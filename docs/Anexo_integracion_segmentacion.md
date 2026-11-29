# Integracion de segmentacion asistida (PL-03)

Estado: propuesta de firmas concretas de Control sobre C-02, C-03, C-04,
C-05 y C-06 de `contratos.md`; pendiente de acuerdo con los responsables.
No modifica el modelo matematico ni el esquema HTTP v2.

## Puertos

- Traduccion: `TranslationOperations` extiende `PreviewOperations` y conserva
  los limites de lectura de `contratos/admision.py`. `preparar_roi(data, selection)`
  recibe una tupla (ROI, semillas) de la misma dimension, como la que ya producen
  los DTO de entrada. `Selection` es un alias compartido, no un nuevo objeto de
  transporte. La preparacion, construccion y reconstruccion pertenecen a Traduccion.
- Metodos: `resolver_sor(system, config)` recibe solamente el sistema y la
  configuracion numerica; no conoce el modo, archivos, semillas ni servicios.
- Servicios: `generar_malla(result)` recibe una reconstruccion 3D valida.
  `generar_grafica(result)` devuelve `ExportResult` PNG o `None` cuando no esta
  disponible. La convencion de `None` es una propuesta por confirmar.

Las implementaciones concretas se conectaran desde las APIs publicas de cada
capa. Ninguna capa especializada debe importar los puertos de Control.
Los puertos describen tipos; no verifican por si solos los invariantes de
composicion ni aportan una implementacion ejecutable de segmentacion.

## Pendientes antes del caso de uso completo

- Confirmar firmas y errores de dominio con Traduccion, Metodos y Servicios.
- Revalidar identidad, modo, version de preparacion, forma y seleccion contra
  el archivo original; comprobar limites antes de preparar o construir.
- Verificar correspondencia entre ROI, semillas, sistema y resultado numerico.
- Definir tolerancia explicita de reconstruccion; no inventar un valor validado.
- Conservar el diagnostico real si SOR no converge; no publicar una mascara.
- Distinguir ausencia de grafica, fallo de reconstruccion y fallo de malla.
- Verificar el flujo con dobles y despues con las implementaciones reales.

No se registra una ruta HTTP nueva ni se activa la segmentacion en este bloque.

## PL-03.2: preparacion del caso de uso

`SolicitudSegmentacion` es una entrada interna de Control, independiente de HTTP.
`preparar_ejecucion` devuelve `EjecucionPreparada` con la solicitud, el sistema
con su contexto y las advertencias de previsualizacion. Todavia no llama a SOR.

- Antes de leer: validar seleccion declarada, presupuesto de archivo, forma,
  ROI, semillas, incognitas y maximo de iteraciones; exigir inicializacion cero.
  Cotejar el SHA-256 de los bytes con `input_id` antes de llamar al lector.
- Compartir con previsualizacion las comprobaciones de identidad y los limites
  de admision, y cotejar la forma de trabajo real con la declarada. La lectura
  real debe respetar el presupuesto antes de descomprimir o asignar datos.
- Por ahora repetir la operacion `previsualizar(data)` para cotejar la version
  de preparacion. No usar esa vista uint8 como entrada matematica; liberarla
  antes de preparar la ROI. Esta comprobacion implica coste adicional y no
  garantiza una cota de memoria total. Una firma de metadatos mas economica
  requeriria acuerdo con Traduccion. No se envia esta vista de nuevo al cliente.
- Exigir la misma instancia de geometria decodificada durante preparacion y
  construccion, como convencion de propiedad interna a confirmar con Traduccion.
  Verificar por correspondencia inversa las coordenadas locales C y las clases
  de semillas, sin generar semillas nuevas ni modificar la seleccion.
- Exigir que el registro de normalizacion y la politica declarada coincidan,
  y que el contexto preserve ROI, semillas, geometria y modelo. Cotejar n y el
  digest canonico de A y b. No reconstruir la matriz ni demostrar SPD en Control.
- Identidad de entrada no coincidente: `InputMismatchError` (futuro INPUT_MISMATCH).
  Seleccion invalida: `SelectionError`; errores de recursos/admision mantienen
  sus tipos. Una respuesta incoherente de una capa es fallo interno, no error
  atribuido al usuario. Falta el mapeo HTTP y el contrato de errores esperados
  del constructor (INVALID_WEIGHTS, UNSEEDED_COMPONENT, INVALID_SYSTEM).

Las pruebas usan dobles con sistemas algebraicos ficticios. Verifican orden de
llamadas y precondiciones, no el constructor real de Random Walker ni SOR.
La firma de `Selection`, los errores especializados y la convencion de identidad
geometrica requieren confirmacion con los responsables antes de conectar las APIs.

## PL-03.3: ejecucion interna y diagnostico por etapas

Propuesta de integracion sobre los puertos existentes; requiere acuerdo de los
responsables antes de conectar implementaciones reales. No agrega rutas HTTP.

- `ejecutar_segmentacion(content, solicitud, limits, operaciones, *,
  probability_atol)` reutiliza `preparar_ejecucion`, invoca exactamente una vez
  `resolver_sor(system, config)` en cualquiera de los dos modos y coordina las
  salidas. `OperacionesSegmentacion` agrupa los tres puertos inyectados.
- `ResultadoEjecucion` conserva `run_id`, solicitud, digest como `system_id`,
  geometria, normalizacion, tolerancia utilizada, diagnostico, advertencias de
  vista y resultados por etapa. No conserva la matriz ni crea un exito global.
  `run_id` identifica la ejecucion; no autentica snapshots.
- La tolerancia de reconstruccion es un parametro obligatorio de composicion,
  no un nuevo campo de entrada del usuario ni un valor aprobado por defecto.
  Debe ser finita y estar en `[0, min(threshold, 1-threshold))`. Su valor real
  sigue pendiente de experimentos. Las pruebas exactas usan cero.
- Cotejar el digest tras SOR, la configuracion efectiva y la longitud de la
  solucion. Se entrega una copia de la solucion convergente de solo lectura
  a las operaciones posteriores; deben devolver ese mismo SolverResult en la
  reconstruccion. No calcular el residuo en Control ni sustituir a Metodos.
  Las respuestas numericas incoherentes provocan un fallo interno.
- Solo con `CONVERGED` se llama a reconstruccion. Revalidar los contratos y
  usar `validar_reconstruccion` para cotejar contexto, semillas, probabilidades
  y umbral. Una reconstruccion rechazada no publica mascara ni malla; conserva
  diagnostico. No convergencia implica `NOT_RUN`, sin vector/mascara validos.
- Malla `NOT_APPLICABLE` en 2D y `NOT_RUN` en 3D sin reconstruccion valida.
  Con reconstruccion 3D valida, conservar `OK`, `PARTIAL`, `UNAVAILABLE` o
  `FAILED`; rechazar una malla cuyo contacto no corresponda a la mascara.
  Una malla fallida no elimina la mascara. No se verifica aqui la geometria
  de cada vertice: la extraccion y su validacion pertenecen a Servicios.
- Solicitar grafica aun con no convergencia o fallo previsto de reconstruccion.
  `None` significa `UNAVAILABLE`; `GraphError` o formato incompatible implica
  `FAILED`. Control coteja tipo MIME y firma PNG, no decodifica imagenes ni
  certifica que los puntos de la grafica sean correctos.
- `contratos/fallos_segmentacion.py` propone `SystemBuildError` con codigos
  `INVALID_WEIGHTS`, `UNSEEDED_COMPONENT`, `INVALID_SYSTEM`, y errores tipados
  `ReconstructionError`, `MeshError`, `GraphError`. Los rechazos previos se
  propagan; los fallos previstos de reconstruccion/malla/grafica tienen estados
  separados. Los errores inesperados no se silencian con `except Exception`.
  La frontera HTTP debera mapear los codigos sin exponer mensajes internos.

La prueba CT-04/05 usa dobles de operaciones y contratos reales, con sistemas
ficticios pequenos y sin datos medicos. No acredita exactitud de SOR, Random
Walker, Marching Cubes o graficas reales. Siguen pendientes la composicion con
las APIs publicas, el DTO de salida, la ruta HTTP, los presupuestos de
serializacion/respuesta (incluida degradacion de salidas secundarias) y las
pruebas de integracion IN-01/02/03. No se declara PL-03 completo.

## PL-03.4a: DTO de diagnostico numerico

Primer subbloque de la respuesta HTTP v2 de PL-03. No corresponde a PL-04
(evaluacion/exportacion de snapshots), ni agrega una ruta HTTP.

- `SolverDiagnosticDTO` y `a_dto_solver(result)` publican exclusivamente los
  campos de diagnostico enumerados en `contratos.md`, seccion 4, sin `solution`.
  Conservan los tres estados numericos, el historial completo, los residuos
  inicial/final, tiempos, barridos, umbral y configuracion efectiva reportada
  por Metodos. No se recalculan residuos ni se presupone una reduccion monotona.
- Ausencias de evidencia se serializan como `null` o historial vacio, segun
  corresponda; no se sustituyen por ceros. Los validadores del transporte
  comprueban coherencia de recuentos, historial, estado y configuracion.
  No prueban exactitud numerica ni autenticidad de la evidencia.
- Propuesta pendiente de confirmacion con Metodos: `failure_code` es un
  identificador tecnico en mayusculas ASCII, digitos y guion bajo, que empieza
  por letra; no un mensaje de excepcion. Un codigo incompatible se rechaza,
  no se publica literalmente. Los mensajes publicos de error se mapearan en
  la frontera HTTP con textos controlados.
- Aun faltan `RunResultDTO` completo, identidad/configuracion del modelo,
  reconstruccion, malla, grafica, errores/advertencias y presupuestos de
  respuesta. No reutilizar este DTO aislado para aceptar snapshots de clientes.
  No se modifica el solver, los puertos o los contratos de dominio.

## PL-03.4b: DTO de reconstruccion

- `ReconstructionDTO` y `a_dto_reconstruccion(result, *, limits)` adaptan
  la reconstruccion interna sin recalcular umbral, contorno ni probabilidades.
  `OK` publica `mask` y `touches_boundary`; `boundary_mask` es obligatorio en
  2D y nulo en 3D. `NOT_RUN` y `FAILED` no publican arreglos ni contacto;
  el contacto desconocido es `null`, no `false`. Se conservan las advertencias
  de la reconstruccion valida; el catalogo de mensajes publicos se acordara
  al componer `RunResultDTO`.
- Se reutiliza `ArrayDTO`: `uint8`, valores 0/1, orden C, Base64. Los arreglos
  conservan la forma local de la ROI: `[y,x]` en 2D y `[i,j,k]` en 3D. No se
  amplian al dominio original ni se trata el exterior como fondo. El origen
  y la geometria se publicaran en el resultado compuesto, no duplicados aqui.
  No se publican `probability_map` ni `solution`.
- El adaptador coteja identidad de geometria y diagnostico, ROI, modo, forma
  de trabajo y umbral frente a la ejecucion. Revalida los contratos existentes
  ante posibles mutaciones de ndarray antes de codificar; no comprueba de nuevo
  la correspondencia con el sistema (el contexto ya no se conserva aqui).
- Los presupuestos de bytes por arreglo y la suma de longitudes Base64 de la
  reconstruccion se verifican antes de convertir/codificar. Un exceso propaga
  `ResourceLimitError(PAYLOAD_LIMIT)`, sin truncar ni presentar una mascara
  parcial como valida. La cota inferior no incluye metadatos, diagnostico,
  malla o grafica: el limite exacto de JSON y la degradacion de salidas
  secundarias quedan pendientes de PL-03.4d. No es una cota de memoria total.
- El modelo Pydantic valida coherencia estructural, no decodifica Base64 ni
  valida el contenido de un snapshot recibido de un cliente. Las pruebas usan
  contratos y datos sinteticos; no acreditan la segmentacion real con SOR.

## PL-03.4c: DTO de servicios (malla y grafica)

- `MeshDTO` y `a_dto_malla(result, *, limits, mesh_atol_mm)` conservan el
  estado de ejecucion: `NOT_APPLICABLE` en 2D; `NOT_RUN` en 3D sin
  reconstruccion; `OK`, `PARTIAL`, `UNAVAILABLE` o `FAILED` en las salidas
  de Servicios. Una malla disponible incluye `vertices`, `faces`, `frame`
  RAS+, `units` mm y `warnings`. `PARTIAL` mantiene el significado de
  contacto con la frontera; se coteja con la reconstruccion. Sin malla,
  los arreglos y marco/unidades son nulos. No se aplica ninguna afin ni se
  modifica el orden de caras o vertices.
- Se propone `mesh_atol_mm` obligatorio, finito y no negativo, como cota
  absoluta del desplazamiento euclideo de cada vertice RAS+ al transportar
  float64 como float32. No se introduce un default de produccion: acordar
  y medir este margen con Servicios e Interfaz (SV-01). Antes de codificar
  se verifican bytes, finitud, rango de indices uint32 y el contrato de
  malla; se revalida el contrato tras convertir vertices para rechazar
  triangulos degenerados. No se garantiza exactitud anatomica ni se vuelve
  a extraer la superficie. `ArrayDTO` conserva orden C y little-endian.
- Una malla que no cabe o no es representable se publica como `UNAVAILABLE`,
  sin arreglos, con motivo tecnico controlado (`PAYLOAD_LIMIT`,
  `MESH_PRECISION_LIMIT` o `MESH_INDEX_LIMIT`). Datos de malla invalidos
  implican `FAILED` (`MESH_INVALID_DATA`); otros motivos internos se
  resumen como `MESH_FAILED` / `MESH_UNAVAILABLE` sin copiar textos libres.
  El fallo conocido `MESH_BOUNDARY_MISMATCH` se mapea a `MESH_INVALID_DATA`.
  No se descarta la mascara ni el diagnostico. Los estados inconsistentes
  de ejecucion no se convierten en exito.
- `GraphDTO` y `a_dto_grafica(result, *, limits)` publican `status`,
  `png_base64` (cadena sin prefijo data URI, o null) y `reason`. Verifican
  MIME y firma PNG y conservan exactamente los bytes proporcionados por
  Servicios, incluso si no converge SOR. No decodifican la imagen ni
  certifican sus curvas. Un exceso de presupuesto de respuesta individual
  implica `UNAVAILABLE` / `PAYLOAD_LIMIT`. No publican nombres de archivo.
- Los motivos son codigos de transporte propuestos, no mensajes libres;
  PL-03.4d debera reflejar los estados y motivos finales en los errores y
  advertencias de RunResultDTO. Los validadores Pydantic son estructurales,
  no validadores de snapshots de clientes. Se limita cada arreglo de malla
  por bytes crudos y la suma de sus longitudes Base64, y la grafica por su
  longitud Base64 (el PNG no es un ArrayDTO). Estos son presupuestos por
  salida, no el presupuesto exacto de JSON agregado ni de memoria total.
  La degradacion por el limite combinado queda pendiente de PL-03.4d.
  Las pruebas de este bloque utilizan contratos y fixtures sinteticos; no
  acreditan extraccion de mallas ni graficas reales.

## PL-03.4d: RunResultDTO y presupuesto de respuesta

- `RunResultDTO` compone los campos v2 de `contratos.md` (seccion 8):
  identidad, geometria, seleccion en coordenadas de trabajo, parametros
  efectivos, normalizacion de la ROI, diagnostico SOR, reconstruccion,
  malla, grafica, errores y advertencias por etapa. Se reutilizan DTO y
  validaciones de seleccion existentes. No publica CSR, `solution`,
  `probability_map`, bytes originales ni un booleano `success` global.
- `effective_model` conserva beta, threshold, boundary_policy,
  weight_policy, normalization_policy, probability_atol (margen efectivo
  de validacion de reconstruccion) y connectivity (4/6 segun modo).
  `effective_solver` conserva method, omega, rtol, atol, max_iterations,
  initialization y stopping_threshold; se cotejan con el diagnostico.
  No se recalcula el umbral de parada ni el residuo. `normalization_record`
  conserva minimum, maximum, policy y constant_intensity. Las afines se
  publican con sus alias H_original, H_work, T_work_to_original sin aplicarlas
  de nuevo; la forma de la mascara es local a la ROI. No se introduce una
  politica de anisotropia ni defaults de produccion.
- Se valida la composicion de modo, seleccion, geometria, configuracion,
  forma de mascara, convergencia y estado de malla/contacto. Un fallo de SOR
  conserva su diagnostico sin reconstruccion; un fallo de reconstruccion
  no se presenta como mascara valida. En 2D la malla es NOT_APPLICABLE.
  En 3D con reconstruccion OK la malla queda disponible, indisponible o
  fallida; no se presenta como NOT_RUN. Los mensajes se asocian a request_id.
- Propuesta de catalogo publico: se reutiliza `DiagnosticMessage` de errores
  HTTP; el adaptador compone errores y advertencias a partir de los estados
  finales de transporte, no de textos de excepciones. MAX_ITERATIONS,
  NUMERICAL_FAILURE y RECONSTRUCTION_FAILED son errores; los motivos de
  malla indisponible/fallida y grafica fallida son errores por etapa; grafica
  indisponible se informa como advertencia. CONSTANT_INTENSITY,
  ROI_BOUNDARY_CONTACT y MESH_PARTIAL se derivan de metadatos de dominio.
  Las advertencias de texto libre recibidas de las capas se resumen por
  etapa como PREVIEW_WARNING, RECONSTRUCTION_WARNING o MESH_WARNING; estas
  dos ultimas sustituyen tambien las cadenas anidadas en la respuesta.
  No se inventa un significado de codigos todavia no acordados. Esta
  propuesta debe acordarse con Interfaz y las capas especializadas. Los
  codigos tecnicos del diagnostico SOR conservan la regla de PL-03.4a.
- `a_dto_run_result` compone un DTO con los presupuestos individuales;
  el endpoint debera utilizar exclusivamente `serializar_run_result_acotado`
  para enviar los mismos bytes que han sido medidos. El serializador
  comprueba el largo exacto de `model_dump_json(by_alias=True).encode("utf-8")`
  (incluye metadatos, historial, Base64 y mensajes). Si la respuesta completa
  no cabe, intenta omitir la malla disponible, luego solo la grafica disponible,
  luego ambas, segun corresponda. Se prioriza conservar el diagnostico,
  mascara y contorno y, entre las salidas secundarias, la grafica numerica
  cuando cabe. La alternativa que conserva solo malla se prueba tambien.
  Cada omision usa UNAVAILABLE/PAYLOAD_LIMIT, sin arreglos ni PNG y con
  mensajes actualizados. No cambia el resultado interno ni reemplaza un
  motivo de fallo previo. Si no cabe ninguna alternativa, se propaga
  ResourceLimitError(PAYLOAD_LIMIT) para mapear a HTTP 413 en PL-03.5.
  Nunca se trunca el historial, ni se recorta o redimensiona la mascara.
  La comprobacion exacta acota los bytes enviados de RunResultDTO, no la
  memoria transitoria de serializacion ni el cuerpo de error HTTP.
- Los modelos son de salida y validacion estructural, no verifican origen
  autentico de snapshots de clientes. Las pruebas utilizan datos sinteticos
  y no acreditan ejecucion real de SOR, Random Walker ni Marching Cubes.
  Siguen pendientes la ruta multipart, el mapeo HTTP, la composicion de
  las capas reales y las pruebas IN-01/02/03. No se declara PL-03 completo.

### PL-03.5: frontera HTTP de segmentacion (composicion inyectada)

- `POST /api/v1/segmentar` recibe exactamente `image` (archivo original) y
  `request` (texto JSON SegmentRequest v2) como multipart/form-data. La
  frontera ASGI limita el cuerpo antes del parser; se verifica el presupuesto
  JSON, el DTO estricto, la seleccion y los presupuestos declarados antes
  de leer el archivo. Se conserva la admision de contenido de Traduccion y
  se cotejan de nuevo identidad, forma y version de preparacion.
- `ConfiguracionSegmentacionHTTP` exige OperacionesSegmentacion (los tres
  puertos) y los margenes `probability_atol` y `mesh_atol_mm`. No se fijan
  valores de produccion: el margen de probabilidades debe ser finito en
  [0, 0.5) y menor que la distancia del umbral a 0 y 1; el de malla es
  finito y no negativo. Un umbral incompatible devuelve INVALID_MODEL_CONFIG
  sin iniciar lectura ni calculo. No se permite configurar estos margenes
  mediante campos adicionales del cliente.
- `create_app(limits, segmentation=config)` registra ambas rutas, con la
  misma instancia de Traduccion para preservar el dominio de preparacion.
  Si solo se inyecta traduccion se conserva la previsualizacion anterior.
  Sin configuracion de segmentacion, la ruta no se publica; `main:app`
  sigue sin operaciones especializadas hasta disponer de la composicion real.
- El cupo ProcessingCapacity se comparte entre previsualizacion y segmentacion
  en una instancia de app. Se ocupa antes del parser y se libera incluso ante
  errores. Lectura, caso de uso y serializacion se ejecutan en threadpool; no
  hay cola de procesamiento prometida, cancelacion garantizada ni timeout de
  SOR nuevo. El cuerpo ya fue acotado por HTTPBoundary antes de ocupar cupo;
  no se garantiza un limite global de memoria ni de concurrencia multiproceso.
- Se devuelve exactamente el JSON UTF-8 de `serializar_run_result_acotado`,
  sin una segunda serializacion de FastAPI, con application/json y no-store.
  OpenAPI declara multipart, RunResultDTO y ErrorDTO para los codigos HTTP
  previstos. El limite exacto se aplica a RunResultDTO, no a ErrorDTO.
- Se reutiliza el mapeo de errores de lectura y recursos. Se tipifican los
  rechazos de seleccion mediante SelectionCode/SelectionError en contratos
  compartidos (subclase de ValueError; mensajes de dominio conservados).
  Los DTO usan PydanticCustomError para identificar los errores semanticos
  sin interpretar mensajes de excepcion: INVALID_ROI, SEED_OUT_OF_BOUNDS,
  MISSING_SEED_CLASS, DUPLICATE_SEEDS y NO_UNKNOWNS se traducen a HTTP 422.
  Antes las validaciones de raiz de seleccion podian devolver 400; se
  actualiza explicitamente la prueba afectada. Se conserva el rechazo 400
  para JSON, campos desconocidos y estructuras incorrectas.
- INPUT_MISMATCH, errores de construccion y configuracion SOR se traducen
  a 422; limites a 413 (o 422 de politica de iteraciones); formato no
  soportado a 415; ocupacion a 503. Se conserva request_id cuando el DTO
  completo fue aceptado y se produce un rechazo previsto posterior. Los
  rechazos anteriores al DTO y los errores inesperados de la frontera
  pueden tener request_id nulo. Los fallos esperados tras aceptar el sistema
  conservan sus estados en una respuesta 200, que no implica convergencia.
  Los errores inesperados se tratan como 500 seguro; un error de validacion
  interno al serializar no se confunde con un rechazo de entrada.
- Pruebas HTTP sinteticas reutilizan los dobles de PL-03.3. Incluyen ambos
  modos, estados de no convergencia, errores de lectura/construccion,
  seleccion, limites, multipart incorrecto, exclusividad del cupo entre
  rutas, liberacion del cupo, privacidad y preservacion exacta de bytes.
  No acreditan SOR, Random Walker, lectura de datos ni mallas reales.
- Pendientes: acordar margenes y presupuestos con las capas, inyectar sus
  implementaciones reales, integrar Interfaz y ejecutar pruebas completas
  en el entorno bloqueado y CI oficial. La ruta con dobles no es evidencia
  de segmentacion efectiva ni validacion clinica.

### PL-04.1a: snapshot reenviado y validacion estructural

- `RunCoreDTO` reutiliza los campos y validaciones comunes de `RunResultDTO`
  y `RunSnapshotDTO`. No se cambia el contrato HTTP v2 de segmentacion.
  El snapshot incluye identidad, geometria, seleccion, configuracion efectiva,
  normalizacion, diagnostico y reconstruccion; excluye malla, grafica, mensajes
  globales, vector solucion y probabilidades. Las metricas opcionales para CSV
  se incorporaran al definir su contrato en PL-04.2/3.
- Para CSV de diagnostico se permite reenviar `mask=null` y
  `boundary_mask=null` aun con reconstruccion OK, conservando su estado y
  `touches_boundary`. No implica que haya una mascara validada disponible.
  Una reconstruccion no ejecutada o fallida conserva su estado sin arreglos.
  Evaluacion y PNG exigiran una mascara validada, ademas de la comprobacion
  contra el archivo original; la omision de arreglos no habilita dichas rutas.
- `parsear_run_snapshot` acota el JSON antes de parsearlo con Pydantic estricto;
  `validar_snapshot` aplica los limites de dominio, ROI, semillas, incognitas,
  iteraciones y bytes de arreglo antes de decodificar. Reutiliza `SpatialGeometry`
  e `InputGeometry` con margen geometrico explicito de Control; no acepta
  tolerancia geometrica elegida por el cliente. Los arreglos binarios locales
  validados son booleanos y de solo lectura. Se comprueban semillas exactas,
  contacto de frontera y pertenencia del contorno al primer plano, sin generar
  nuevos resultados ni recalcular el contorno.
- `SnapshotValidado` acredita coherencia estructural, no autenticidad ni
  correspondencia con el original. No reconstruye A,b, probabilidades ni
  SolverResult con una solucion ficticia. No recalcula SOR ni calcula Dice/IoU.
  PL-04.1b comprobara archivo, identidad, version de preparacion y geometria;
  el mapeo HTTP, la revalidacion de referencias y los presupuestos de respuestas
  y archivos de exportacion se completaran en los subbloques posteriores.
  No confiar en textos de advertencia reenviados para logs o exportacion.
- Decision propuesta: separar la omision de arreglos del estado numerico y
  reutilizar las tolerancias de admision geometricas de Control. Los valores de
  produccion y los limites reales de los JSON de snapshot siguen pendientes de
  medicion y acuerdo. Pruebas sinteticas, no evidencia de evaluacion o exportacion
  funcional ni de autenticidad del snapshot.

### PL-04.1b: revalidacion del origen

- `SnapshotValidado.identidad` proyecta hash, version de preparacion y
  geometria a `IdentidadResultado`, sin dependencia HTTP en casos de uso.
  `revalidar_origen` comprueba el presupuesto de archivo y formas, reutiliza
  `leer_datos_verificados` (SHA-256 antes de leer, limites de lectura y datos
  decodificados), coteja geometria completa y vuelve a solicitar la vista para
  comprobar la version de preparacion. No prepara ROI, no construye A,b, no
  ejecuta SOR, no recalcula mascara ni usa la referencia.
- Decision propuesta: los campos serializados de identidad geometrica se
  comparan exactamente, sin remuestreo ni tolerancia de cotejo adicional. La
  tolerancia interna de admision de `SpatialGeometry` no es un campo del DTO;
  cada geometria se valida con su propia politica explicita. La comparacion
  entre lector y vista sigue incluyendo dicha tolerancia interna. Un cambio
  de hash, geometria o version declarados provoca `InputMismatchError`; una
  inconsistencia interna del puerto conserva `RuntimeError`. Se propagan los
  errores tipados del lector y los de limites sin sustituirlos por otro codigo.
- `OrigenRevalidado` conserva los datos y la vista del mismo archivo en la
  solicitud para reutilizarlos en evaluacion/PNG sin nueva lectura. La vista
  uint8 interna se acota por la forma ya verificada; no se serializa aqui.
  No se acredita autenticidad del snapshot, normalizacion declarada, digest
  del sistema, pertenencia a paciente ni procedencia de la mascara. Los casos
  de uso posteriores exigiran mascara mediante `exigir_mascara` antes de
  invocar la lectura cuando corresponda; CSV diagnostico no usa este puerto.
- Pruebas con dobles 2D/3D: coincidencia, limites antes de leer, errores del
  lector, cambios de formato/forma/afines/espaciado/transformacion/procedencia,
  version y respuesta de vista incoherente. Sin datos medicos ni solver real.
