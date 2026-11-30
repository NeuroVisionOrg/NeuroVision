# PL05.2d.2 - Registro de evidencias de verificación

**Versión:** 1.0, 29 de noviembre de 2026 (hora de Colombia).
**Base de referencia:** merge de PR #11 en `develop`, `e5f5dc7cece697e6afcd0cb524f9eecfe1c037e8`.
**Responsabilidad:** Jherson coordina el registro; cada integrante aporta la evidencia de sus entregas.

Complementa la [matriz de trazabilidad](Anexo_trazabilidad_aceptacion.md) y las
secciones 4, 6, 7 y 9 del [plan de pruebas](plan_pruebas.md). No modifica sus
criterios ni prioridades. Se mantiene el catálogo E01-E13, sin duplicar la ERS.
Los IDs R01-R05 de este registro identifican evidencias, no tareas Jira.

## 1. Evidencias registradas y procedencia

| ID | Fecha / responsable | Candidato y entorno | Procedimiento y resultado observado | Límite de la acreditación |
|---|---|---|---|---|
| R01 | 29-11-2026 / líder | Rama `feat/control-runtime-config` antes del commit, Windows Git Bash, `.venv`, Python 3.13 y Node 22; cambios de 10 archivos (+604/-13), correspondientes al HEAD `d4d4e0a7df8dbcf02250b97fa5bfb4c1f1b0cdbd` de PR #11 | `bash scripts/ci-local.sh todo`: 1087 unitarias/arquitectura, 245 integración, 3 frontend; 1335 total; 5 contratos Import Linter, Ruff, mypy, ESLint, Prettier, TypeScript/Vite y pre-commit aprobados | Salida de terminal aportada por el líder; no incluye informe por nodeid ni SHA impreso durante el CI. Correspondencia con el HEAD por los cambios revisados. No se suma a R02/R03. |
| R02 | 29-11-2026 / líder | Misma rama, incrementos previos al commit | 110 focalizadas de configuración/recursos/arquitectura; 48 focalizadas de compatibilidad (17 nuevas y 31 de fixtures HTTP). CI completo final R01 incorpora las correcciones de Ruff y finales de línea | Las 26 situaciones HTTP usan dobles; las dos pruebas nuevas NIfTI verifican archivos sintéticos y presupuestos, no lector del producto. |
| R03 | 29-11-2026 / revisión técnica asistida | Reconstrucción local de la base con los parches anteriores; siete archivos de pruebas comparados por hash con el merge de #11; Linux, Python 3.13.5 | Reejecución focalizada de los siete archivos de la sección 2: 215 aprobados, cero fallos/errores/omitidos | Solo se verificó identidad de los siete archivos y fuentes documentales seleccionadas; dependencias y resto de la reconstrucción no acreditados como copia byte a byte del commit. No equivale a CI oficial. |
| R04 | 29-11-2026 / verificación remota | [PR #11](https://github.com/NeuroVisionOrg/NeuroVision/pull/11): head `d4d4e0a`, base `0d6055d`, merge `e5f5dc7` | PR cerrado y fusionado; comparación del merge con `develop` idéntica al preparar la matriz | Verificación de integración e identidad, no ejecución de pruebas. `main.py` y APIs especializadas aún sin composición real. |
| R05 | 29-11-2026 / líder | PR #11, workflow oficial reportado favorable | Reporte del líder de todos los jobs en verde antes del merge | PENDIENTE anexar URL/log del run, inputs `pruebas=todo`, HEAD/base evaluados, actor y resultado de los seis jobs. No inferir estos datos del merge. |

La salida R01 incluye 51 advertencias en Python unitarias/arquitectura y una en
integración, asociadas a Starlette y scikit-image; no se ocultan ni justifican
un cambio de lockfile en este incremento. El hook de rama protegida se omitió
por el procedimiento local existente. El resto de hooks terminó aprobado.
Los CI históricos de otras bases permanecen en sus documentos originales.

## 2. Reejecución focalizada R03

Los siguientes recuentos corresponden a funciones/casos parametrizados
realmente ejecutados, no al número de requisitos. Las rutas enlazan a las
pruebas de la base; sus blobs Git coincidieron con el candidato de referencia.

| Archivo | Casos aprobados | Alcance |
|---|---:|---|
| [tests/architecture/test_dependencias.py](../tests/architecture/test_dependencias.py) | 25 | Inspección AST y predicado de dependencias permitidas/prohibidas. |
| [tests/unit/test_preparacion_segmentacion.py](../tests/unit/test_preparacion_segmentacion.py) | 42 | Preparación de Control con dobles, identidad, selección y presupuesto. |
| [tests/unit/test_previsualizacion_control.py](../tests/unit/test_previsualizacion_control.py) | 44 | HTTP preview con doble, errores, concurrencia, cierre y event loop. |
| [tests/unit/test_reconstruccion.py](../tests/unit/test_reconstruccion.py) | 41 | Contratos de modelo, contexto, digest y validación de resultados construidos. |
| [tests/unit/test_solver_config.py](../tests/unit/test_solver_config.py) | 48 | Configuración e invariantes de SolverResult sintético, no barridos reales. |
| [tests/unit/test_perfil_piloto_fixtures.py](../tests/unit/test_perfil_piloto_fixtures.py) | 14 | Presupuestos y DTO de selección/vista de fixtures. |
| [tests/integration/test_perfil_piloto_http.py](../tests/integration/test_perfil_piloto_http.py) | 1 | Igualdad del paquete de 26 escenarios HTTP con límites originales y piloto. |
| **Total** | **215** | Verificación independiente y parcial. |

Entorno de R03: NumPy 2.3.5, SciPy 1.17.0, pytest 9.0.2, FastAPI 0.128.2,
Pydantic 2.13.5, Pillow 12.3.0, HTTPX 0.28.1, Starlette 0.50.0, scikit-image
0.26.0. No es el entorno completo bloqueado; NiBabel no estaba disponible.
No se ejecutaron aquí Ruff, mypy, Import Linter ni frontend. No interpretar el
recuento R03 como nuevas pruebas ni extrapolarlo a las suites no ejecutadas.
Reproducción en el entorno del proyecto (sin instalar dependencias nuevas):

```bash
python -m pytest -q \
  tests/architecture/test_dependencias.py \
  tests/unit/test_preparacion_segmentacion.py \
  tests/unit/test_previsualizacion_control.py \
  tests/unit/test_reconstruccion.py \
  tests/unit/test_solver_config.py \
  tests/unit/test_perfil_piloto_fixtures.py \
  tests/integration/test_perfil_piloto_http.py
```

## 3. Registro por caso del plan de pruebas

Se registran los 55 IDs del plan (51 de la sección 4 y cuatro de la sección 6).
La prioridad y el responsable de cada grupo son los canónicos. **PARCIAL**
significa que el subcaso indicado tiene evidencia de contrato, Control, oráculo
u otra parte, y falta comprobar el criterio íntegro. **BLOQUEADA** indica que
una implementación, composición o admisión impide ejecutar el criterio real.
**PENDIENTE** indica que falta ejecución específica, sin atribuir un fallo.
**APROBADA** se refiere exclusivamente al alcance del caso identificado, nunca
al producto completo. R01 es agregado; R03 permite identificar resultados por
archivo para el alcance de la sección 2. Las referencias E01-E13 indican rutas
y naturaleza de las pruebas; no implican que cada criterio haya sido aprobado.

### Interfaz - Johan

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| UI-01 / P0 | E02/E10, R01/R03: vista y forma transportadas por Control con fixtures. | BLOQUEADA: carga, visor, navegación de cortes y errores reales. |
| UI-02 / P0 | E03/E10/E12, R01/R03: dos pruebas TS de coordenadas y oráculos FX-03/04; no interacción del visor. | PARCIAL: zoom/pan, inversa, selección y cambio de corte en navegador. |
| UI-03 / P0 | E02/E03, R01/R03: validación de clases, límites y parámetros en contratos. | BLOQUEADA: edición, eliminación, persistencia por corte y validación frontend. |
| UI-04 / P0 | E05/E10/E11, R01: DTO y compatibilidad geométrica de malla. | BLOQUEADA: máscara real, exterior no evaluado y malla interactiva. |
| UI-05 / P0 | E04/E05/E09, R01/R03: diagnóstico y estados diferenciados en contratos/HTTP con dobles. | BLOQUEADA: estados visibles, errores y no publicar máscara inválida. |
| UI-06 / P0 | E02/E06/E09, R01/R03: identidades y rechazo de origen incompatible en Control. | BLOQUEADA: respuesta obsoleta, invalidación de sesión y ausencia de persistencia. |
| UI-07 / P1 | E06/E07/E09, R01/R03: transporte de métricas/exportación de snapshot. | BLOQUEADA: comparar ejecuciones reales y descargar la seleccionada. |

### Control - Jherson

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| CT-01 / P0 | E01/E02/E05-E07/E09, R01/R03: health, multipart y rutas configuradas con dobles; DTO v2 estricto. | PARCIAL: repetir sobre composición real; health solo acredita servicio base. |
| CT-02 / P0 | E02/E03, R01/R03: `test_rechaza_seleccion_2d`, `test_rechaza_seleccion_3d` y `test_rechaza_identidad_de_dominio` en preparación. | PARCIAL: geometría verdaderamente decodificada y rechazo antes de solver real. |
| CT-03 / P0 | E02/E04/E08, R01/R03: configuración SOR/modelo, identidad, presupuesto y composición con dobles. | PARCIAL: configuración efectiva del constructor y solver reales. |
| CT-04 / P0 | E04/E05, R01: `test_ejecucion_segmentacion.py` verifica orden y omisión de etapas con dobles. R03 verifica preparación en ambos modos. | PARCIAL: el subflujo de dobles tiene evidencia; repetir con las APIs especializadas publicadas y un único SOR. |
| CT-05 / P0 | E04/E05/E09, R01/R03: transporte de no convergencia, fallos de reconstrucción y secundarios sin inventar máscara. | PARCIAL: provocar no convergencia y fallos reales; no confundir diagnóstico simulado con medición. |
| CT-06 / P0 | E02/E05/E09/E10, R01/R03: validación y serialización Python, ida/vuelta de arreglos y límites de vista. | PARCIAL: interoperabilidad TS, endian/orden C y resultados reales; no acreditar ida/vuelta TS por tests Python. |
| CT-07 / P0 | E08/E09, R01/R02/R03: presupuestos, 503/cupo, cierre y lectura fuera del event loop con doble de preview. | PARCIAL: expansión limitada en lector real, servicios, medición de memoria y tiempo. |
| CT-08 / P1 | E06/E07/E09, R01/R03: revalidación y asociación de snapshots, rutas con dobles sin SOR; CSV de diagnóstico. | PARCIAL: referencia y exportación reales con selección correcta; no autenticidad del snapshot. |
| CT-09 / P0 | E04/E09, R01/R03: `test_digest_canonico_es_reproducible_y_sensible_a_datos`; escenarios con identidades fijadas. | PARCIAL: mismo sistema real para distintos omega, run_id nuevos y pruebas de asociación en UI. |
| CT-10 / P0 | E01/E08/E13, R01/R03: no-store en preview, errores públicos y cierre; controles de secretos locales. | PARCIAL: revisar logs, temporales, datos de sesión y nombres con operaciones y datos autorizados. |

### Traducción de Datos - Yenderson

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| TR-01 / P0 | E02/E10, R01/R03: contratos de entrada y fixtures PNG/JPEG/negativos; no lector por bytes integrado. | BLOQUEADA: decodificación escalar, integridad, profundidad, APNG y rechazos tipados. |
| TR-02 / P0 | E10/E11, R01/R02: NiBabel y paquetes NIfTI; afines, escala y negativos como fixtures. | PARCIAL: lector real `.nii/.nii.gz`, límites antes de expandir y todas las admisiones/rechazos. |
| TR-03 / P0 | E03/E10/E11, R01/R03: oráculo FX-04 y geometría; compatibilidad de permutación/inversión. | PARCIAL: aplicar orientación, escala, afín y cortes en Traducción real. |
| TR-04 / P0 | E03/E10, R01/R03: contexto/registro de normalización y oráculo FX-04. | BLOQUEADA: min-max de ROI completa, constante y vista independiente en datos reales. |
| TR-05 / P0 | E10, R01: pesos y subdesbordamiento previstos en oráculos. | BLOQUEADA: grafo real 4/6, simetría y pesos válidos; no regularizar. |
| TR-06 / P0 | E04/E10, R01/R03: CSR, digest, soluciones analíticas FX-01/02 como oráculos. | BLOQUEADA: construir A,b reales, partición/orden y SPD efectiva demostrable. |
| TR-07 / P0 | E03/E04/E10, R01/R03: selección, partición y fallos contractuales; fixture desconectado. | BLOQUEADA: validar anclaje y sistema almacenado antes de SOR. |
| TR-08 / P0 | E03/E05/E10, R01/R03: validación de reconstrucción creada, orden C, semillas y máscara sintética. | BLOQUEADA: reconstruir desde solución SOR real, contorno, frontera y fallos de dominio. |
| TR-09 / P1 | E06/E10/E13, R01: asociación y oráculos de referencia. | BLOQUEADA: alineación/etiquetas real, prueba de independencia y admisión de casos autorizados. |

### Métodos Numéricos - Jennifer

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| MT-01 / P0 | E04/E10, R01/R03: contrato LinearSystem y oráculos analíticos. | BLOQUEADA: ejecutar el mismo resolver_sor real sobre FX-01/02. |
| MT-02 / P0 | E04/E10, R01: valor esperado de un barrido en el plan; no se observó un barrido productivo. | BLOQUEADA: comprobar orden, actualización y residuo con x0 cero y no cero. |
| MT-03 / P0 | E04, R01/R03: `test_solver_config.py` y `test_sistema.py` cubren precondiciones. | PARCIAL: comprobar rechazo en entrada efectiva de SOR sin comenzar barridos. |
| MT-04 / P0 | E04, R01/R03: `test_convergencia_inicial_no_requiere_barridos`, umbral absoluto y resultado sintético. | PARCIAL: ejecutar x0 exacto, b=0 y convergencia en último barrido. |
| MT-05 / P0 | E04/E05, R01/R03: `test_maximo_de_iteraciones_sin_solucion` y transporte de estado. | PARCIAL: forzar máximo real de un barrido FX-01/02 y verificar residuo. |
| MT-06 / P0 | E04/E05, R01/R03: `test_fallo_intermedio_conserva_historial_finito`, fallo inicial e invariantes de diagnóstico. | PARCIAL: inducir fallo del cálculo real o doble acotado del residuo dentro del solver. |
| MT-07 / P0 | E04, R01/R03: invariantes de SolverResult; Control comprueba correspondencias con dobles. | PARCIAL: no mutación de A,b,x0, barridos, residuo independiente y tiempo real. |
| MT-08 / P1 | E04/E10, R01: parámetros de prueba y plan experimental. | BLOQUEADA: barrido de omega con A,b,x0 y criterio fijos; conservar fallos y medidas. |

### Servicios - Yenderson

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| SV-01 / P0 | E05/E10/E11, R01: Marching Cubes de biblioteca sobre FX-06 y límites físicos exactos; DTO de malla. | PARCIAL: servicio real, normales/orientación y tolerancia de transporte acordada. |
| SV-02 / P0 | E05/E10, R01/R03: fixtures vacíos/llenos/truncados, estado de malla y preservación de máscara con dobles. | PARCIAL: casos del extractor real, límites y frontera sin tapas ficticias. |
| SV-03 / P0 | E06/E10, R01: conteos FX-08 y contratos de métricas. | BLOQUEADA: cálculo real por Servicios con referencia alineada y dominio ROI. |
| SV-04 / P0 | E04/E05/E09, R01/R03: diagnóstico y gráfica disponible/ausente de fixture. | BLOQUEADA: PNG generado desde historial real, incluidos cero barridos y ausencia de historial. |
| SV-05 / P0 | E07/E09, R01/R03: CSV de transporte de diagnóstico, snapshot y restricciones de nombres. | BLOQUEADA: generador real, filas/residuos/identidades y protección de fórmulas. |
| SV-06 / P0 | E07/E09, R01/R03: selección de plano/ROI, precondiciones y PNG sintético con doble. | BLOQUEADA: composición PNG real y contenido/corte correcto. |

### Arquitectura, integración y aceptación - Jherson coordina; todos verifican

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| AR-01 / P0 | E01, R01/R03: cinco reglas Import Linter y 25 pruebas AST/predicado en la base. | PARCIAL: repetir al integrar APIs y dependencias reales. |
| AR-02 / P0 | E01, R01/R03: `test_regla_detecta_importacion_intencionalmente_prohibida` prueba el predicado con imports prohibidos. | PARCIAL: la prueba del predicado no demuestra inyección/limpieza en copia y fallo del pipeline; ejecutar el caso completo. |
| AR-03 / P0 | E01/E04/E13, R01/R03: enum/configuración SOR único y ausencia de proveedores productivos en la base. | BLOQUEADA: revisión del solver real, selección frontend y ausencia de solver externo. |
| IN-01 / P0 | E02-E10, R01/R03: preparación, fixtures y contratos HTTP con dobles 2D. | BLOQUEADA: FX-01/03 de extremo a extremo con las capas reales. |
| IN-02 / P0 | E02-E11, R01/R03: preparación, fixtures y contratos HTTP con dobles 3D. | BLOQUEADA: FX-02/05, SOR, máscara, malla y exportaciones reales. |
| IN-03 / P0 | E02-E10, R01/R03: rechazos y fallos simulados; contratos y recuperación de cupo. | PARCIAL: entrada inválida y no convergencia reales, dobles solo para fallos aislados justificados. |
| IN-04 / P1 | E04/E06/E07/E09, R01/R03: asociación, snapshots y transporte. | BLOQUEADA: dos omega reales con mismo sistema, independencia de referencia y exportación seleccionada. |
| AC-01 / P0 | E09/E10/E12, R01: fixtures y pruebas de contrato disponibles. | BLOQUEADA: recorrido manual 2D en navegador sobre candidato completo. |
| AC-02 / P0 | E09-E12, R01: fixtures 3D y compatibilidad técnica. | BLOQUEADA: recorrido manual 3D y malla interactiva sobre candidato completo. |
| AC-03 / P1 | E13: investigación y puerta de datos documentadas; sin resultados de aceptación real. | BLOQUEADA: permisos/licencias, geometría, identidad, perfil medido y casos reales. |
| AC-04 / P1 | E01/E13, R01/R04: CI local, registro y PR integrado; R05 reportado. | PARCIAL: manual de usuario, entorno limpio, autorías y revisión/CI del candidato final. |

### Experimentos - Jennifer, Yenderson y Jherson según NM-03 y plan

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| PF-01 / P0 | E10: oráculos FX-01/02 y configuraciones de ensayo; ningún benchmark SOR acreditado. | BLOQUEADA: solver real y seis valores omega, residuo/error y registros. |
| PF-02 / P1 | E08/E10, R01/R03: perfiles admiten tamaños iniciales, excluyen ROI completa 32^3. | PARCIAL: escalamiento real, n/nnz, tiempo y memoria por etapa; no ampliar sin evidencia. |
| PF-03 / P1 | E08/E09, R01/R02/R03: presupuestos, transporte sintético y concurrencia en Control. | PARCIAL: medir bytes efectivos, RSS, tiempo de solicitud y malla/gráfica reales. |
| PF-04 / P1 | E13: puerta de datos y protocolo; sin ejecución real acreditada. | BLOQUEADA: licencia/admisión y solver real, resultados por ROI autorizada. |

## 4. Procedimiento para conservar evidencia individual

Después de consolidar un candidato limpio, identificar su SHA y ejecutar las
pruebas con los lockfiles vigentes. El CI oficial conserva su procedimiento
manual y no se modifica para obtener estos informes locales adicionales.
En Git Bash desde la raíz, con `.venv` activo y la rama ya confirmada:

```bash
set -o pipefail
SHA=$(git rev-parse HEAD)
EVIDENCIA="$HOME/Downloads/NeuroVision_evidencias/$SHA"
mkdir -p "$EVIDENCIA" &&
  test -z "$(git status --porcelain)" &&
  git rev-parse HEAD > "$EVIDENCIA/sha.txt" &&
  python --version > "$EVIDENCIA/python.txt" &&
  node --version > "$EVIDENCIA/node.txt" &&
  python -m pytest -q tests/unit tests/architecture \
    --junitxml="$EVIDENCIA/unitarias.xml" 2>&1 | tee "$EVIDENCIA/unitarias.log"
```

Ejecutar la integración por separado, aun si la suite anterior falla, para
conservar el resultado de ambas. Si hay fallos, corregir por PR y repetir;
no reemplazar resultados fallidos por los de otro SHA.

```bash
python -m pytest -q tests/integration \
  --junitxml="$EVIDENCIA/integracion.xml" 2>&1 | tee "$EVIDENCIA/integracion.log"
(cd capa_1_interfaz && npm test) 2>&1 | tee "$EVIDENCIA/frontend.log"
bash scripts/ci-local.sh todo 2>&1 | tee "$EVIDENCIA/ci-local.log"
```

Los comandos de evidencias complementan los controles de calidad, no los
sustituyen. No incluir estos informes por defecto en Git. Revisar/sanitizar
rutas absolutas, nombres de equipo, datos personales y cualquier detalle
privado antes de compartir. No copiar registros de datos médicos, ni publicar
archivos reales o hashes de casos clínicos. Para CI oficial conservar URL,
actor, inputs, HEAD/base y los seis jobs; si falta algo, registrar la carencia.

## 5. Plantilla de cierre por subcaso

| Campo | Valor que se debe registrar |
|---|---|
| ID del plan / subcaso | ID vigente, requisito, CU y contrato de la matriz; subcaso local explícito. |
| Autor real y fecha | Responsable que ejecutó, con fecha/zona horaria; no atribuir autorías a un tercero. |
| Candidato y entorno | SHA, rama, base/HEAD si PR, versiones efectivas, hardware si medición. |
| Entrada y parámetros | Fixture/versión, ROI, semillas, beta, omega, rtol, atol, máximo, x0; datos autorizados solo fuera del repositorio. |
| Procedimiento | Comando/nodeid exacto, URL de CI o pasos manuales; distinguir doble, oráculo y componente real. |
| Esperado y observado | Tolerancia acordada, resultado real, error o motivo de bloqueo; no rellenar con el oráculo. |
| Estado | APROBADA, FALLIDA, PARCIAL, BLOQUEADA o PENDIENTE; indicar alcance exacto. |
| Evidencia | Log/informe XML/captura sintética o enlace autorizado; referencia a Rxx o nuevo ID. |
| Defecto y revalidación | ID de revisión existente, impacto, corrección y nuevo SHA; no inventar Jira. |

Los PR #3, #6 y #7 conservan sus observaciones R1/R2 de la fotografía de
PL05.2d.1. Un merge o un CI verde de otro candidato no cierra estas
observaciones. Actualizar el registro tras revisión de los SHA efectivos.
Priorizar IN-01 y AC-01, luego IN-02 y AC-02, y mantener IN-03, IN-04 y PF-01 a
PF-04 según su alcance. La [configuración piloto](Anexo_configuracion_piloto.md)
no autoriza casos reales ni garantiza convergencia, latencia o RAM total.

El [protocolo de aceptación](Anexo_protocolo_aceptacion.md) concreta los
recorridos, fallos y puertas que deben producir estas evidencias. Prepararlo
no modifica los estados registrados ni acredita una nueva ejecución.
