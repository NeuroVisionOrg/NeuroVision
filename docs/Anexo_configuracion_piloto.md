# PL05.2c.3 — Configuración y límites del piloto sintético

> Las secciones originales describen el estado histórico de H1. La actualización vigente se encuentra al final de este anexo.

**Estado al 29 de noviembre de 2026:** perfil explícito implementado y probado
localmente con fixtures sintéticos. No es una política definitiva de producción,
una medición de rendimiento ni una autorización para cargar datos médicos.
Rama de trabajo `feat/control-runtime-config`, basada en el merge del PR #10
(`0d6055da15ef6e4908a6a5e469e297a10f516325`). El perfil es común a los modos
2D y 3D; no modifica la versión HTTP v2 ni los contratos del modelo.

## 1. Uso y responsabilidad

Control define el presupuesto de cada operación mediante
`capa_2_control/configuracion.py::limites_piloto_sintetico()` y conserva las
validaciones de `capa_2_control/recursos.py::ResourceLimits`. La función
`validar_coherencia_perfil_piloto(limits)` verifica objetivos del perfil, no
requisitos universales de `ResourceLimits`. Los tests de frontera pueden seguir
usando límites independientes más pequeños. No hay configuración por variables
de entorno ni selección implícita de un perfil en `main.py`.

Desde la raíz, con el entorno virtual y dependencias bloqueadas activos, se
pueden consultar los valores sin iniciar el servidor:

```bash
python -c "from dataclasses import asdict; from capa_2_control.configuracion import limites_piloto_sintetico; print(asdict(limites_piloto_sintetico()))"
```

Cuando se disponga de las operaciones reales, Control pasará explícitamente
`limites_piloto_sintetico()` como argumento `limits` de `create_app`, junto con
las operaciones y configuraciones HTTP que estén verificadas. Todas las rutas
configuradas compartirán la misma instancia de `ProcessingCapacity` en esa app.
La selección de beta, omega, tolerancias de SOR, tolerancias geométricas,
probabilidades y precisión de transporte de malla queda separada del perfil.
El máximo de barridos es un tope, no un valor predeterminado del solver.

En el estado actual `main.py` sigue usando `create_app()` sin proveedores:
solo publica health y la documentación HTTP. `uvicorn main:app` no habilita
segmentación real. No introducir adaptadores ficticios, nuevas dependencias,
rutas, caché, persistencia ni algoritmos en Control para cerrar esta tarea.

## 2. Presupuestos explícitos

Un MiB equivale a 1 048 576 bytes; los límites de elementos son recuentos
enteros, no bytes. Cada máximo es inclusivo; cumplir uno no exime de los demás.
Los valores positivos y los invariantes se validan antes de usar el perfil.

| Campo de ResourceLimits | Valor | Aplicación |
|---|---:|---|
| `max_request_bytes` | 5 242 880 (5 MiB) | Cuerpo POST completo, incluido multipart, en `/api/v1/`. |
| `max_file_bytes` | 1 048 576 (1 MiB) | Cada archivo original o referencia por separado, antes de entregarlo al lector. |
| `max_json_bytes` | 2 097 152 (2 MiB) | Parte `request`, recodificada a UTF-8, antes de validar DTO. |
| `max_decompressed_bytes` | 4 194 304 (4 MiB) | Presupuesto del lector para expansión y datos; segunda defensa sobre bytes de intensidades decodificadas. |
| `max_axis_length` | 128 | Cada eje de la forma espacial original y de trabajo. |
| `max_domain_elements` | 32 768 | Píxeles/vóxeles del dominio completo, no solo del recorte. |
| `max_roi_elements` | 4096 | Píxeles/vóxeles de la ROI seleccionada. |
| `max_unknowns` | 4094 | Tamaño del sistema: elementos de ROI menos semillas únicas. |
| `max_seeds` | 2048 | Semillas de ambas clases; se exige al menos una incógnita. |
| `max_iterations` | 2000 | Tope de barridos solicitado a SOR; no implica convergencia. |
| `max_array_bytes` | 2 097 152 (2 MiB) | Bytes crudos por arreglo transportado, antes de Base64. |
| `max_response_bytes` | 4 194 304 (4 MiB) | Presupuesto de respuesta de las operaciones, JSON UTF-8 o archivo de exportación. |
| `max_concurrent_requests` | 1 | Cupo de procesamiento no bloqueante por instancia de aplicación. |

El cuerpo tiene 1 MiB de margen respecto a dos archivos de 1 MiB y un JSON de
2 MiB. No es garantía para cualquier encabezado o multipart arbitrario.
Un arreglo de 2 MiB ocupa 2 796 204 bytes en Base64, con 1 398 100 bytes de margen
respecto al límite de respuesta. No implica que dos arreglos de tamaño máximo,
la gráfica y el resto del JSON quepan simultáneamente. Se verifica la respuesta
completa; no se truncan arreglos ni el historial de residuo. El límite de JSON
entrante es menor que el de respuesta: una salida válida no garantiza que
cualquier snapshot reenviado quepa. Evaluación/exportación verifican su propio
presupuesto y usan el subconjunto de campos definido en el contrato v2.

La comprobación de coherencia exige capacidad para una vista uint8 completa,
para un arreglo float64 del dominio (262 144 bytes si tiene 32 768 elementos),
margen de transporte y una relación compatible entre límites de ejes, dominio,
ROI, semillas e incógnitas. No estima todas las asignaciones de las capas.

## 3. Dónde se aplican los límites y cómo se informa un rechazo

- La frontera ASGI acota el cuerpo antes de interpretar multipart, comprueba
  Content-Length si está presente y mide los bytes efectivamente recibidos.
  No limita el buffer del servidor ASGI. El cuerpo puede existir en memoria
  antes de adquirir el cupo y tener copias durante recepción y parsing.
- Cada ruta configurada ocupa el cupo durante parsing/procesamiento, delega
  trabajo síncrono fuera del event loop y lo libera al terminar o fallar. La
  lectura de archivos es acotada y el formulario se cierra al salir. El cupo
  no es una cota global entre procesos, réplicas ni conexiones en recepción.
- Traducción recibe `DataReadLimits` con bytes descomprimidos, eje máximo y
  elementos máximos. Debe verificarlos antes de expandir o asignar, incluso
  para NIfTI comprimido y referencias; la comprobación posterior de Control
  no sustituye la protección dentro del lector. La admisión real aún requiere
  pruebas de las implementaciones especializadas.
- En segmentación, Control valida la ROI, semillas, incógnitas e iteraciones
  con la geometría declarada y contrasta identidad y geometría real antes de
  construir. No recorta, redimensiona ni cambia semillas para ajustar la carga.
  Los snapshots también se validan antes de evaluar o exportar.
- Control valida presupuestos de arreglos y respuestas, y puede declarar una
  malla/gráfica no disponible por `PAYLOAD_LIMIT`. Para el resultado completo
  intenta conservar diagnóstico y máscara: primero prueba sin malla, después
  sin gráfica y finalmente sin ambas si estaban disponibles. Si el resultado
  esencial no cabe, rechaza; no lo declara completo. La gráfica comprueba su
  Base64 contra el presupuesto de respuesta. Los límites de transporte no
  acreditan un máximo durante la generación de malla, gráfica o archivos.

| Situación | Código HTTP v2 previsto |
|---|---|
| Archivo individual excede presupuesto | 413 `FILE_TOO_LARGE` |
| Descompresión, eje o dominio exceden presupuesto | 413 `DECOMPRESSED_LIMIT` |
| ROI, semillas o incógnitas exceden presupuesto | 413 `ROI_LIMIT` |
| Cuerpo, JSON, arreglo o respuesta esencial exceden presupuesto | 413 `PAYLOAD_LIMIT` |
| Máximo de barridos excede política | 422 `INVALID_SOLVER_CONFIG` |
| Cupo ocupado | 503 `RESOURCE_BUSY` |

Estos rechazos no sustituyen errores de formato, selección o sistema, ni
estados de ejecución como `MAX_ITERATIONS` y `NUMERICAL_FAILURE`. Una
segmentación sin convergencia no produce máscara válida; conservar diagnóstico.
En particular, se mantienen las decisiones ratificadas
[NV-DEC-20261129-01 a 05](decisiones/registro.md): SPD efectiva justificable,
imágenes estáticas, entregas incrementales, preservación del modelo y prioridad
de integración 2D antes de 3D. No añadir epsilon, regularizar o modificar beta,
omega, tolerancias o pesos para esconder un fallo. Rechazar con el contrato
existente cuando corresponda; el certificado SPD concreto pertenece a Traducción.

## 4. Evidencia de compatibilidad con fixtures

| Caso | Dominio completo | ROI | Semillas | Incógnitas |
|---|---:|---:|---:|---:|
| FX-01 (2x2) | 4 | 4 | 2 | 2 |
| FX-02 (4x2x2) | 16 | 16 | 8 | 8 |
| FX-03 (80x120) | 9600 | 1600 | 2 | 1598 |
| FX-04 (18x26x38 en trabajo) | 17 784 | 120 | 2 | 118 |
| FX-05-8 | 512 | 512 | 297 | 215 |
| FX-05-16 | 4096 | 4096 | 1353 | 2743 |

Los seis casos cumplen los presupuestos de selección y vista de prueba. FX-04
prueba la separación entre dominio completo y ROI; FX-05-16 alcanza exactamente
el máximo de ROI. FX-06 (504 elementos de ROI) y FX-08 verifican los presupuestos
de arreglos de máscaras/referencias, sin atribuirles un sistema que no poseen.
Se comprueban los tamaños de ocho archivos NIfTI sintéticos y referencias
contenidos en dos paquetes de fixtures, incluida su expansión de prueba. No
se usa esa descompresión de archivos conocidos como implementación de lector.
Los 26 ejemplos HTTP v2 reproducidos con el perfil mantienen exactamente las
respuestas con dobles respecto de sus límites originales (estados, DTO, errores,
identidades y binarios). No son pruebas con proveedores reales.

Tamaños PF-02 admitidos con dos semillas: 32x32, 64x64, 8^3 y 16^3; 32^3
(32 768 elementos) cumple el dominio pero no la ROI completa. Ampliar ROI para
32^3 requiere un perfil de ensayo separado, justificado y evaluado. Por ejemplo,
el volumen de referencia 160x216x176 descrito en el
[anexo de datos](Anexo_validacion_datos.md) tiene 6 082 560 elementos y excede
este perfil tanto por eje como por dominio (véase también C-07). Reducir solo su ROI no
resuelve la admisión del volumen completo. No cargar casos reales bajo la
premisa de que este piloto ya fue dimensionado para ellos.

### Reproducción local

```bash
python -m pytest -q \
  tests/unit/test_configuracion_control.py \
  tests/unit/test_perfil_piloto_fixtures.py \
  tests/unit/test_perfil_piloto_nifti.py \
  tests/integration/test_perfil_piloto_http.py \
  tests/integration/test_fixtures_http_v2.py \
  tests/integration/test_fixtures_resultados_http_v2.py
bash scripts/ci-local.sh todo
```

El primer comando debe ejecutar 62 casos (14 de configuración, 17 de
compatibilidad y 31 originales de fixtures HTTP). En la rama de trabajo, el
líder aportó la salida de 14 pruebas de configuración y 48 focalizadas de
compatibilidad, todas aprobadas. Antes de añadir este anexo, el CI local todo
terminó con 1087 unitarias/arquitectura, 245 integración y 3 frontend (1335 en
total), cinco contratos Import Linter conservados, Ruff, mypy, frontend y
pre-commit aprobados. Advertencias conocidas de Starlette y scikit-image; no se
cambian dependencias. Esta evidencia local no es el CI oficial del futuro PR,
ni sustituye CT-07, IN-01/02/03 o la aceptación real que sigue pendiente.

## 5. Evaluación experimental y criterios para cambiar el perfil

Seguir [el plan de pruebas](plan_pruebas.md), PF-01 a PF-04, y conservar los
oráculos y [fixtures de aceptación](Anexo_fixtures_aceptacion.md). Los límites
actuales son de arranque sintético y no se derivan de mediciones de rendimiento.
No se han fijado umbrales de tiempo ni RAM del equipo. Tampoco existe timeout
duro ni cancelación efectiva del solver; un timeout del navegador no lo cancela.

1. Verificar composición de las operaciones públicas reales, identidad y
   rechazo temprano de entradas no admitidas. Primero IN-01/03 (2D), después
   IN-02/03 (3D); conservar un solo SOR y ambas dimensiones.
2. PF-01: probar omega 0.8, 1, 1.2, 1.5, 1.8, 1.9 sobre FX-01/02, con el
   mismo A, b, orden, x0, rtol, atol y máximo. Usar residuo verdadero, tau y
   solución analítica; registrar resultados no convergentes. No elegir omega
   por intuición ni confundir éxito de transporte con éxito numérico.
3. PF-02: medir tamaños iniciales en 2D y 3D, manteniendo condiciones
   comparables; registrar N, número de semillas, n, nnz, tiempos y memoria.
   Como estimación de almacenamiento exclusivamente CSR, `n <= 4094` y
   `nnz <= 7*n` implican hasta 28 658 entradas en 3D. Con valores float64 e
   índices y punteros int32, serían hasta 360 276 bytes para data, indices e
   indptr. Esto no incluye b, iterados, grafo/ensamblaje, historial ni copias;
   comprobar dtypes efectivos y no interpretar como pico de memoria.
4. PF-03: medir bytes de archivos originales, expansión, intensidades, vistas,
   Base64, JSON, snapshot, máscaras, malla, gráfica y exportación. Medir pico
   RSS del proceso con método documentado (tracemalloc por sí solo no captura
   toda la memoria nativa), tiempos por etapa y total. Ensayar límites exactos,
   valores superiores y concurrencia: un rechazo esperado no debe invocar el
   solver cuando puede detectarse antes. Verificar recuperación del cupo,
   cierre de archivos y ausencia de datos privados en mensajes.
5. Registrar CPU, RAM, SO, commit, lockfiles, versiones de preparación/modelo,
   fixture, ROI, semillas, parámetros efectivos, residuos, barridos, estado,
   error de referencia, tiempos y método de memoria. Calentamiento y tres
   repeticiones si es viable; conservar todas, informar mediana/rango y
   justificar reducciones. No publicar datos médicos ni inferir eficacia
   clínica a partir de casos sintéticos.
6. Con evidencia de PF-01/02/03, el equipo propone límites y política de tiempo
   acordes al hardware objetivo. Cambios se registran, revisan y prueban con
   casos frontera, regresión y CI oficial. Para PF-04, primero autorización,
   licencias, privacidad y geometría; la referencia se reserva a evaluación.
   No ampliar a producción ni a datos reales solo porque un test aprueba.

**Trazabilidad:** C-09 y CT-03/07, RNF-03/04/06/07, PF-01/02/03 y puertas
IN-01/02/03. PL05.2c.3 aporta configuración y evidencia parcial de compatibilidad;
no cierra estas verificaciones experimentales ni la composición PL05.2c.2.
La decisión operativa definitiva requiere mediciones y revisión del equipo.

## Actualización de composición — 8 de diciembre de 2026

La rama `feat/control-composicion-piloto` conecta `main.py` con las API
públicas reales de Traducción, Métodos Numéricos y Servicios.

- Se conserva el perfil sintético y la fábrica inyectable.
- Se activan health, previsualización, segmentación y exportación.
- Se mantiene deshabilitada la evaluación de referencias.
- `probability_atol`: 0.0.
- `mesh_atol_mm` y `geometry_atol_mm`: 1e-5 mm.
- No se modifican el modelo matemático ni el criterio de SOR.
- No se amplían los presupuestos existentes.

Esta actualización sustituye la descripción histórica del punto de
entrada que solo publicaba health. Los límites continúan siendo
provisionales y no acreditan rendimiento ni admisión de datos médicos.

## Evidencia experimental del backend (8 de diciembre de 2026)

Consultar [auditoria A1-A6 y SV-AUD-01](Anexo_registro_evidencias.md).

Se conserva el perfil sintetico vigente. Los ensayos de 4096 elementos
de ROI convergieron en las configuraciones seleccionadas; esto no
garantiza convergencia de toda ROI admitida.

El pico RSS secuencial observado alcanzo aproximadamente 133.20 MiB.
No se fijan nuevas cotas de memoria o latencia.

La exportacion CSV de FX-05-16 supera el presupuesto actual por
redundancia de semillas. Se propone eliminar esa redundancia sin
aumentar los limites. La correccion y su revalidacion estan pendientes.

No se autorizan cargas medicas reales ni se modifica omega por defecto.

## Perfil optativo 2D - PF-2D (10 de diciembre de 2026)

Propuesta de ampliacion acotada, pendiente de revision e integracion.
Se conserva `main.app` con el perfil sintetico original.

La fabrica `main:crear_app_perfil_real_2d` permite ensayar un dominio
2D de hasta 512 elementos por eje y 262 144 pixeles, sin remuestreo.

Los limites espaciales 3D se mantienen en 128 elementos por eje y
32 768 voxeles. Los restantes presupuestos comunes no cambian:
ROI de 4096 elementos, 4094 incognitas, 2000 barridos y un cupo
por instancia de aplicacion, entre otros.

### Evidencia experimental preliminar

Base del ensayo: `d9408587eddaa51f7f9bafab7667976e60a4517d`.

Dominio sintetico JPEG de 512 x 512, beta=0, omega=1.9,
rtol=1e-8, atol=1e-10 y maximo de 2000 barridos.

| ROI | Incognitas | Barridos | SOR (s) | Solicitud (s) | Dice | IoU |
|---|---:|---:|---:|---:|---:|---:|
| 32x32 | 960 | 189 | 0.1184 | 0.2949 | 1.0 | 1.0 |
| 64x64 | 3968 | 545 | 1.9164 | 2.1942 | 1.0 | 1.0 |

Ambas mascaras coincidieron con el oraculo analitico independiente.
Se verificaron evaluacion, CSV, PNG y rechazo de una ROI excesiva
sin volver a ejecutar SOR.

Pico de memoria residente del proceso: 137.914 MiB, medido mediante
GetProcessMemoryInfo de Windows.

Los tiempos corresponden a TestClient y a ensayos individuales.
No constituyen una garantia de latencia, memoria o convergencia.
No se modifica omega por defecto.

### Activacion local optativa

```bash
python -m uvicorn main:crear_app_perfil_real_2d \
  --factory --host 127.0.0.1 --port 8000
```

La ampliacion no autoriza por si misma el uso de datasets medicos.
La procedencia, licencia, asociacion y privacidad deben comprobarse
antes de la evaluacion real. Los datos medicos permanecen fuera de Git.

## Actualización del 10 de diciembre de 2026

Los proveedores reales y la evaluación están integrados.

| Perfil | Inicio del backend | Dominio 2D | Dominio 3D | ROI | Incógnitas |
|---|---|---:|---:|---:|---:|
| Sintético | main:app | 16384 | 32768 | 4096 | 4094 |
| Ampliado 2D | main:crear_app_perfil_real_2d | 262144 | 32768 | 4096 | 4094 |
| Demostración | main:crear_app_perfil_demostracion | 262144 | 32768 | 16384 | 16382 |

Las dos fábricas optativas requieren --factory en Uvicorn.
Máximo por eje: 512 en 2D ampliado y 128 en 3D.
Los demás presupuestos se conservan.

La Interfaz permite seleccionar hasta 16384 elementos, incluso si
el servidor utiliza un perfil anterior. Control conserva la autoridad
y puede devolver ROI_LIMIT. No es una evasión de límites.

La admisión máxima no garantiza convergencia ni capacidad de procesar
resonancias completas. Ver Anexo_resultados_experimentales.md.
