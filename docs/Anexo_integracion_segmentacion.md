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
