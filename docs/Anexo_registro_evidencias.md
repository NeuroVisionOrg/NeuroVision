# PL05.2d.2 - Registro de evidencias de verificación

**Versión:** 1.2, ajustes R2 del PR #12 (29 de noviembre de 2026, hora de Colombia).
**Base de referencia:** merge de PR #11 en `develop`, `e5f5dc7cece697e6afcd0cb524f9eecfe1c037e8`.
**Responsabilidad:** Jherson coordina el registro; cada integrante aporta la evidencia de sus entregas.

Complementa la [matriz de trazabilidad](Anexo_trazabilidad_aceptacion.md) y las
secciones 4, 6, 7 y 9 del [plan de pruebas](plan_pruebas.md). No modifica sus
criterios ni prioridades. Se mantiene el catálogo E01-E13, sin duplicar la ERS.
Los IDs R01-R07 de este registro identifican evidencias, no tareas Jira.

## 1. Evidencias registradas y procedencia

| ID | Fecha / responsable | Candidato y entorno | Procedimiento y resultado observado | Límite de la acreditación |
|---|---|---|---|---|
| R01 | 29-11-2026 / líder | Rama `feat/control-runtime-config` antes del commit, Windows Git Bash, `.venv`, Python 3.13 y Node 22; cambios de 10 archivos (+604/-13), correspondientes al HEAD `d4d4e0a7df8dbcf02250b97fa5bfb4c1f1b0cdbd` de PR #11 | `bash scripts/ci-local.sh todo`: 1087 unitarias/arquitectura, 245 integración, 3 frontend; 1335 total; 5 contratos Import Linter, Ruff, mypy, ESLint, Prettier, TypeScript/Vite y pre-commit aprobados | Salida de terminal aportada por el líder; no incluye informe por nodeid ni SHA impreso durante el CI. Correspondencia con el HEAD por los cambios revisados. No se suma a R02/R03. |
| R02 | 29-11-2026 / líder | Misma rama, incrementos previos al commit | 110 focalizadas de configuración/recursos/arquitectura; 48 focalizadas de compatibilidad (17 nuevas y 31 de fixtures HTTP). CI completo final R01 incorpora las correcciones de Ruff y finales de línea | Las 26 situaciones HTTP usan dobles; las dos pruebas nuevas NIfTI verifican archivos sintéticos y presupuestos, no lector del producto. |
| R03 | 29-11-2026 / revisión técnica asistida | Reconstrucción local de la base con los parches anteriores; siete archivos de pruebas comparados por hash con el merge de #11; Linux, Python 3.13.5 | Reejecución focalizada de los siete archivos de la sección 2: 215 aprobados, cero fallos/errores/omitidos | Solo se verificó identidad de los siete archivos y fuentes documentales seleccionadas; dependencias y resto de la reconstrucción no acreditados como copia byte a byte del commit. No equivale a CI oficial. |
| R04 | 29-11-2026 / verificación remota | [PR #11](https://github.com/NeuroVisionOrg/NeuroVision/pull/11): head `d4d4e0a`, base `0d6055d`, merge `e5f5dc7` | PR cerrado y fusionado; comparación del merge con `develop` idéntica al preparar la matriz | Verificación de integración e identidad, no ejecución de pruebas. `main.py` y APIs especializadas aún sin composición real. |
| R05 | 29-11-2026 / líder; comprobación remota R1 | [CI oficial PR #11, run 46327646727](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727), `develop`, candidato temporal `63cc95c8793177f2db2a92b1769216fc90a8dff1` | Seis jobs `success`; logs: 1087 unitarias/arquitectura, 245 integración, 3 frontend; 1335 total y cinco contratos Import Linter conservados. Identidades y procedencia detalladas abajo. | No sumar R01/R02/R03/R05; R05 es otra ejecución del candidato de #11, no el CI del #12 ni aceptación productiva. |
| R06 | 29-11-2026 / líder | Rama `docs/acceptance-traceability`, antes del primer commit de #12; cuatro archivos documentales (+640/-0), correspondientes a `b686e846b0491ef14f3ff6b75bbbb8bdb590f41a` | Salida de terminal de `bash scripts/ci-local.sh todo`: 1087 unitarias/arquitectura, 245 integración, 3 frontend; cinco contratos y todos los controles aprobados. | Reporte local aportado en conversación; no incluye XML por nodeid ni SHA impreso durante el CI. No corresponde al HEAD posterior a R1 ni sustituye el CI oficial de #12. |
| R07 | 29-11-2026 / líder | Rama `docs/acceptance-traceability`, corrección R1 de tres anexos (+274/-45), correspondiente a `05bffc24e0bc16d65cf2d632b11b616fddce356d` | CI local todo: 1087 unitarias/arquitectura, 245 integración, 3 frontend; cinco contratos y controles aprobados. Commit y push posteriores verificados. | Salidas de terminal aportadas por el líder; SHA asociado por los cambios y commit, no impreso durante el CI. No sumar a R06 ni atribuir al candidato posterior a R2. |

La salida R01 incluye 51 advertencias en Python unitarias/arquitectura y una en
integración, asociadas a Starlette y scikit-image; no se ocultan ni justifican
un cambio de lockfile en este incremento. El hook de rama protegida se omitió
por el procedimiento local existente. El resto de hooks terminó aprobado.
Los CI históricos de otras bases permanecen en sus documentos originales.

### R05: identidad del CI oficial recuperado

La revisión R1 aportó el enlace de ejecución; se reconsultaron directamente
los seis jobs y los logs de validación, Python, integración, frontend y
resumen. La validación y comprobación del candidato se ejecutaron el 29 de
noviembre hacia las 19:14, hora de Colombia (30 de noviembre 00:14 UTC).

| Dato | Evidencia |
|---|---|
| Evento / modalidad | `workflow_dispatch`, `pruebas=todo`, según la auditoría aportada y coherente con el workflow exclusivamente manual y los seis jobs ejecutados. |
| Actor, disparador y ref | `jhersonsanchez905-art` (actor y triggering actor), `refs/heads/develop` en log de autorización. |
| PR y SHA de revisión | #11, `d4d4e0a7df8dbcf02250b97fa5bfb4c1f1b0cdbd`. |
| Base evaluada | `0d6055da15ef6e4908a6a5e469e297a10f516325`. |
| Candidato temporal | `63cc95c8793177f2db2a92b1769216fc90a8dff1`; checkout de `refs/pull/11/merge` y validación de padres en los logs. |
| Merge definitivo (R04) | `e5f5dc7cece697e6afcd0cb524f9eecfe1c037e8`; no es el SHA temporal. |
| [Autorizar y comprobar PR](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727/job/141550035019) | success |
| [Python, contratos y arquitectura](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727/job/141550063986) | success; 1087 aprobadas, 51 advertencias; cinco contratos respetados. |
| [Integración HTTP y contratos](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727/job/141550064038) | success; 245 aprobadas, una advertencia. |
| [TypeScript, lint, Vitest y build](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727/job/141550063947) | success; 3 aprobadas. |
| [Verificaciones de archivos y commits](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727/job/141550064011) | success |
| [Resultado de validación completa](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727/job/141550292931) | success; log confirma los cinco jobs precedentes. |

La auditoría aportada informa que candidato temporal y merge definitivo
comparten el árbol `630ca78e75b135edc294077fe3279086eade52e0`. Se conserva
como dato de esa auditoría: la reconsulta de commits mediante el conector no
expuso sus árboles, por lo que no se verificó de nuevo ese hash. Para una
comprobación independiente, si ambos objetos están disponibles, consultar
`git show -s --format=%T <sha>` para cada commit. No inferir identidad de
árboles a partir de recuentos. Guardar el enlace y logs autorizados fuera de
Git; esta evidencia no acredita el candidato corregido del PR #12.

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

Identidades de los blobs en la base `e5f5dc7` (reconsultadas para R1):

| Archivo | Git blob SHA-1 |
|---|---|
| `tests/architecture/test_dependencias.py` | `77ebad198c4b859172da941d6356fa0384f159f7` |
| `tests/unit/test_preparacion_segmentacion.py` | `404b809784e92632b3b775ee496c833f91f87cd0` |
| `tests/unit/test_previsualizacion_control.py` | `49b038e1c53a101e96cb7b212d16494dd966aaa4` |
| `tests/unit/test_reconstruccion.py` | `9d5aa19e3933d8bf37f3626c1cdaab67acb085a7` |
| `tests/unit/test_solver_config.py` | `29e3ed2ac4e13a9a5831e8316ad3c9173e58e5b7` |
| `tests/unit/test_perfil_piloto_fixtures.py` | `6956ceeafa2b14ed7dadbcd7562aff860126db1f` |
| `tests/integration/test_perfil_piloto_http.py` | `e26c40cd54c91c5de98ee1c60b75e915fe061d5f` |

En R2 se recuperó el XML original de R03 (timestamp UTC
`2026-11-30T00:47:54.707695+00:00`): 215 casos, cero errores, fallos y
omisiones, con recuentos por archivo iguales a la tabla. Se entrega al líder
una copia sanitizada `NeuroVision_R03_215_pruebas_sanitizado.xml` para conservar fuera de Git.
Solo se retiró el atributo `hostname` y se reserializó el XML; se preservaron
los nombres de casos, timestamp, tiempos y resultados. SHA-256 de esa copia:
`2ae7a5c70d57e4780ee6fdc120a0b110cd57278e27fcd314cec2d597738226a1`.
No se ha recuperado el log de terminal original. Esta evidencia conserva las
limitaciones de R03: no acredita la identidad byte a byte del resto de la
reconstrucción ni el entorno completo del lockfile.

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
archivo y caso para el alcance de la sección 2. Cuando una fila cita R01/R03
juntos, R03 solo respalda los subcasos de esos siete archivos; los restantes
tests corresponden a R01, no a una reejecución focalizada. Las referencias
E01-E13 indican rutas y naturaleza de las pruebas; no implican que cada
criterio haya sido aprobado.

### Interfaz - Johan

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| UI-01 / P0 | E02/E10, R01/R03: vista y forma transportadas por Control con fixtures. | BLOQUEADA: carga, visor, navegación de cortes y errores reales. |
| UI-02 / P0 | E03/E10/E12: R01 incluye dos pruebas TS de coordenadas; R03 solo comprobaciones Python de preparación y transporte de oráculos FX-03/04. Ninguna ejecuta la interacción del visor. | PARCIAL: zoom/pan, inversa, selección y cambio de corte en navegador. |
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
| CT-10 / P0 | E01/E08/E13: no-store en preview, errores públicos y cierre en R01/R03; controles de secretos en R01/R05, no en R03. | PARCIAL: revisar logs, temporales, datos de sesión y nombres con operaciones y datos autorizados. |

### Traducción de Datos - Yenderson

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| TR-01 / P0 | E02/E10: R01 incluye contratos y fixtures de entrada; R03 comprueba preparación y transporte de PNG y oráculos 3D, no decodificación JPEG ni admisión real. | BLOQUEADA: decodificación escalar, integridad, profundidad, rechazo de APNG y demás rechazos tipados. |
| TR-02 / P0 | E10/E11, R01/R02: NiBabel y paquetes NIfTI; afines, escala y negativos como fixtures. | PARCIAL: lector real `.nii/.nii.gz`, límites antes de expandir y todas las admisiones/rechazos. |
| TR-03 / P0 | E03/E10/E11, R01/R03: oráculo FX-04 y geometría; compatibilidad de permutación/inversión. | PARCIAL: aplicar orientación, escala, afín y cortes en Traducción real. |
| TR-04 / P0 | E03/E10, R01/R03: contexto/registro de normalización y oráculo FX-04. | BLOQUEADA: min-max de ROI completa, constante y vista independiente en datos reales. |
| TR-05 / P0 | E10, R01: pesos y subdesbordamiento previstos en oráculos. | BLOQUEADA: grafo real 4/6, simetría y pesos válidos; no regularizar. |
| TR-06 / P0 | E04/E10, R01/R03: CSR, digest, soluciones analíticas FX-01/02 como oráculos. | BLOQUEADA: construir A,b reales, partición/orden y SPD efectiva demostrable. |
| TR-07 / P0 | E03/E04/E10, R01/R03: selección, partición y fallos contractuales; fixture desconectado. | BLOQUEADA: validar anclaje y sistema almacenado antes de SOR. |
| TR-08 / P0 | E03/E05/E10, R01/R03: validación de reconstrucción creada, orden C, semillas y máscara sintética. | BLOQUEADA: reconstruir desde solución SOR real, contorno solo 2D, frontera y fallos de dominio. |
| TR-09 / P1 | E06/E10/E13, R01: asociación y oráculos de referencia. | BLOQUEADA: alineación/etiquetas real, prueba de independencia y admisión de casos autorizados. |

### Métodos Numéricos - Jennifer

| Caso / prioridad | Evidencia y resultado disponible | Estado del caso / cierre necesario |
|---|---|---|
| MT-01 / P0 | E04/E10, R01/R03: contrato LinearSystem y oráculos analíticos. | BLOQUEADA: ejecutar el mismo resolver_sor real sobre FX-01/02. |
| MT-02 / P0 | E04/E10, R01: valor esperado de un barrido en el plan; no se observó un barrido productivo. | BLOQUEADA: comprobar orden, actualización y residuo con x0 cero y no cero. |
| MT-03 / P0 | E04: R01 incluye `test_solver_config.py` y `test_sistema.py`; R03 reejecuta solo el primero para precondiciones del solver. | PARCIAL: comprobar rechazo en entrada efectiva de SOR sin comenzar barridos. |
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
| AR-01 / P0 | E01: cinco reglas Import Linter en R01/R05; R03 reejecuta 25 pruebas AST/predicado, no Import Linter. | PARCIAL: repetir al integrar APIs y dependencias reales. |
| AR-02 / P0 | E01, R01/R03: `test_regla_detecta_importacion_intencionalmente_prohibida` prueba el predicado con imports prohibidos. | PARCIAL: la prueba del predicado no demuestra inyección/limpieza en copia y fallo del pipeline; ejecutar el caso completo. |
| AR-03 / P0 | E01/E04/E13, R01/R03: enum/configuración SOR único y ausencia de proveedores productivos en la base. | BLOQUEADA: revisión del solver real, selección frontend y ausencia de solver externo. |
| IN-01 / P0 | E02-E10, R01/R03: preparación, fixtures y contratos HTTP con dobles 2D. | BLOQUEADA: FX-01/03 de extremo a extremo con las capas reales. |
| IN-02 / P0 | E02-E11, R01/R03: preparación, fixtures y contratos HTTP con dobles 3D. | BLOQUEADA: FX-02/05 y FX-04 con ROI desplazada, SOR, máscara, malla y exportaciones reales. |
| IN-03 / P0 | E02-E10, R01/R03: rechazos y fallos simulados; contratos y recuperación de cupo. | PARCIAL: entrada inválida y no convergencia reales, dobles solo para fallos aislados justificados. |
| IN-04 / P1 | E04/E06/E07/E09, R01/R03: asociación, snapshots y transporte. | BLOQUEADA: dos omega reales con mismo sistema, independencia de referencia y exportación seleccionada. |
| AC-01 / P0 | E09/E10/E12, R01: fixtures y pruebas de contrato disponibles. | BLOQUEADA: recorrido manual 2D en navegador sobre candidato completo. |
| AC-02 / P0 | E09-E12, R01: fixtures 3D y compatibilidad técnica. | BLOQUEADA: recorrido manual 3D y malla interactiva sobre candidato completo. |
| AC-03 / P1 | E13: investigación y puerta de datos documentadas; sin resultados de aceptación real. | BLOQUEADA: permisos/licencias, geometría, identidad, perfil medido y casos reales. |
| AC-04 / P1 | E01/E13: CI local R01/R06/R07, merge R04 y CI oficial de #11 R05 reconsultado; falta CI oficial del #12 definitivo. | PARCIAL: manual de usuario, entorno limpio, autorías y revisión/CI del candidato final. |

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
En Git Bash, con `.venv` activo, sustituir `SHA_ESPERADO` por los 40 caracteres
del candidato revisado. Ejecutar el bloque completo como una sola operación;
no reutilizar una carpeta de una ejecución anterior. `PADRE` debe estar fuera
del árbol Git (usar otra ruta privada externa si Downloads está dentro).

```bash
(
  # Subshell: conservar opciones y directorio de la terminal que lo invoca.
  set +e
  set -uo pipefail
  SHA_ESPERADO="REEMPLAZAR_POR_SHA_COMPLETO_REVISADO"
  SHA=$(git rev-parse --verify HEAD) || exit 1
  [[ "$SHA_ESPERADO" =~ ^[0-9a-f]{40}$ && "$SHA" == "$SHA_ESPERADO" ]] || {
    printf 'ERROR: SHA distinto del candidato revisado\n' >&2
    exit 1
  }
  RAIZ=$(git rev-parse --show-toplevel) || exit 1
  cd "$RAIZ" || exit 1
  ESTADO=$(git status --porcelain --untracked-files=all) || exit 1
  [[ -z "$ESTADO" ]] || { printf 'ERROR: arbol no limpio\n' >&2; exit 1; }

  PADRE="$HOME/Downloads/NeuroVision_evidencias/$SHA"
  mkdir -p "$PADRE" || exit 1
  UTC=$(date -u +%Y%m%dT%H%M%SZ) || exit 1
  EVIDENCIA=$(mktemp -d "$PADRE/$UTC-XXXXXXXX") || exit 1
  printf 'Evidencia: %s\n' "$EVIDENCIA"
  printf '%s\n' "$SHA" > "$EVIDENCIA/sha.txt" || exit 1
  printf '%s\n' "$UTC" > "$EVIDENCIA/inicio_utc.txt" || exit 1
  git rev-parse --abbrev-ref HEAD > "$EVIDENCIA/rama.txt" || exit 1
  git status --porcelain --untracked-files=all > "$EVIDENCIA/estado_inicial.txt" || exit 1
  [[ ! -s "$EVIDENCIA/estado_inicial.txt" ]] || exit 1
  python --version > "$EVIDENCIA/python.txt" 2>&1 || exit 1
  node --version > "$EVIDENCIA/node.txt" 2>&1 || exit 1
  printf 'suite\tcodigo_comando\tcodigo_tee\n' > "$EVIDENCIA/estados.tsv" || exit 1
  GLOBAL=0

  ejecutar() {
    local nombre="$1"
    shift
    local -a codigos
    "$@" 2>&1 | tee "$EVIDENCIA/$nombre.log"
    codigos=("${PIPESTATUS[@]}")
    printf '%s\t%s\t%s\n' "$nombre" "${codigos[0]}" "${codigos[1]}" \
      >> "$EVIDENCIA/estados.tsv" || exit 1
    if (( codigos[0] != 0 || codigos[1] != 0 )); then
      GLOBAL=1
    fi
    return 0
  }
  frontend() (cd capa_1_interfaz && npm test)
  ejecutar unitarias python -m pytest -q tests/unit tests/architecture \
    --junitxml="$EVIDENCIA/unitarias.xml"
  ejecutar integracion python -m pytest -q tests/integration \
    --junitxml="$EVIDENCIA/integracion.xml"
  ejecutar frontend frontend
  ejecutar ci-local bash scripts/ci-local.sh todo

  # No atribuir una ejecucion a un SHA si algun control modifico el arbol.
  SHA_FINAL=$(git rev-parse --verify HEAD) || exit 1
  printf '%s\n' "$SHA_FINAL" > "$EVIDENCIA/sha_final.txt" || exit 1
  git status --porcelain --untracked-files=all > "$EVIDENCIA/estado_final.txt" || exit 1
  if [[ "$SHA_FINAL" != "$SHA" || -s "$EVIDENCIA/estado_final.txt" ]]; then
    printf 'ERROR: candidato modificado durante la ejecucion\n' >&2
    GLOBAL=1
  fi
  if [[ ! -s "$EVIDENCIA/unitarias.xml" || ! -s "$EVIDENCIA/integracion.xml" ]]; then
    printf 'ERROR: falta XML de evidencia\n' >&2
    GLOBAL=1
  fi
  printf '%s\n' "$GLOBAL" > "$EVIDENCIA/resultado_global.txt" || exit 1
  printf 'Resultado global: %s; evidencia: %s\n' "$GLOBAL" "$EVIDENCIA"
  exit "$GLOBAL"
)
```

`mktemp -d` crea un directorio nuevo de manera exclusiva incluso si se repite
el SHA en el mismo segundo. `estados.tsv` distingue el código del comando y
el de `tee`: ambos deben ser cero. Las cuatro suites se intentan aunque falle
una (salvo fallo de infraestructura que impida guardar el registro). No
convertir un error en éxito con `|| true`. El resultado global es 0 solo con
los cuatro registros correctos, los dos XML presentes y el candidato todavía
limpio y con el mismo SHA; 1 indica fallo. Un directorio sin resultado global
completo (por ejemplo, interrupción o fallo de escritura) es evidencia
incompleta, nunca aprobación. Si pre-commit modifica archivos, conservar el
fallo, corregir, confirmar un nuevo SHA cuando proceda y repetir en otra
carpeta. Examinar los XML por caso, incluidas omisiones, y los logs; un código
cero no prueba por sí solo los criterios de aceptación. No sumar la ejecución
de pytest individual a las suites repetidas por `ci-local.sh todo`.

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

## Evidencia de composición real — 8 de diciembre de 2026

Base: `4cdc9b168fcf7503358a9dc26293f01f908964e7`.

### Integración de capas especializadas

- PR #19 de Servicios y PR #15 de Métodos Numéricos integrados.
- Auditoría R3 del solver: 192 pruebas focalizadas y 10 comprobaciones
  independientes aprobadas.
- Candidato del PR #15: 1740 pruebas automatizadas y cuatro escenarios
  sintéticos de backend real aprobados.

### Composición del punto de entrada ASGI

- Composición de main.py: 29 pruebas focalizadas aprobadas.
- Import Linter: cinco contratos conservados.
- mypy: 73 archivos fuente sin errores.
- Arranque local de Uvicorn y publicación de OpenAPI comprobados.
- Nuevas pruebas permanentes en `test_composicion_piloto.py`.

### Verificación mediante conexión HTTP real

Servidor local: `127.0.0.1:8000`.

| Comprobación | Resultado |
|---|---|
| Health HTTP | 200 OK |
| Cache-Control | no-store |
| Segmentación 2D | CONVERGED |
| Barridos SOR 2D | 18 |
| Residuo final 2D | 2.9103830456733704e-11 |
| Segmentación 3D | CONVERGED |
| Barridos SOR 3D | 1 |
| Residuo final 3D | 0.0 |
| Máscaras sintéticas esperadas | Coincidencia exacta |
| Gráficas | Aprobadas |
| Malla parcial 3D | Aprobada |
| Exportación CSV | Aprobada en ambos modos |
| Exportación PNG | Aprobada en ambos modos |
| Evaluación de referencias | Deshabilitada, HTTP 404 esperado |

La prueba se ejecutó mediante HTTPX contra Uvicorn, sin sustituir
Traducción, Métodos Numéricos ni Servicios por dobles.

La evidencia acredita el flujo sintético de segmentación y exportación
en ambos modos. No acredita evaluación con referencias reales,
integración de Interfaz, calidad clínica ni rendimiento a gran escala.

El CI oficial de esta nueva composición permanece pendiente.

## Auditoria de aceptacion del backend A1-A6 (8 de diciembre de 2026)

Responsable de ejecucion: Jherson, lider de Control.
Candidato evaluado: `525f3d1396c98ad54017d7c51bccbbf61d0c0bd1`.
Worktree de auditoria independiente, inicialmente en HEAD separado.

La composicion del PR #23 fue integrada en develop. El
[CI oficial 48138155801](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/48138155801)
termino con seis jobs exitosos. Su base fue `4cdc9b168fcf7503358a9dc26293f01f908964e7`
y su HEAD `6d88e1a9800efd710ce9cd70c1d1abf162fbe818`.
Esto actualiza la situacion historica de CI pendiente indicada arriba.

### Resultados funcionales y numericos

| Evidencia | Resultado observado |
|---|---|
| A1 | 56 pruebas focalizadas y siete recorridos aprobados |
| A2 | Seis sistemas verificados frente a Laplaciano independiente |
| A3 | Seis casos, cuatro mallas, once PNG exactos y cuatro rechazos de corte |
| A4 | 545 pruebas focalizadas y 48 comprobaciones adicionales aprobadas |
| A5 | Ocho sistemas, 48 configuraciones y 192 ejecuciones |
| A6 | 24 recorridos HTTP reales, 24 PNG y 20 CSV exitosos; cuatro CSV rechazados |

A2 verifico A, b, indices de semillas/incognitas, ausencia de mutacion
del sistema, residuo verdadero y reconstruccion. SciPy spsolve se utilizo
solo como referencia de auditoria. Los casos analiticos FX-01 y FX-02
cumplieron el error absoluto maximo de 1e-6. No hubo discrepancias de
mascara frente a la referencia numerica en los seis casos.

FX-05-16 alcanzo 2743 incognitas y 18019 elementos no nulos en CSR.
En A2 convergio con omega 1.2 en 1222 barridos.

A3 comprobo transformaciones RAS+, origen de ROI y superposicion
independiente. Las cuatro mallas tuvieron distancia observada de
0 mm desde los cruces esperados a sus vertices. Las mallas parciales
FX-02/04 conservaron sus aberturas de frontera.

A4 comprobo rechazos tipados, ausencia de llamadas indebidas a SOR,
no convergencia real, CSV diagnostico y recuperacion 2D/3D.
Las suites focalizadas no se suman al total del CI.

A1-A4 se sustentan en las salidas de terminal aportadas por el lider.
No se dispone aqui de XML por caso ni de scripts de auditoria versionados.

### A5: experimento de omega

Windows 11, Python 3.13.17, cuatro procesadores logicos y 8416186368
bytes de RAM fisica reportada. Se conservaron las dependencias bloqueadas.

Configuracion: x0 cero, rtol=1e-6, atol=1e-10, maximo=2000.
Un calentamiento y tres mediciones por configuracion.

De las 144 ejecuciones medidas, 114 convergieron y 30 alcanzaron
MAX_ITERATIONS. No se registraron anomalias ni discrepancias de
mascara en las reconstrucciones comparadas.

Barridos medianos por configuracion (NC: no converge en 2000 barridos):

| Sistema | 0.8 | 1.0 | 1.2 | 1.5 | 1.8 | 1.9 |
|---|---:|---:|---:|---:|---:|---:|
| FX-01 | 19 | 11 | 10 | 21 | 62 | 131 |
| FX-02 | 32 | 20 | 10 | 22 | 63 | 137 |
| FX-03 | NC | NC | NC | NC | 1935 | 917 |
| FX-04 | 798 | 532 | 354 | 174 | 65 | 135 |
| PF-02-32 | NC | 1970 | 1313 | 656 | 206 | 136 |
| PF-02-64 | NC | NC | NC | NC | 786 | 351 |
| FX-05-8 | 475 | 316 | 210 | 100 | 64 | 135 |
| FX-05-16 | NC | 1833 | 1222 | 611 | 190 | 135 |

Omega 1.8 y 1.9 convergieron en los ocho sistemas. Se propone 1.9
como candidato de ensayo y 1.8 como alternativa, sin cambiar defaults.
No se acredita un omega universalmente optimo.

La serie de escalamiento utiliza fantomas con semillas de frontera
y semilla central. Es distinta de la serie de gradiente con beta cero
propuesta en PF-02, que permanece pendiente de ejecucion.

### A6: rendimiento y transporte HTTP real

Un proceso Uvicorn por fixture, un calentamiento y tres mediciones.
Cliente HTTPX en loopback. Medicion nativa de WorkingSetSize y
PeakWorkingSetSize mediante GetProcessMemoryInfo en Windows.

| Fixture | Omega | Barridos | Mediana HTTP (s) | Pico RSS (MiB) | CSV |
|---|---:|---:|---:|---:|---|
| FX-03 | 1.9 | 917 | 2.483504 | 123.191 | OK |
| FX-04 | 1.8 | 65 | 0.280442 | 119.969 | OK |
| PF-02-32 | 1.9 | 136 | 1.030360 | 122.598 | OK |
| PF-02-64 | 1.9 | 351 | 4.457361 | 131.375 | OK |
| FX-05-8 | 1.9 | 135 | 0.341463 | 126.777 | OK |
| FX-05-16 | 1.9 | 135 | 1.956898 | 133.199 | PAYLOAD_LIMIT |

El pico acumulado maximo de los recorridos secuenciales fue
133.19921875 MiB. No equivale a pico por solicitud ni a una cota
general de memoria del producto.

Concurrencia FX-03: HTTP 200 y 503 RESOURCE_BUSY.
La solicitud valida posterior convergio.

El CSV de PF-02-64 llego a 4142526 bytes, cerca del limite.
FX-05-16 devolvio HTTP 413 PAYLOAD_LIMIT en cuatro repeticiones.
El PNG del mismo snapshot siguio disponible.

### SV-AUD-01: limitacion de exportacion CSV

Estado: confirmado, correccion pendiente.

- FX-05-16, omega 1.9, 135 barridos y 136 residuos.
- 1353 semillas repetidas en cada fila.
- Presupuesto HTTP: 4194304 bytes.
- CSV original completo medido fuera de HTTP: 9692943 bytes.
- Simulacion compacta: 150333 bytes.
- Reduccion: 98.44904689937823 %.
- Primera fila y demas campos preservados; las semillas no se
  repiten a partir de la segunda fila.
- La simulacion no modifica el exportador productivo ni su contrato.

C-05 permite rechazar salidas sobre presupuesto. El rechazo es
correcto, pero la limitacion reduce la utilidad de RF-14 en casos
admitidos por el piloto. Se propone corregir la redundancia en
Servicios, sin ampliar el perfil.

### Limites de la aceptacion

La evidencia corresponde a casos sinteticos y al SHA indicado.
No acredita AC-01/02 del navegador, evaluacion real de referencias,
IN-04 completo, AC-03, PF-04 ni precision clinica.

PF-03 de backend tiene evidencia parcial. Quedan pendientes navegador,
coste aislado del preflight multipart y revalidacion tras SV-AUD-01.
Los datos reales requieren la puerta de admision y autorizacion.

Los informes brutos A5/A6/SV-AUD-01 se conservan fuera de Git.
No se incorporan archivos medicos, rutas privadas ni capturas de
pacientes.

### Inventario de integridad de evidencias sinteticas

Las siguientes huellas SHA-256 identifican los archivos
sinteticos seleccionados, conservados fuera del repositorio.
Permiten comprobar su identidad de contenido, no su autenticidad
criptografica ni una nueva ejecucion independiente.

| Directorio de evidencia | Archivo | SHA-256 |
|---|---|---|
| `A5-20261208T195206252685Z` | `entorno.jsonl` | `48fae0ffa898f30083770834481c9990b2d7cc9835d1d507c01442d0324fb7c2` |
| `A5-20261208T195206252685Z` | `sistemas.jsonl` | `f878a76625ad768245f64f2fc4e8a8b5e687fecf34e27319b24cf6a6e4d9ac33` |
| `A5-20261208T195206252685Z` | `ejecuciones.jsonl` | `cd583400ea89c94ff56147005c1fdba5e5a87f505c88b8d4b5c81ea3ba8e2fc4` |
| `A5-20261208T195206252685Z` | `resumen.csv` | `2a2fe6f444e27ad1a5d72c5cc2d7cfd1d478d5ec3bff68657a0cc72eb312b7fc` |
| `A6-20261208T200651238259Z` | `ejecuciones.jsonl` | `7f63d7173971b110529ce07ff73d122ba4ed40ee6ad5ebd026faaad47b261985` |
| `A6-20261208T200651238259Z` | `resumen.jsonl` | `fd2c4de5385303ab19fe2a956faad7118e5349a2a4c1ef64e0668195495934b5` |
| `A6-20261208T200651238259Z` | `concurrencia.jsonl` | `47d57147a0d4da78b4f29ade30be8d559b2bb1df1945a04c068bea0d38f34ab8` |
| `SV-AUD-01-20261208T201712755628Z` | `informe.json` | `131572f03a649f89235e6fc5ba6b7f730ca5b84a1e168df2586d2300c8927a0a` |
| `SV-AUD-01-20261208T201712755628Z` | `original.csv` | `1db9510dcd9b9eabfbff84b6f3078f597da986b3bcf0ef9a41e9e45e57338955` |
| `SV-AUD-01-20261208T201712755628Z` | `simulacion-compacta.csv` | `53b64cc2272bc4d72457e7ae599278151aa1cb5f3c9c44d579fdc6407df724dc` |

## Seguimiento experimental posterior al PR #24

Base de IN-04 y PF-02: `4e6f72dd53866c4090ef2d09e32bb45733415257`.

### IN-04: comparacion y exportacion

Doce ejecuciones reales convergentes en FX-03 y FX-04.
Se verificaron cambios aislados de omega, cambios multiples,
identidades de sistemas, ejecuciones distintas y cambios de
beta, ROI y etiquetas.

CSV y PNG de ejecuciones anteriores permanecieron recuperables.
Se verificaron rechazo de original discordante y recuperacion
tras fallo controlado del exportador CSV, sin repetir SOR.

Las regresiones de composicion real conservan estas verificaciones
en el CI. El fallo de Servicios se provoca mediante un doble acotado.
La evaluacion de referencias y la seleccion desde Interfaz permanecen
pendientes; IN-04 no esta cerrado en su totalidad.

### PF-02 y PF-02B: escalamiento con gradiente

ROI completa, dos semillas opuestas, beta=0, x0 cero,
rtol=1e-6, atol=1e-10 y maximo de 2000 barridos.
Una ejecucion de calentamiento y tres mediciones por configuracion.

| Sistema | Incognitas | NNZ | Omega 1.2 | Omega 1.8 | Omega 1.9 |
|---|---:|---:|---:|---:|---:|
| GRAD-2D-32 | 1022 | 4982 | NC | 1958 | 945 |
| GRAD-2D-64 | 4094 | 20214 | NC | NC | NC |
| GRAD-3D-8 | 510 | 3186 | NC | 476 | 180 |
| GRAD-3D-16 | 4094 | 27122 | NC | NC | NC |

NC: MAX_ITERATIONS. Total: 48 ejecuciones, 12 calentamientos
y 36 mediciones; 12 mediciones convergentes y 24 no convergentes.

Se verifico identidad de sistemas y entradas entre valores de omega.
Pico RSS observado: 100.41015625 MiB en procesos directos.
No se garantiza convergencia de toda ROI admitida.
No se cambia el omega predeterminado ni los limites vigentes.
La serie 32^3 no se ejecuta por exceder el perfil actual.

### AUD-01: coste de integridad multipart

Comparacion historica entre `eb651aee4bbea6b686a76015e41f9ac845d40a64`
y `9dd0af867fe7d8fb57ac91d5ad51da20d31015a0`.

TestClient, doble de Traduccion identico, mismas cargas,
presupuestos y dependencias. 24 solicitudes validas completadas,
incluidos seis calentamientos, con respuestas identicas.

| Cuerpo (bytes) | Base (ms) | Corregido (ms) | Preflight (ms) | Pico RSS corregido (MiB) |
|---:|---:|---:|---:|---:|
| 1262 | 4.1701 | 4.1220 | 0.1061 | 86.09375 |
| 3145930 | 15.4225 | 19.7584 | 1.8838 | 107.40625 |
| 5242880 | 25.5928 | 20.3698 | 1.8674 | 114.3828125 |

El cierre malformado paso de HTTP 200 y dos llamadas a Traduccion
a HTTP 400 y cero llamadas. Se verifico recuperacion posterior.

Las diferencias de tiempo total no demuestran una aceleracion
causal. La memoria incluye cliente y aplicacion en un mismo
proceso. La carga maxima incluye epilogo sintetico.
No se obtienen conclusiones firmes de CPU debido a su resolucion.

Se completa el seguimiento experimental historico del preflight.
PF-03 integral, navegador y revalidacion tras SV-AUD-01
permanecen pendientes.

### Inventario de nuevas evidencias sinteticas

| Directorio | Archivo | SHA-256 |
|---|---|---|
| `IN04-20261208T210535540437Z` | `resultados.json` | `2f5437b50d7598b55caccf975b48f2350657c10ac7ec0fac7f6b2e8df710d480` |
| `PF02-gradiente-20261208T211001Z` | `experimento.py` | `727cf106cddfcaa4822f384510c293c503774bc847d7df1f5301027c13952907` |
| `PF02-gradiente-20261208T211001Z` | `manifiestos.jsonl` | `e3c6b57cdd66f0d2447c235af50921793993541fc23fa532bcb3cf88dc3ef67a` |
| `PF02-gradiente-20261208T211001Z` | `ejecuciones.jsonl` | `c175b11983507e2a50f92616269f86c7b38a9af73f44c5859481642ca929a5a9` |
| `PF02B-20261208T211405984261Z` | `comparacion.json` | `0776434a0bae6ee6bb83a89dd16d7df1bc354eb7d6001464279dfe8847db6c30` |
| `PF02B-20261208T211405984261Z/omega-1.8` | `ejecuciones.jsonl` | `1f5788e09d1e2ab37c342fa75019c758dd8ee27f70c0ade169ce007be52536e8` |
| `PF02B-20261208T211405984261Z/omega-1.9` | `ejecuciones.jsonl` | `08fc1eb9c2e39afda93b21ca7a91a028cb2a6ecd1b533802b177c358bc8b249c` |
| `AUD01-rendimiento-20261208T212234Z` | `benchmark.py` | `1fe9ec98c6d28c3e6a1dc410aed4d8e9797440dc1da52ae37fb2491c19146b0a` |
| `AUD01-rendimiento-20261208T212234Z` | `manifiestos.jsonl` | `4253926a30cfec3da7af1672521268497d4f8dd42652fe7dc000cb673a709ff3` |
| `AUD01-rendimiento-20261208T212234Z` | `ejecuciones.jsonl` | `dfa2689d20214460fbad23baf0afc246c32937762f0abea4b2c27653578b93b5` |
| `AUD01-rendimiento-20261208T212234Z` | `rechazos.jsonl` | `1eed322a7b20c3f3df3fac024f533fa149473fda58cdaf295daf8d99fad32976` |
| `AUD01-rendimiento-20261208T212234Z` | `resumen.jsonl` | `26bea611a0ac0957d2dd598053b1626fdfd20707c7a32bde3f2973d5c26683df` |

## Cierre de Interfaz R2.1-R2.4 (8 de diciembre de 2026)

- PR #14 integrado en `develop` por merge commit `0ad5a01` (18:58:57 COT).
- HEAD validado `370e71a`; base `448ef98`; arbol `8ad7259`.
- [CI oficial #48191425300](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/48191425300):
  `workflow_dispatch` desde `develop`, `todo`, seis jobs exitosos.
- Validacion local R2.4: 1341 pruebas unitarias/arquitectura, 401 de integracion
  y 53 de Interfaz (1795 en total); cinco contratos arquitectonicos conservados.
- PR #3 cerrado sin merge por sustitucion. Se preserva su historial.
- Aceptacion sintetica desde navegador contra backend real: carga, seleccion,
  ejecucion, comparacion, navegacion, mascara, malla, exportaciones y recuperacion.
- R2.4: parametros beta/omega explicitos, rechazo de modalidad incompatible,
  exterior de ROI no evaluado y correccion de deshacer semillas.
- Evento simulado de perdida del contexto WebGL: conserva la mascara, el historial,
  el diagnostico y las exportaciones; recupera superficie sin repetir SOR.
- Evaluacion deshabilitada en la aplicacion publicada hasta disponer del proveedor
  real de referencias. No se acredita admision de datos medicos ni precision clinica.

La aceptacion focalizada no sustituye la matriz completa AC-01 a AC-04 e IN-04.
Las advertencias de dependencias y tamano del bundle permanecen como seguimiento.

### EV-C01: alcance de la prueba de composicion propuesta

`tests/integration/test_evaluacion_composicion.py` compone los proveedores reales
para lectura del original, previsualizacion, segmentacion, SOR, metricas y
exportaciones. Solo la preparacion de referencias es un doble acotado a la prueba,
con mascaras locales de oraculo independientes de la salida de SOR.

Se comprueban en 2D y 3D dos referencias, identidad de la ejecucion, rechazos,
recuperacion, exportaciones con metricas, y ausencia de una segunda llamada a SOR.
El doble no acredita lectura, alineacion, etiquetas ni licencia de referencias.
No se activa `/evaluar` en `main.py`; la evaluacion con el proveedor real y su
aceptacion en navegador siguen pendientes. No se modifican los presupuestos.

## Actualización del 10 de diciembre de 2026

Consultar [resultados experimentales](Anexo_resultados_experimentales.md)
para los tres experimentos reales y las cuatro demostraciones ampliadas.

PR #35: head f23f0c1ee0ba8e048584d89f738b146c5069400c.
Merge 74c76b41569139357c1cbb6913660edc2b169102.
CI oficial: https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/48583773771
Seis jobs exitosos, workflow_dispatch desde develop.

CI local reportado: 1416 pruebas unitarias/arquitectura,
423 de integración y 91 de Interfaz: 1930 en total.
No consta revisión formal independiente en el PR #35.

Se conservan los registros históricos y las evidencias negativas.
La aceptación final del candidato de entrega no se infiere de estos totales.
