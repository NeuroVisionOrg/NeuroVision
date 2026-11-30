# PL05.2d.3 - Protocolo de aceptación de NeuroVision

**Versión:** 1.2, ajustes R2 del PR #12 (29 de noviembre de 2026, hora de Colombia).
**Base de preparación:** PR #11 integrado en `develop`,
`e5f5dc7cece697e6afcd0cb524f9eecfe1c037e8`.
**Estado:** procedimiento preparado; ejecución productiva pendiente.

Este anexo operacionaliza el [plan de pruebas](plan_pruebas.md), los hitos
H2-H5 del [cronograma](07_Cronograma.md), la
[matriz de trazabilidad](Anexo_trazabilidad_aceptacion.md) y el
[registro de evidencias](Anexo_registro_evidencias.md). No cambia prioridades,
contratos, responsables, tolerancias ni alcance. Los valores de los oráculos
son resultados esperados, no observaciones. No es un manual del producto ya
terminado ni evidencia de aceptación clínica.

## 1. Puertas y responsabilidades

| Puerta | Entrada y verificación | Salida exigida |
|---|---|---|
| H2 | Firmas acordadas; cada responsable entrega y prueba su núcleo. Jennifer: MT-01 a MT-07 y SOR único; Yenderson: TR-01 a TR-08 y SV-01 a SV-06 según alcance; Johan: visor/selección con DTO; Jherson: CT y AR. | Núcleos comprobados según el cronograma, PR revisados y dependencias identificadas; un doble no demuestra integración. |
| H3 | Núcleos 2D integrados; composición real de Control. | IN-01/03 y AC-01, máscara/contorno, diagnóstico, gráfica y exportaciones reales. |
| H4 | Núcleos 3D comprobados; mismo SOR que en 2D. | IN-02/03 y AC-02, FX-02/05 y FX-04 con ROI desplazada, geometría, cortes, malla válida y exportaciones reales. |
| H5 | H3/H4, puerta de datos para casos reales. | IN-04, AC-03/04, PF-01 a PF-04, manual, contribuciones, limitaciones y CI oficial del candidato final. |

Control coordina el orden 2D antes de 3D (decisión NV-DEC-20261129-05),
sin detener el trabajo paralelo 3D. Las decisiones 01 a 05 del
[registro canónico](decisiones/registro.md) se mantienen. No transferir
responsabilidades sin acuerdo; todos participan en pruebas y revisiones.
Una entrega incremental de una capa no acredita un hito completo.

## 2. Preparación de cada ejecución

1. Identificar un candidato limpio, su SHA, rama, entorno y lockfiles.
   Revisar que los PR especializados estén incorporados o se identifique el
   candidato de integración exacto. No mezclar código de otros SHA sin registro.
2. Verificar las APIs públicas reales y la composición de `create_app`, con
   una sola Traducción compartida, un solo `resolver_sor` y los Servicios
   disponibles. En la base de preparación `main.py` aún llama `create_app()`
   sin proveedores: health no acredita segmentación y las rutas faltantes
   bloquean IN-01/02. No habilitar adaptadores ficticios para pasar esta puerta.
3. Verificar límites explícitos, márgenes de reconstrucción y geometría
   acordados, y configuración efectiva del modelo y solver. Usar el
   [perfil piloto sintético](Anexo_configuracion_piloto.md) únicamente para
   sus casos admitidos; no interpretar sus topes como rendimiento medido.
4. Generar archivos de prueba a partir de los módulos del mismo candidato.
   Usar los manifiestos de [fixtures](Anexo_fixtures_aceptacion.md) para
   seleccionar entradas, parámetros y oráculos; no enviarlos como request.
5. Registrar criterios y tolerancias antes de ejecutar. Para los casos sin
   configuración numérica cerrada (FX-03/04), acordar y anotar beta, omega,
   tolerancias, máximo y referencia independiente si procede. No atribuirles
   una máscara exacta o un número de barridos que sus oráculos no fijan.
6. Ejecutar controles locales y conservar logs/JSON/XML/capturas sintéticas
   conforme al registro de evidencias. Un rechazo previsto puede ser una
   prueba aprobada; una etapa no ejecutada es pendiente o bloqueada.

### Preparar los paquetes de datos

Desde la raíz, Git Bash y `.venv` con las dependencias bloqueadas:

```bash
set -o pipefail
SHA=$(git rev-parse HEAD)
DESTINO="$HOME/Downloads/NeuroVision_aceptacion/$SHA"
mkdir -p "$DESTINO" &&
  python -m tests.apoyo.fixtures_aceptacion_2d "$DESTINO/FX_2D.zip" &&
  python -m tests.apoyo.fixtures_aceptacion_3d "$DESTINO/FX_3D.zip" &&
  python -m tests.apoyo.fixtures_aceptacion_resultados "$DESTINO/FX_resultados.zip" &&
  python -m tests.apoyo.fixtures_aceptacion_invalidos "$DESTINO/FX_invalidos.zip"
```

Los escritores son exclusivos: para repetir, elegir un destino nuevo; no
sobrescribir evidencia anterior. Extraer en directorios distintos y verificar
los hashes de archivos con su manifiesto. Conservar archivos sintéticos y
logs fuera de Git salvo decisión de incorporar material de prueba revisado.
No usar pacientes, descargas clínicas o máscaras de referencia para construir
semillas, ROI o probabilidades de la segmentación evaluada.

### Construir las solicitudes HTTP v2

Consultar el [anexo de ejemplos HTTP](Anexo_fixtures_HTTP_v2.md) y los DTO
vigentes para la forma de cada solicitud, sin reutilizar las identidades o
resultados de los dobles. Enviar `request` como parte textual multipart, con
`contract_version="2"`; en preview incluir `mode` (`2d` o `3d`). En segmentación
usar un UUID de solicitud, `input_id`, `preparation_version`, `work_shape` de
la previsualización real, ROI exclusiva, semillas con etiquetas `background`
y `foreground`, `model` y `solver`. HTTP inicializa en cero: no enviar `x0`
ni un selector `method`; otros x0 se prueban en la API interna del solver.
Para evaluar usar `image`, `reference`, `snapshot`, `reference_policy` y
`association` según el DTO de evaluación (los últimos tres dentro de request).
Para exportar usar `export_kind="numeric_csv"` sin imagen y `metrics` opcional,
o `export_kind="processed_png"` con imagen original y `slice_index` nulo en
2D o índice global válido en 3D. Construir el snapshot con los campos de
RunSnapshotDTO del resultado real, no con el DTO completo ni con valores
inventados; su coherencia estructural no demuestra autenticidad.

## 3. IN-01 y AC-01: recorrido 2D

### Backend real

| Paso | Acción | Criterio de aprobación y evidencia |
|---|---|---|
| 2D-01 | `GET /api/v1/health`; comprobar rutas configuradas y esquema HTTP v2. | Health y composición correcta; esquema y proveedores reales identificados. Si faltan operaciones, marcar BLOQUEADA. |
| 2D-02 | `POST /api/v1/previsualizar` con FX-01.png, parte `image` y JSON textual `request`. | Forma (2,2), intensidades escalares decodificadas 128 y vista uint8 cero por rango constante; conservar identidad y versión de preparación reales. |
| 2D-03 | `POST /api/v1/segmentar` con los mismos bytes originales, identidad devuelta, ROI completa, BG (0,0), FG (1,0), beta=0, threshold=0.5, omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000. | Min/max 128, g=0 y aviso de intensidad constante; A CSR float64 `[[2,-1],[-1,2]]`, b=[0,1], n=2, nnz=4 y orden C. Solución y diagnóstico según sección 5. |
| 2D-04 | Reconstruir a partir de la solución real y generar gráfica. | Semillas exactas; máscara y contorno `[[0,1],[0,1]]`, contacto de frontera verdadero, malla NOT_APPLICABLE; gráfica de historial real. |
| 2D-05 | Exportar CSV y PNG del snapshot de esa ejecución. | CSV con historial y configuración efectivos; PNG decodificable, geometría y superposición coherentes. Identidades y cabeceras según C-07. |
| 2D-06 | Repetir flujo con FX-03.png y parámetros fijados antes de la prueba. | Forma (80,120), ROI x=[20,60), y=[10,50); BG (20,10), FG (34,25); local (14,15), índice C=614, min/max 50/167, intensidad 93, g=43/117. Máscara local (40,40) si converge, superposición en origen (20,10). |

**TR-01, admisión positiva adicional:** crear dos PNG estáticos del mismo
patrón gris asimétrico de FX-03 (L y RGB con canales exactamente iguales)
y un JPEG L válido del mismo patrón. Previsualizar cada uno con el lector
real; verificar forma, intensidades escalares, identidad por bytes y vista
según C-02. Los PNG deben conservar intensidades idénticas; para JPEG comparar
contra sus píxeles decodificados de referencia, no los valores PNG previos a
la compresión con pérdida. Incluir JPEG RGB cuyo resultado decodificado sea
acromático, comprobar igualdad exacta de canales antes de exigir admisión.
Ejecutar también selección válida de cada caso sin atribuirles una máscara
analítica no fijada; conservar el rechazo de RGB verdadero, alfa y APNG.

En la prueba interna observar A, b, solución y correspondencia de filas con
las APIs reales. El DTO HTTP no publica CSR ni el vector solución; verificar
el diagnóstico y la máscara en la frontera y el resultado numérico en tests
independientes de los proveedores reales o instrumentación de prueba acotada
que no reemplace el algoritmo. No introducir un endpoint de depuración.

### Navegador (AC-01)

- Cargar FX-03, comprobar proporción 120:80, aplicar zoom y pan y seleccionar
  las coordenadas conocidas. Editar/eliminar semillas, rechazar duplicados y
  mostrar ambas clases; seleccionar sin invertir x/y ni incluir el extremo.
- Ejecutar con parámetros explícitos, observar loading y estado terminal,
  diagnóstico, gráfica, original y máscara/contorno desplazados. Exterior de
  ROI no evaluado; no mostrarlo como fondo segmentado por el método.
- Descargar CSV y PNG desde la ejecución seleccionada y verificar el contenido.
  Provocar las alternativas de CU-01/CU-05 e IN-03 (sección 6). Guardar captura
  o registro sintético con SHA, navegador y resultado observado.

## 4. IN-02 y AC-02: recorrido 3D

| Paso | Acción | Criterio de aprobación y evidencia |
|---|---|---|
| 3D-01 | Previsualizar FX-02.nii y .nii.gz. | Forma (4,2,2), RAS+, afines y transformación identidad, 1 mm; datos escalares y vista equivalentes. Los archivos de bytes distintos tienen input_id distintos. |
| 3D-02 | Segmentar ROI completa, todo i=0 BG y todo i=3 FG; beta=ln(4), threshold=0.5 y misma configuración de SOR que FX-01. | A con bloques B/C del oráculo FX-02, n=8, nnz=32, b=(0,0,0,0,1,1,1,1), orden C; comprobar solución, residuo y mismo solver. |
| 3D-03 | Reconstrucción y servicios. | Probabilidades por plano i: 0, 1/6, 5/6, 1 dentro de tolerancia; máscara 0 en i=0,1 y 1 en i=2,3. Contacto de frontera; malla parcial válida o indisponibilidad justificada, no tapas inventadas. |
| 3D-04 | Cargar FX-04.nii/.nii.gz y verificar preparación/selección. | Forma original (26,18,38), trabajo (18,26,38); aplicar escala de cabecera y H_work=H_original@T. ROI i=[10,14), j=[20,25), k=[30,36); FG (12,23,34) local (2,3,4), índice C=82, físico (35,39,79) mm. Axial k=34 es `work[:,:,34].T`. |
| 3D-05 | Ejecutar FX-05-8 con el manifiesto: ROI completa, caras exteriores BG, FG (4,4,4), beta=ln(100), threshold=0.5, solver de ensayo. | 215 incógnitas; si converge, máscara con semillas exactas y frontera BG. Comparar con solución lineal independiente en prueba, no con máscara impuesta; malla interior procedente de esa máscara. Si no converge, registrar fallo y no cerrar el recorrido. |
| 3D-06 | Verificar Servicios por separado con FX-06 y FX-08. | Extremos RAS+ de FX-06 (28,38,72) a (34,44,78) mm; afín aplicada una vez, caras válidas, normales y precisión acordada. FX-08: TP=2, FP=1, FN=1, Dice=2/3 e IoU=1/2 y restantes casos del oráculo. |
| 3D-07 | CSV de diagnóstico y PNG axial desde snapshot de ejecución con máscara válida. | PNG de forma y origen correctos: índice global k dentro de ROI, vista transpuesta a filas/columnas y máscara desplazada; nombre asociado al run_id y k. CSV asociado a la misma ejecución. |

**3D-08 (R1-03): reconstrucción y exportación de FX-04 desplazado.** No
basta previsualizarlo. Acordar y registrar antes del ensayo beta, threshold y
configuración SOR (por ejemplo, beta=0, threshold=0.5 y configuración de prueba
de FX-01; no son defaults). Ejecutar las operaciones reales sobre el original
y la selección exacta de 3D-04. Exigir un resultado convergente y válido para
cerrar el subcaso; si no converge, conservar diagnóstico y no sustituir la
máscara. Contrastarlo en prueba con un sistema/solución de referencia
independiente para la configuración efectiva y tolerancias acordadas, nunca
usar esa referencia como resultado productivo. Comprobar:

- Forma local de probabilidades y máscara volumétrica `(4,5,6)`, origen de
  ROI `(10,20,30)` en trabajo y semillas exactas. C-04 exige contorno solo
  en 2D: `boundary_mask` debe ser nulo en el DTO 3D. FG `(2,3,4)` local
  corresponde a `(12,23,34)`
  global; su índice plano C es 82 en el recorte y corresponde a una
  semilla, no a una fila de incógnita. BG en el origen. Contrastar la máscara
  reconstruida con la solución válida y el umbral, no inventar una máscara fija.
- Corte axial global `k=34` corresponde a `k_local=4`; vista completa
  `work[:,:,34].T` de forma `(26,18)` filas/columnas; máscara local de ese
  plano transpuesta `(5,4)` colocada en filas `20:25`, columnas `10:14`.
  FG ocupa fila 23, columna 12 de la vista (fila local 3, columna local 2).
  Contrastar píxeles interiores y exteriores al recorte con la superposición
  esperada según el contrato, y repetir en otro k dentro de ROI. Exterior no
  evaluado, sin representar una máscara calculada fuera del dominio.
- Comprobar `H_work @ [12,23,34,1] = [35,39,79,1]`, coincidencia con
  `H_original @ [23,5,34,1]` y transformación de otros puntos del recorte
  para detectar traslación/orden/afín duplicada; si hay malla, verificar
  correspondencia física de vértices con la máscara real y el origen aplicado
  una sola vez, sin exigir superficie cerrada si toca frontera.
- Reenviar snapshot válido y archivo original a `processed_png` con
  `slice_index=34`; abrir PNG, verificar dimensiones, corte, posición de la
  superposición de máscara y nombre asociado al run_id y k; CSV del mismo run.
  No exigir un contorno volumétrico ni un campo adicional al contrato. Un
  `slice_index` fuera de `[30,36)` debe rechazarse. Verificar que el servicio
  no recibe k local como global y que exportar no invoca SOR. Usar también la
  superposición real del navegador para detectar una transposición errónea.

FX-05-16 se reserva también para PF-02. No exigir Dice=1 ni un número fijo
de triángulos/barridos. La referencia independiente con etiquetas 0/2 solo
se admite en evaluación. No usar una extrusión de PNG para simular 3D.

### Navegador (AC-02)

- Navegar primero/último corte y k=34 de FX-04. Verificar coordenadas, ROI
  volumétrica y semillas en cortes distintos, edición y conservación de k.
- Ejecutar FX-02, FX-05-8 y el recorrido desplazado 3D-08 con FX-04. Mostrar diagnóstico, máscara por corte y estado
  de malla separado. Rotar/acercar la malla interior válida, comprobar escala
  y proporciones; indicar superficie parcial y no evaluado fuera de ROI.
- Descargar PNG del corte seleccionado y CSV del run correspondiente.
  Ejercitar CU-02/CU-05, incluyendo índice fuera de rango, falta de semillas
  y estados de malla indisponible. En CU-02.A1, intentar cargar un JPG
  aislado en modo 3D: impedir ejecución volumétrica, informar formato no
  admitido y ofrecer volver a 2D; no extruir ni inventar profundidad.
- CU-02.A7: con máscara y diagnóstico válidos, provocar por separado fallo
  de generación y fallo de renderizado (inyección acotada en prueba del
  visor). Mantener máscara/cortes y diagnóstico consultables, informar que
  la malla/visualización no está disponible, no cerrar AC-02 como completo.
  Distinguir fallo de renderizado cliente del estado de malla del backend.
- SV-02: ejecutar extractor real por separado con las variantes FX-07
  vacía, llena sin cruce, dominio delgado/insuficiente y superficie truncada.
  No inventar superficie: UNAVAILABLE con motivo si no representable;
  PARTIAL si hay superficie abierta válida o indisponibilidad justificada
  en frontera. Preservar máscara y diagnóstico cuando sean válidos. Guardar
  evidencia de interacción real y de cada caso aislado.

## 5. Verificación numérica independiente (MT y PF-01)

Para FX-01/02, usar x0=0, omega=1.2, rtol=1e-6, atol=1e-10 y máximo 2000
como configuración de prueba. Recalcular el residuo verdadero `norm(b-A@x)`
con el A y b efectivos; tau=max(atol, rtol*norm(b)). Exigir residuo <= tau
(1e-6 para FX-01, 2e-6 para FX-02) y error infinito <=1e-6 respecto a la
solución analítica (1/3,2/3) y (cuatro 1/6, cuatro 5/6), respectivamente.
No usar la solución analítica para crear la máscara productiva.

Para un barrido FX-01, verificar la actualización interna x=(0,0.6) y
residuo=sqrt(0.4). El resultado público debe ser MAX_ITERATIONS con
solution=None; no recuperar el iterado incompleto como solución válida.
Probar x0 exacto, b=0 con atol válido, tau=0 inválido, último barrido y
fallos numéricos según MT-02 a MT-07. Conservar A/b/x0 sin mutaciones.
No exigir residuo monótono. Métodos Numéricos no conoce imágenes ni HTTP.

## 6. IN-03: fallos y alternativas

| Subcaso | Acción | Resultado exigido |
|---|---|---|
| N-01 | FX-07: RGB real, RGBA, formato falso, PNG truncado, EXIF no identidad; PNG CRC/IEND dañados y APNG según decisiones de revisión R2. | 415 UNSUPPORTED_FORMAT o 422 con código de admisión correspondiente; no orientación, cuadro, reparación ni conversión silenciosa. |
| N-02 | FX-07 NIfTI: 4D, unidades, anisotropía, oblicuidad, afín singular/ambigua, NaN y gzip truncado. | 422 de admisión según manifiesto; sin máscara ni invocación de SOR. |
| N-03 | Fragmentos FX-07: clase ausente, duplicado, ROI vacía/fuera, semilla en límite exclusivo, sin incógnitas. | 422 tipado de selección según manifiesto; no construir/ejecutar solver. |
| N-04 | Identidad, versión o forma discordante con previsualización; archivo original distinto; omega/tolerancias inválidos. | 422 INPUT_MISMATCH o INVALID_SOLVER_CONFIG según contrato; no invocar SOR. JSON/esquema/version HTTP inválidos: 400. |
| N-05 | Grafo interno desconectado de FX-07, contraste beta=1000, contraejemplos SPD efectiva de la devolución R2 con beta=40. | UNSEEDED_COMPONENT, INVALID_WEIGHTS, INVALID_SYSTEM respectivamente, antes de SOR. No epsilon, regularización ni modificación del modelo; justificación de rechazo conservador. |
| N-06 | FX-01/02 reales con máximo 1, omega=1.2, x0=0. | HTTP 200 con MAX_ITERATIONS, historial de dos puntos, sin máscara ni reconstrucción; CSV de diagnóstico permitido; PNG procesado y evaluación rechazados. |
| N-07 | NUMERICAL_FAILURE y fallo aislado de reconstrucción, malla o gráfica. | Estados y diagnóstico preservados según C-03/04/05/08; no máscara inválida, no malla o gráfica inventada. Dobles solo donde se justifique el fallo aislado, con test separado de los proveedores reales. |
| N-08 | Ejercitar límites exactos y +1 de cuerpo, archivo, JSON, expansión, eje/dominio, ROI, semillas, incógnitas, iteraciones, bytes de arreglo y respuesta; cupo y salidas secundarias. | Aplicar la tabla N-08 por recurso: no generalizar 413 a todos los casos; conservar diagnóstico y máscara válidos si solo falla transporte secundario. Liberar cupo y archivos incluso tras excepción. |
| N-09 | Base64 malformado, forma/longitud/dtype incoherentes, máscara no binaria, cara fuera de rango; snapshot con alteración detectable por estructura, consistencia, semillas o identidad/geometría verificable. | Rechazo según C-07/08 cuando la alteración es detectable; no completar datos inexistentes ni permitir NaN/Infinity. No prometer autenticidad de snapshots coherentes modificados por el cliente. |
| N-10 | Cambiar archivo, ROI, semillas o parámetros durante una solicitud y entregar la respuesta antigua; cambiar de caso. | La respuesta obsoleta no reemplaza la vista actual; sesión liberada, no persistencia ni promesa de cancelación del solver. |
| N-11 | Referencia incompatible o asociación no confirmada; PNG sin máscara, k fuera de ROI, CSV con imagen adjunta. | Rechazos C-07/08; no volver a ejecutar SOR. Verificar no-store, mensajes seguros y nombres sin datos privados. |

### N-08: resultados esperados por presupuesto

Mantener válidas las demás condiciones al probar cada límite; usar límites
acotados de prueba cuando no resulte viable alcanzar el máximo del perfil.
Registrar el valor exacto y el exceso, la etapa y el resultado. En el máximo
inclusivo no rechazar *por ese límite* si el resto del contrato se cumple;
no exigir que entradas de frontera inválidas por otra causa sean aceptadas.

| Exceso aislado | Resultado esperado |
|---|---|
| Archivo individual | 413 `FILE_TOO_LARGE`. |
| Bytes descomprimidos, longitud de eje o elementos del dominio | 413 `DECOMPRESSED_LIMIT`. |
| Elementos de ROI, semillas o incógnitas | 413 `ROI_LIMIT`. |
| Cuerpo HTTP, JSON, arreglo esencial crudo o respuesta esencial completa | 413 `PAYLOAD_LIMIT`; verificar bytes crudos y Base64/JSON final, sin truncar máscara ni historial. |
| Máximo de barridos solicitado | 422 `INVALID_SOLVER_CONFIG`. |
| Cupo de procesamiento ocupado | 503 `RESOURCE_BUSY`; comprobar liberación y nueva solicitud. |
| Solo malla o gráfica no transportable, diagnóstico y máscara válidos caben | HTTP 200; salida secundaria `UNAVAILABLE` con `reason=PAYLOAD_LIMIT`, según C-07/08 y anexo piloto. Para malla verificar `max_array_bytes` por arreglo y respuesta; para gráfica, su PNG Base64 y `max_response_bytes` (no es ArrayDTO). No cortar malla/gráfica para fingir disponibilidad. |

Para la última fila provocar exceso individual de malla, gráfica o ambas,
y exceso de respuesta conjunta con arreglos individualmente admisibles.
Verificar la degradación del transporte definida en el perfil piloto; comparar
identidad, máscara y diagnóstico del mismo resultado antes y después de
serializar con distintos límites. Si se repite SOR en ejecuciones separadas,
no exigir igualdad de run_id/request_id ni de tiempos: comprobar asociación
correcta, sistema y configuración comunes, máscara y diagnóstico compatibles.
Si lo esencial tampoco cabe, 413 `PAYLOAD_LIMIT`. Si un exceso se detecta
antes del cálculo, comprobar que no se invocan etapas innecesarias; no exigir
omitir un solver que ya produjo una máscara válida antes de un fallo de
serialización. Separar pruebas de Control con dobles acotados de las de
límites efectivos dentro del lector o de Servicios.

Para N-09, probar las caras fuera de rango en el DTO de malla del resultado,
no en el snapshot, que excluye vértices y caras. CSV sin original solo
verifica coherencia estructural; en PNG y
evaluación se revalida el original donde lo requiere C-07. Un snapshot
modificado que permanece coherente y supera las verificaciones no puede
acreditarse como auténtico: no exigir su rechazo universal ni introducir
firmas, persistencia o mecanismos no acordados. Registrar exactamente qué
invariante se vulneró y el código aplicable.

Para los códigos concretos de FX-07 seguir su manifiesto y C-08. Ratificar
con Traducción la clasificación de nuevos archivos adversos de R2 antes de
cerrar la admisión por bytes. No cambiar el resultado esperado para acomodar
un defecto. Registrar llamadas omitidas, etapa, código y estado real. Un
caso inesperadamente aceptado es FALLIDA; un caso imposible de ejecutar por
falta de implementación es BLOQUEADA, no una prueba aprobada.

## 7. IN-04, PF-02/03 y AC-03/04

- IN-04: fijar entrada, ROI, semillas, modelo y configuración común, ejecutar
  dos omega distintos (valores de ensayo del plan). Verificar mismo system_id,
  distintos run_id y parámetros/diagnóstico efectivos. Cambiar referencia
  solo después de la ejecución; evaluar snapshot de esa máscara con referencia
  compatible e incompatible. No recalcular SOR; conservar la máscara y el
  diagnóstico. CSV y PNG de la ejecución seleccionada, no necesariamente la
  última. Registrar CU-03/04/05 y alternativas de incompatibilidad.
  - CU-03.A5: repetir con omega y al menos otro parámetro (p. ej. tolerancia)
    distintos; comprobar que se identifican ambos cambios y no se interpreta
    como efecto aislado de omega. Si se cambia ROI/modelo, es otro sistema.
  - CU-04.A1: antes de aportar referencia, comprobar que Dice/IoU se muestran
    no disponibles, sin ceros ficticios, y que la segmentación y sus
    exportaciones básicas siguen utilizables. No invocar evaluación sin
    referencia autorizada.
  - CU-05.A3: provocar un fallo de generación o transferencia de CSV/PNG con
    snapshot válido; comprobar mensaje, conservar resultado seleccionado y
    reintentar con el mismo snapshot una vez eliminado el fallo. No ejecutar
    de nuevo SOR ni descargar un archivo vacío como éxito. Separar doble
    acotado de fallo de la exportación real exitosa.
- PF-01: omega 0.8, 1, 1.2, 1.5, 1.8, 1.9 sobre mismos A/b y orden; una sola
  función SOR, registrar también fallos. No elegir el valor por intuición.
- PF-02: 32x32, 64x64, 8^3, 16^3; 32^3 solo si viable con un perfil de ensayo
  separado y revisado. Propuesta de carga determinista para acordar antes
  de ejecutar: generar el patrón entero `floor(255*sum(indices)/sum(d-1))`
  para cada forma (en 2D índices fila/columna, PNG L uint8; en 3D i/j/k,
  NIfTI int16 con afín identidad en mm, escala 1/intercepto 0). ROI completa,
  una semilla BG en el origen y una FG en el extremo opuesto; sin referencia
  de segmentación. Usar beta=0 para comparar el escalamiento de la misma
  regla de pesos, threshold=0.5 y configuración de ensayo FX-01 (incluido
  x0=0); fijar todo salvo forma antes de medir. Son valores propuestos de
  ensayo, no defaults ni resultados medidos. Conservar manifiesto de forma,
  construcción, orden, SHA y parámetros; n=N-2. Si se estudian otros
  patrones/beta, registrar otra serie. Registrar N, semillas, n, nnz y
  tiempos por etapa; conservar estados no convergentes y no cambiar el
  criterio para conseguir una máscara.
- PF-03: medir bytes de entrada/expansión, vistas y arreglos Base64, JSON,
  snapshots, mallas, gráfica y exportaciones; pico RSS y método de medición,
  tiempo, concurrencia y recuperación. Los presupuestos actuales no son una
  cota de RSS o latencia. No fijar umbrales de producción sin evidencia.
- AC-03/PF-04: primero completar la [puerta de datos](Anexo_validacion_datos.md)
  y la sección 5 del plan: licencia de copias específicas, autorización,
  correspondencia y geometría; BRISC_BIN_128 e ITKSNAP_LABEL_2, conversión
  MHA externa validada si corresponde, perfil medido compatible. Fijar ROI y
  semillas independientemente de referencia; reportar métricas solo en ROI,
  fallos y limitaciones. Mantener datos y evidencias sensibles fuera de Git.
- AC-04: repetir instalación desde entorno limpio con lockfiles, documentar
  inicio real de backend/frontend una vez compuestos, manual y ayuda de
  errores; verificar autorías, dependencias, revisión, límites y carácter
  educativo/no diagnóstico. No presentar capturas de dobles como producto.

Para los experimentos aplicar las repeticiones y campos de la sección 6 del
plan; registrar hardware, configuración, calentamiento y todas las medidas.
Si se reduce el número de repeticiones, justificarlo y no descartar fallos.

## 8. Cierre de la revisión y entrega

| Verificación | Responsable y condición |
|---|---|
| Evidencias de cada capa | Autor real; rutas y SHA, casos del plan, resultados positivos/negativos, revisión de devoluciones pendientes. |
| AR-01/02/03 | Jherson y equipo: arquitectura, prueba negativa aislada en copia con limpieza y posterior éxito, SOR único y sin solver externo productivo. |
| IN-01 a IN-04 | Control coordina ejecución con proveedores reales; dobles acotados únicamente donde el plan lo permita. |
| AC-01 a AC-04 y PF | Todos aportan resultados por caso, no una aprobación genérica; conservar bloqueos y desviaciones explícitos. |
| CI final | `bash scripts/ci-local.sh todo`, PR revisado, workflow oficial manual desde develop por operador autorizado, `pr_number`, `sha_revision` completo, `pruebas=todo`; seis jobs aprobados y HEAD/base revalidados antes del merge. |

Actualizar el [registro de evidencias](Anexo_registro_evidencias.md) y la
[matriz](Anexo_trazabilidad_aceptacion.md) con los resultados observados y SHA
reales, enlazar los informes y anotar correcciones. No sumar reejecuciones
como tests nuevos ni cerrar un requisito por el CI agregado. La aceptación
exige los criterios del plan; los defectos críticos bloquean la entrega
relacionada. Cualquier desviación por tiempo, licencia o recursos requiere
registro y acuerdo explícito, sin presentar como cumplido lo pendiente.

El protocolo queda preparado sobre la base del PR #11. Las ejecuciones reales
siguen pendientes de composición, revisiones y admisión según cada caso.
