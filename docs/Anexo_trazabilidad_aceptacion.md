# PL05.2d.1 - Matriz de trazabilidad de aceptación

**Versión:** 1.2, ajustes R2 del PR #12; fotografía del 29 de noviembre de 2026 (hora de Colombia).
**Base de evidencia:** `develop`, merge del PR #11, `e5f5dc7cece697e6afcd0cb524f9eecfe1c037e8`.

Esta matriz complementa la cobertura de diseño de la sección 7 del
[plan de pruebas](plan_pruebas.md). No sustituye la [ERS](01_Requisitos.md), los
[casos de uso](02_Casos_de_uso.md), los [contratos](contratos.md) ni el
[cronograma](07_Cronograma.md). Las prioridades, criterios y responsables
permanecen vigentes. No constituye una aprobación de producto ni una medición
porcentual de avance. Los casos de prueba aquí relacionados son referencias de
trazabilidad, no resultados individuales de ejecución.

## 1. Alcance de la evidencia y lectura de la matriz

- **PARCIAL:** existe evidencia pertinente de un componente, contrato, doble,
  oráculo o compatibilidad; falta comprobar el criterio completo del producto.
- **BLOQUEADA:** la aceptación depende de una implementación, integración o
  admisión aún pendiente. Puede existir preparación útil; no cuenta como prueba
  aprobada. **PENDIENTE:** no hay evidencia específica suficiente de ejecución.
- **APROBADA / FALLIDA:** reservar para un criterio ejecutado contra el candidato
  identificado y con evidencia suficiente según el plan. No se asignan a una
  fila por el mero hecho de aprobar el CI agregado.

`main.py` usa `create_app()` sin proveedores; las tres `api_publica.py` de
Traducción, Métodos y Servicios no publican operaciones reales en la base.
El flujo HTTP v2 con dobles comprueba Control, no el lector, el constructor,
SOR, la reconstrucción ni Servicios reales. Los oráculos y los ensayos de
compatibilidad de librerías son evidencia independiente, no implementaciones
productivas. Ninguna fila funcional se acredita completamente aquí.

## 2. Catálogo de evidencias disponibles en la base

Los identificadores E01-E13 son referencias locales de este anexo, no claves de
Jira ni nuevos casos de prueba. Los archivos se identifican por su ruta en el
repositorio. La base es la misma para todas las referencias. El estado agregado
proviene de las ejecuciones locales reportadas por el líder; los resultados
individuales y sus condiciones constan en el [registro PL05.2d.2](Anexo_registro_evidencias.md). Los nombres de los
archivos describen el alcance comprobable, no certifican por sí solos el criterio.

| ID | Evidencia existente | Qué aporta / qué no acredita |
|---|---|---|
| E01 | [Arquitectura](../tests/architecture/test_dependencias.py), [política CI](../tests/architecture/test_ci_solo_manual.py), [health](../tests/integration/test_health.py) | AST, pruebas negativas, política y health; falta revalidar con todas las implementaciones. |
| E02 | [Entrada HTTP](../tests/unit/test_dto_entrada.py), [datos](../tests/unit/test_datos_contratos.py), [previsualización](../tests/unit/test_previsualizacion_control.py), [DTO de vista](../tests/unit/test_dto_previsualizacion.py) | Validación contractual y flujo de Control con lector inyectado; no decodificación real. |
| E03 | [Preparación](../tests/unit/test_preparacion_segmentacion.py), [imagen](../tests/unit/test_imagen.py), [volumen](../tests/unit/test_volumen.py), [reconstrucción](../tests/unit/test_reconstruccion.py) | Coordenadas, ROI, selección y contexto; no interacción real del visor ni preparación productiva. |
| E04 | [Sistema](../tests/unit/test_sistema.py), [configuración SOR](../tests/unit/test_solver_config.py), [ejecución](../tests/unit/test_ejecucion_segmentacion.py), [diagnóstico](../tests/unit/test_dto_diagnostico.py) | Validación de contratos y orden de llamadas con dobles; no demuestra SPD efectiva del constructor ni convergencia del solver real. |
| E05 | [Resultado](../tests/unit/test_dto_resultado.py), [reconstrucción DTO](../tests/unit/test_dto_reconstruccion.py), [servicios DTO](../tests/unit/test_dto_servicios.py), [segmentación HTTP](../tests/integration/test_segmentacion_http.py) | Estados por etapas, geometría de salida, transporte y rechazo; no máscara/malla/gráfica calculada por capas reales. |
| E06 | [Snapshot](../tests/unit/test_dto_snapshot.py), [revalidación](../tests/unit/test_revalidacion_resultados.py), [evaluación](../tests/unit/test_evaluacion_resultados.py), [HTTP evaluación](../tests/integration/test_evaluacion_http.py) | Asociación, revalidación y métrica contractual con dobles; no admisión real ni cálculo de solapamiento productivo. |
| E07 | [CSV](../tests/unit/test_exportacion_numerica.py), [PNG](../tests/unit/test_exportacion_imagen.py), [HTTP exportación](../tests/integration/test_exportacion_http.py) | Control de exportaciones y snapshots, incluidos fallos; no generador final de Servicios. |
| E08 | [Recursos](../tests/unit/test_recursos_control.py), [frontera HTTP](../tests/unit/test_frontera_http.py), [configuración](../tests/unit/test_configuracion_control.py), [anexo piloto](Anexo_configuracion_piloto.md) | Límites, cupo, rechazos y política de transporte sintética; no medición de RAM, latencia o protección completa del lector. |
| E09 | [Fixtures HTTP](Anexo_fixtures_HTTP_v2.md), [regresión piloto HTTP](../tests/integration/test_perfil_piloto_http.py) | 26 escenarios de Control con dobles, identidades y binarios de transporte. No son ejecuciones reales de SOR ni evidencias de navegador. |
| E10 | [Oráculos y fixtures](Anexo_fixtures_aceptacion.md), [selección piloto](../tests/unit/test_perfil_piloto_fixtures.py), [NIfTI piloto](../tests/unit/test_perfil_piloto_nifti.py) | FX-01 a FX-08 y compatibilidad con presupuestos; los valores esperados no son resultados del producto. |
| E11 | [Compatibilidad 3D](Anexo_compatibilidad_3D.md), [NIfTI](../tests/unit/test_compatibilidad_nifti.py), [malla](../tests/unit/test_compatibilidad_malla.py), [Three.js](../capa_1_interfaz/src/shared/geometry/threeCompatibility.test.ts) | Ensayos técnicos de dependencias con datos sintéticos, no flujo 3D ni admisión clínica. |
| E12 | [Coordenadas TS](../capa_1_interfaz/src/shared/geometry/coordinates.test.ts) | Dos pruebas de conversión de coordenadas, no visor ni recorrido 2D/3D. |
| E13 | [Registro de decisiones](decisiones/registro.md), [estándares](estandares_codigo.md), [plan](plan_pruebas.md), [admisión de datos](Anexo_validacion_datos.md) | Política, decisiones, historial de preparación; licencias de copias específicas y validación real siguen siendo puertas. |

## 3. Requisitos funcionales (RF)

La columna de casos conserva las referencias principales de la sección 7 del
plan. La evidencia actual es parcial por definición; la última columna indica
qué impide aceptar el requisito completo. Los responsables son los de las capas
ya asignadas; Control coordina y todos verifican integración y aceptación.

| ID / prioridad | Casos principales | Evidencia | Estado | Responsable / cierre necesario |
|---|---|---|---|---|
| RF-01 / O - Carga 2D | TR-01, UI-01, IN-01 | E02, E09, E10 | BLOQUEADA | Yenderson/Johan: lectura por bytes, integridad y formato real (incluido el rechazo de APNG), dimensiones y visor. PR #7 no integrado. |
| RF-02 / O - Carga 3D | TR-02/03, UI-01, IN-02 | E02, E10, E11 | BLOQUEADA | Yenderson/Johan: lector NIfTI, escala, RAS+, geometrías rechazadas y visor. |
| RF-03 / O - Visor y cortes | UI-01/02, TR-03, AC-02 | E03, E10, E12 | PARCIAL | Johan/Yenderson: navegar cortes, zoom/pan reversible y correspondencia real FX-03/04. |
| RF-04 / O - ROI | UI-02, CT-02, TR-08 | E03, E08, E10 | PARCIAL | Johan/Jherson/Yenderson: selección real 2D/3D, origen y recorte correcto. |
| RF-05 / O - Semillas | UI-02/03, CT-02, TR-07/08 | E03, E04, E10 | PARCIAL | Johan/Jherson/Yenderson: edición, clases, índices y partición del grafo real; componente anclada. |
| RF-06 / O - Ax=b | TR-05/06/07, CT-04, MT-01 | E03, E04, E10 | BLOQUEADA | Yenderson: constructor común CSR, orden C, SPD efectiva, contexto y errores tipados; Jennifer verifica oráculos. |
| RF-07 / O - SOR | MT-01 a MT-07, CT-03/04, AR-03 | E04, E09, E10 | BLOQUEADA | Jennifer: resolver_sor único, barridos, residuo, convergencia y fallos; Jherson conecta ambos modos. |
| RF-08 / O - Máscara y contorno 2D | TR-08, UI-04, IN-01 | E03, E05, E10 | BLOQUEADA | Yenderson/Johan: reconstrucción real tras convergencia, semillas y superposición con origen de ROI. |
| RF-09 / O - Máscara 3D | TR-03/08, UI-04, IN-02 | E03, E05, E10, E11 | BLOQUEADA | Yenderson/Johan: reconstrucción volumétrica, afines, desplazamiento y cortes. |
| RF-10 / O - Superficie 3D | SV-01/02, UI-04, IN-02, AC-02 | E05, E10, E11 | BLOQUEADA | Yenderson/Johan: malla desde máscara calculada, escala, frontera y rotación/zoom interactivos. |
| RF-11 / O - Resultados numéricos | MT-04 a MT-07, SV-04, CT-05, UI-05 | E04, E05, E09 | PARCIAL | Jennifer/Yenderson/Johan: historial y tiempo reales, gráfica y estados visibles; distinguir fallos. |
| RF-12 / A - Comparación | MT-08, CT-09, IN-04, PF-01/02/04 | E04, E09, E10 | BLOQUEADA | Jennifer/Jherson/Johan: ejecuciones SOR reales con omega distinto y sistema idéntico; conservar fallos. |
| RF-13 / A - Dice/IoU | TR-09, SV-03, CT-08, IN-04, AC-03 | E06, E09, E10, E13 | BLOQUEADA | Yenderson/Jherson/Johan: alinear referencia, calcular métricas reales sin usarla para producir la máscara; admisión para casos reales. |
| RF-14 / O mínimo - Exportación | SV-05/06, CT-08, UI-07, IN-01/02 | E07, E09 | PARCIAL | Yenderson/Jherson/Johan: CSV y PNG reales, contenido y corte correcto, descarga desde ejecución seleccionada. |

## 4. Requisitos no funcionales (RNF)

| ID | Casos principales | Evidencia | Estado | Responsable / cierre necesario |
|---|---|---|---|---|
| RNF-01 - Modularidad | AR-01/02, CT-04 | E01, E04 | PARCIAL | Jherson/todos: repetir reglas con las cinco capas reales y revisar imports públicos. |
| RNF-02 - Corrección numérica | MT-01/02/07, TR-06, AR-03 | E01, E04, E10 | BLOQUEADA | Jennifer/Yenderson: SOR propio y constructor real; residuo y solución independientes. |
| RNF-03 - Rendimiento | TR-06, CT-07, PF-01 a PF-04 | E04, E08, E10 | PARCIAL | Jennifer/Yenderson/Jherson: medir CSR, tiempo, RSS, transporte y ajustar límites. |
| RNF-04 - Robustez | TR-01/02/07, MT-03 a MT-06, CT-02/03/05 a CT-07, IN-03 | E02-E05, E08-E10 | PARCIAL | Todos: negativos reales de lectores, solver, reconstrucción, errores UI y límites. |
| RNF-05 - Geometría | TR-03/08/09, UI-02/04, SV-01/02/06 | E03, E05-E07, E10-E12 | PARCIAL | Yenderson/Johan: orientación/escala real, coherencia de superposición y malla. |
| RNF-06 - Privacidad | CT-10, UI-06, AC-03/04, puerta de datos | E01, E08, E13 | PARCIAL | Todos: revisar datos, licencias, sesión, archivos y logs; autorización previa. |
| RNF-07 - Reproducibilidad | CT-09, MT-07/08, SV-05, PF-01 a PF-04 | E04, E07, E09, E10, E13 | PARCIAL | Todos: experimentos registrados, identidad, configuración y entorno efectivos. |
| RNF-08 - Calidad | AR-01 a AR-03, CT-01, AC-04, CI sección 8 | E01, E09, E13 | PARCIAL | Jherson/todos: CI oficial y revisión del candidato final, trazabilidad de SHA y dependencias. |
| RNF-09 - Usabilidad | UI-04 a UI-07, AC-01/02/04 | E05, E09, E12 | BLOQUEADA | Johan/todos: recorrido en navegador, feedback, errores, resultados no obsoletos y uso educativo. |
| RNF-10 - Trazabilidad académica | AC-04, evidencias, PR y manual | E13 | PARCIAL | Todos: contribuciones individuales verificadas, revisiones, manual y evidencias finales. |

## 5. Casos de uso y puertas funcionales

| Caso | Casos principales | Evidencia parcial | Aceptación pendiente |
|---|---|---|---|
| CU-01 | IN-01/03, AC-01/03 | E02-E05, E08-E10, E12 | Flujo 2D real FX-01/03, fallos y navegador; casos reales después de admisión. |
| CU-02 | IN-02/03, AC-02/03 | E02-E05, E08-E12 | Flujo 3D real FX-02/05, reconstrucción y exportación desplazadas FX-04, malla y navegador. |
| CU-03 | MT-08, CT-09, UI-05/07, IN-04, PF-01 a PF-04 | E04, E05, E09, E10 | Único SOR, diagnóstico y comparación reproducible. |
| CU-04 | TR-09, SV-03, CT-08, IN-04, AC-03 | E06, E09, E10, E13 | Referencias compatibles, métricas reales y evaluación independiente. |
| CU-05 | SV-05/06, CT-08, IN-01/02/04, AC-01/02 | E07, E09 | CSV/PNG reales asociados a la ejecución seleccionada y descargables. |

Los cinco casos de uso están bloqueados para aceptación completa. Las
alternativas y excepciones de cada CU se conservan en su documento canónico.
El [protocolo PL05.2d.3](Anexo_protocolo_aceptacion.md) especifica subcasos para ejercitarlas; siguen pendientes de ejecución.

## 6. Contratos y reglas comunes de interacción

| Contrato | Casos de referencia | Evidencia | Brecha a cerrar |
|---|---|---|---|
| C-01 | UI-02, TR-03 | E03, E10-E12 | Coordenadas, recorte y RAS+ reales de extremo a extremo. |
| C-02 | TR-01 a TR-07 | E02-E04, E10, E11 | Admisión, normalización, grafo, constructor y SPD representada. |
| C-03 | MT-01 a MT-08 | E04, E10 | SOR real y experimentos, no solo tipos y dobles. |
| C-04 | TR-08, CT-05 | E03, E05, E10 | Probabilidades y máscara reales, contorno solo 2D y fallos coherentes. |
| C-05 | SV-01 a SV-06 | E05-E07, E10, E11 | Implementaciones de malla, métrica, gráfica y exportación. |
| C-06 | CT-04, AR-01 | E01, E04 | APIs especializadas publicadas y composición verificada. |
| C-07 | CT-01/06/08/09, UI-06 | E02, E05-E09 | Rutas con proveedores reales, ida/vuelta TS y respuestas obsoletas. |
| C-08 | CT-05/07/10, IN-03 | E04-E09 | Fallos reales en cada etapa y recuperación. |
| C-09 | CT-07, PF-02/03 | E08-E10 | Límites en lectores y servicios reales, mediciones y perfil definitivo. |

| Regla | Casos principales | Cierre de aceptación |
|---|---|---|
| RC-01 | CT-10, AC-03/04, puerta de datos | Autorización y uso educativo explícito. |
| RC-02 | UI-02/03 | Coordenadas originales y corte correcto en visor real. |
| RC-03 | CT-02, TR-07 | Semillas válidas, partición y anclaje efectivo. |
| RC-04 | MT-03/04 | Validación y convergencia real, sin cambiar parámetros para ocultar fallos. |
| RC-05 | UI-06, CT-09 | Identidad coherente, invalidar asociaciones obsoletas. |
| RC-06 | UI-05, CT-05 | Estado y errores visibles sin promesas de cancelación. |
| RC-07 | UI-05, CT-05 | No máscara válida sin convergencia y reconstrucción válida. |
| RC-08 | UI-04, TR-08, SV-02 | Exterior no evaluado, frontera y ausencia de profundidad inferida. |
| RC-09 | TR-09, IN-04, AC-03 | Referencia reservada a evaluación y selección independiente. |
| RC-10 | CT-10, CT-09, UI-06, AC-04 | Procedencia no sensible, fallos conservados, sin publicación médica. |

## 7. Estado de integración y próximos cierres

- PR #11 integrado: HEAD `d4d4e0a7df8dbcf02250b97fa5bfb4c1f1b0cdbd`,
  base `0d6055da15ef6e4908a6a5e469e297a10f516325`, merge de esta fotografía.
  CI local del candidato reportado: 1087 unitarias/arquitectura, 245 integración,
  3 frontend (1335 total), 5 contratos respetados y controles de calidad completos.
  CI oficial [run 46327646727](https://github.com/NeuroVisionOrg/NeuroVision/actions/runs/46327646727)
  verificado en R05 del [registro de evidencias](Anexo_registro_evidencias.md):
  seis jobs, 1335 pruebas y cinco contratos aprobados; candidato temporal
  `63cc95c8793177f2db2a92b1769216fc90a8dff1`. El merge definitivo es distinto.
  No acredita el CI oficial del PR #12 ni la aceptación productiva.
- PR #3 (Johan, `bd941ed608889e643f20e47c47cabe5b37d321ea`), #6 (Jennifer,
  `61f53eea6958e9c689a53c2f3a372d015c9d5685`) y #7 (Yenderson,
  `aaa21c21fdc1207c0342057d65481bb12e40c5ab`) abiertos en la revisión de esta
  fotografía. No se acredita su código como integrado; las devoluciones R1/R2
  deben resolverse y el nuevo candidato revisarse. No implica falta de trabajo
  fuera de GitHub ni una estimación de horas restantes.
- PL05.2c.2 y los flujos IN-01/02 dependen de operaciones públicas reales. IN-03
  tiene evidencia parcial de fallos con dobles; IN-04 carece de ejecuciones SOR
  reales. AC-01/02/04 están pendientes de recorrido y evidencia final. AC-03 y
  PF-04 requieren admisión de datos autorizados. PF-01/02/03 requieren mediciones;
  el perfil sintético no es un resultado de rendimiento.
- Prioridad aprobada: integración funcional 2D primero, 3D después, sin
  abandonar ninguno. Aplicar las cinco decisiones NV-DEC-20261129-01 a 05 del
  [registro](decisiones/registro.md), incluido el rechazo conservador tipado de
  sistemas cuya SPD efectiva no pueda garantizarse y la exclusión de APNG.

El [registro de evidencias PL05.2d.2](Anexo_registro_evidencias.md) complementa
esta matriz con procedencia, resultados y cierres por caso del plan. El
[protocolo PL05.2d.3](Anexo_protocolo_aceptacion.md) concreta los recorridos
y alternativas sin acreditarlos todavía. Actualizar esta fotografía por PR con
cada cambio comprobado, conservando el historial; no sustituir la ERS ni cerrar
requisitos por contar pruebas o filas. No introducir datos médicos, resultados
ficticios ni claves Jira sin verificar.

## Actualización de evidencias al 10 de diciembre de 2026

| Criterio | Evidencia posterior | Estado de cierre |
|---|---|---|
| AC-01 / AC-02 | Recorridos 2D/3D reales y sintéticos; máscara, contorno y malla | Evidencia funcional disponible; contrastar protocolo completo |
| IN-04 | Comparaciones, evaluación y CSV sin repetir SOR | Evidencia disponible; consolidar casos positivos y negativos |
| AC-03 / PF-04 | Tres experimentos originales con referencias compatibles | Parcial: autorización formal y limitaciones de procedencia |
| PF-01 / PF-02 / PF-03 | Ensayos de omega, tamaños y recursos | Parcial: no se acredita caracterización exhaustiva |
| AC-04 | CI histórico y manual | Pendiente instalación limpia, aceptación del equipo y CI final |

Los detalles cuantitativos y las limitaciones están en
[Anexo_resultados_experimentales.md](Anexo_resultados_experimentales.md).
La matriz anterior conserva sus estados históricos; no se cierran
criterios sin verificar sus condiciones completas.
