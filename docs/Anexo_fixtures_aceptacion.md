# NeuroVision — Datos sinteticos y oraculos de aceptacion

## PL05.2b.1 — FX-01 y FX-03 (PNG 2D)

**Base de trabajo:** `develop` en `01d8a24`, con el incremento local PL05.2a
(`68aa221`). Este anexo concreta los casos de `docs/plan_pruebas.md`; no cambia
sus criterios, requisitos, contratos ni responsables. La numeracion PL05.2b.1
es de trabajo. Los valores de intensidad y la segunda semilla de FX-03 son
selecciones explicitas de este fixture, no requisitos nuevos del profesor.

### 1. Alcance y propiedad de los datos

- `tests/apoyo/fixtures_aceptacion_2d.py`: fabricas de imagen, seleccion,
  oraculo analitico y generador de paquete ZIP. No es codigo de producto.
- `tests/unit/test_fixtures_aceptacion_2d.py`: comprueba los propios datos,
  el oraculo, la correspondencia de coordenadas y la integridad del paquete.
- Los PNG contienen solo patrones sinteticos, sin pacientes, imagenes medicas,
  datos de referencia clinica ni metadatos anatomicos. No atribuirles unidades mm.
- Las fabricas devuelven arreglos nuevos en cada llamada; cada prueba es dueña
  de su entrada. No mutar arreglos entregados por otra capa en integracion real.
- El paquete y los hashes se generan bajo demanda y se comparten fuera de Git.
  No añadir excepciones a Detect Secrets ni versionar artefactos generados.
- Se reutilizan NumPy, Pillow, SciPy y los contratos existentes. No se añaden
  dependencias, un lector productivo, un constructor Random Walker, un solver
  ni una reconstruccion alternativa. Las matrices densas de este anexo se
  limitan al oraculo diminuto de dos incognitas.

### 2. Generacion y uso

Desde la raiz del repositorio, con el entorno Python 3.13 activo:

```bash
python -m pytest -q tests/unit/test_fixtures_aceptacion_2d.py
python -m tests.apoyo.fixtures_aceptacion_2d "$HOME/Downloads/NeuroVision_FX_2D.zip"
```

La carpeta debe existir y el ZIP no debe existir (el generador no sobreescribe).
El archivo contiene `FX-01.png`, `FX-03.png` y `manifest.json`. El manifiesto
incluye coordenadas globales, formas de trabajo, semillas, SHA-256 de los bytes
exactos de cada PNG y valores esperados. Es un contrato de fixtures, **no** un
payload HTTP: no enviar `expected`, `fixture_id`, `filename` ni otros metadatos
del manifiesto a los endpoints. Para una prueba real, previsualizar el PNG por
HTTP y utilizar los campos de identidad y preparacion devueltos por Control.

El paquete es reproducible en el mismo entorno. El contenido de un PNG puede
variar entre versiones de Pillow/zlib; verificar sus pixeles y su propio digest,
no exigir igualdad de bytes entre plataformas. El ZIP no contiene el manifiesto
como entrada del algoritmo. Los oraculos se usan exclusivamente para comparar
las salidas calculadas por la implementacion sometida a prueba.

### 3. FX-01 — caso analitico 2D

| Dato | Valor |
|---|---|
| Archivo | PNG L, uint8, 2 x 2, todas las intensidades 128 |
| Forma del arreglo | `(2,2)`, filas y columnas |
| ROI | `x=[0,2), y=[0,2)` |
| Semillas externas | `(0,0)` background y `(1,0)` foreground |
| Semillas locales planas C | `[0,1]`, valores `[0,1]` |
| Incognitas locales planas C | `[2,3]` (filas de A en ese orden) |
| Minimo/maximo de ROI | 128 / 128; `constant_intensity=True` |
| Normalizacion esperada | Cuatro ceros, `CONSTANT_INTENSITY` en el diagnostico que corresponda |
| Modelo | beta=0, threshold=0.5, 4 vecinos, frontera ROI |
| Solver (solo configuracion de prueba) | SOR, omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000, x0=0 |

Oraculo del plan de pruebas:

```text
A = [[ 2, -1], [-1, 2]]
b = [0, 1]
x* = [1/3, 2/3]
P* = [[0, 1], [1/3, 2/3]]
mask = [[0, 1], [0, 1]]
boundary_mask = [[0, 1], [0, 1]]
touches_boundary = True
```

A es CSR canonica float64, n=2, nnz=4; eigenvalores 1 y 3. Las dos posiciones
foreground tienen vecino ortogonal background dentro de ROI y tocan la frontera.
No agregar un fondo artificial fuera de ROI. La solucion analitica no se usa para
rellenar una mascara real ni para reemplazar SOR. En pruebas del solver real se
exige residuo verdadero <=1e-6 y error infinito <=1e-6 frente a x*, tal como indica
el plan; no se exige una cantidad fija de barridos. La vista de intensidad
constante debe ser uint8 cero segun el contrato vigente de PreviewData.

### 4. FX-03 — coordenadas y normalizacion sobre ROI desplazada

| Dato | Valor |
|---|---|
| Archivo | PNG L, uint8, ancho 120, alto 80 |
| Patron | `I[y,x] = (2*x+y) % 256` |
| Forma del arreglo | `(80,120)` |
| ROI | `x=[20,60), y=[10,50)`; forma local `(40,40)` |
| Origen global (x,y) | `(20,10)` |
| Semilla fondo | `(20,10)` global; indice local plano 0 |
| Semilla primer plano | `(34,25)` global; `(14,15)` local (x,y) |
| Indice local plano C | `15*40+14=614`; no es fila de A (es semilla) |
| Intensidad en semilla primer plano | `I[25,34]=93`; `I[34,25]=84` |
| Minimo/maximo global | 0 / 255 |
| Minimo/maximo ROI | 50 / 167 |
| Valor normalizado en semilla primer plano | `43/117` (comparar float32 con tolerancia explicita) |

El recorte correcto es `image[10:50,20:60]`, sin incluir los maximos. Sus
esquinas de indice `(0,0)` y `(-1,-1)` tienen intensidades 50 y 167. No usar
la normalizacion de todo el archivo para el modelo. La vista uint8 y el
arreglo de calculo son entradas distintas. El visor conserva la proporcion
120:80 y superpone una mascara local 40 x 40 en el origen (20,10).

El caso FX-03 no fija beta, omega, mascara esperada ni convergencia: sus
oraculos son de geometria, seleccion y preparacion. Para IN-01 se seleccionara
una configuracion explicita y se comprobara el resultado real. No interpretar
la semilla foreground como una mascara o referencia de segmentacion.

### 5. Uso previsto por responsable y puertas de aceptacion

| Responsable | Utilizacion posterior |
|---|---|
| Traduccion | TR-01/04/06/08: admitir PNG, verificar geometria, recortar/normalizar, construir A,b y reconstruir semillas y forma. |
| Metodos | MT-01/02/04/05/07: recibir `oraculo_fx01().system`, ejecutar SOR real y contrastar la solucion y el residuo. |
| Interfaz | UI-01/02/03/04: cargar ambos PNG, verificar forma, ROI, semillas, zoom/pan, orden de ejes y superposicion. |
| Control | IN-01/03, AC-01: combinar las capas reales mediante HTTP y acreditar estados, salida, diagnostico y exportaciones. |

Los tests incorporados validan el material de prueba, no completan TR, MT,
UI, IN o AC de las implementaciones reales. Los ejemplos HTTP de PL05.2a
siguen usando dobles y son diferentes de estas entradas PNG. No mezclar sus
identidades. La integracion real, los fixtures NIfTI, los fantomas, las
referencias de evaluacion y las pruebas de rendimiento quedan pendientes de
incrementos posteriores. La carga de casos medicos reales sigue condicionada
por admision, geometria, licencia y privacidad.

## PL05.2b.2 — FX-02 y FX-04 (NIfTI 3D)

### 1. Alcance y generacion

Este incremento complementa el material PNG sin modificarlo. Se separan los
oraculos algebraicos/espaciales de la escritura del formato de archivo:

- `tests/apoyo/oraculos_aceptacion_3d.py`: fabricas de datos, geometria,
  seleccion y solucion analitica de FX-02. No importa NiBabel ni capas de
  producto; Jennifer puede usar el sistema sin depender de un lector.
- `tests/apoyo/fixtures_aceptacion_3d.py`: escribe NIfTI-1 con NiBabel ya
  fijado en el repositorio. Genera variantes `.nii` y `.nii.gz`, con hashes
  separados por archivo y manifiesto. No es un lector de producto.
- `tests/unit/test_oraculos_aceptacion_3d.py`: valida el oraculo independiente.
- `tests/unit/test_fixtures_aceptacion_3d.py`: relee las variantes con NiBabel,
  verifica escala de cabecera, afines, reorientacion y paquete.

Desde la raiz, con el entorno del proyecto activo:

```bash
python -m pytest -q tests/unit/test_oraculos_aceptacion_3d.py \
  tests/unit/test_fixtures_aceptacion_3d.py
python -m tests.apoyo.fixtures_aceptacion_3d "$HOME/Downloads/NeuroVision_FX_3D.zip"
```

El ZIP nuevo contiene `FX-02.nii`, `FX-02.nii.gz`, `FX-04.nii`,
`FX-04.nii.gz` y `manifest.json`. Las variantes de cada caso representan la
misma cuadricula y datos, pero sus identidades SHA-256 de archivo son distintas.
La cabecera declara unidades mm, sform codificada y qform no codificada. La
prueba no autoriza escoger silenciosamente entre dos afines discrepantes.
La compresion fija mtime=0; los bytes son reproducibles dentro del mismo
entorno. No se exige identidad binaria entre versiones de librerias/plataformas.
Se escribe en modo exclusivo: no se sobreescribe un ZIP existente. No
versionar los paquetes generados ni sus hashes, ni cambiar Detect Secrets.

El manifiesto es evidencia de prueba, no un request de API ni una entrada al
algoritmo. Obtener input_id, preparation_version y geometria por previsualizacion
real de la variante seleccionada; no intercambiar hashes de .nii y .nii.gz.

### 2. FX-02 — sistema analitico de ocho incognitas

| Dato | Valor |
|---|---|
| Forma original y de trabajo | `(4,2,2)` en orden `[i,j,k]` |
| Intensidades almacenadas | int16, planos i=0,1 de valor 0; i=2,3 de valor 1 |
| Escala de cabecera | slope=1, intercept=0 |
| Geometria | RAS+, H_original=H_work=T=identidad; espaciado 1 mm isotropico |
| ROI | `i=[0,4), j=[0,2), k=[0,2)` |
| Semillas | Todo i=0 fondo; todo i=3 primer plano |
| Semillas planas C | `[0,1,2,3,12,13,14,15]` |
| Incognitas planas C | `[4,5,6,7,8,9,10,11]` |
| Normalizacion ROI | Min=0, max=1, no constante; valores 0 y 1 |
| Modelo | beta=ln(4), threshold=0.5, conectividad 6, frontera ROI |
| Solver | SOR, omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000, x0=0 |

Los pesos intraplano y hacia el plano sembrado adyacente de igual intensidad
son 1. Entre i=1 e i=2 el peso es 1/4. El oraculo usa bloques literales:

```text
B = [[13/4, -1, -1, 0],
     [-1, 13/4, 0, -1],
     [-1, 0, 13/4, -1],
     [0, -1, -1, 13/4]]
C = -I_4/4
A = [[B, C], [C, B]]
b = [0,0,0,0,1,1,1,1]
x* = [1/6,1/6,1/6,1/6,5/6,5/6,5/6,5/6]
```

A es CSR canonica float64, n=8, nnz=32. Sus eigenvalores son
1, 1.5, 3, 3, 3.5, 3.5, 5 y 5.5. Las probabilidades de los cuatro planos son
0, 1/6, 5/6 y 1; la mascara esperada es falsa en i=0,1 y verdadera en i=2,3.
Se conserva el orden C. Tau=2e-6 y error infinito frente a x* <=1e-6 en la
prueba del solver real; no se fija un numero de barridos. La mascara toca la
frontera de ROI: no exigir malla cerrada ni inventar fondo exterior. Una
superficie parcial valida o indisponibilidad explicita debe evaluarse conforme
a C-05; FX-05 posterior comprobara una malla interior valida.

### 3. FX-04 — reorientacion, escala y ROI desplazada

Se fijan las formas, afines, patron, escala de cabecera y semilla adicional de
este fixture para materializar el ejemplo del plan de pruebas. Los valores son
selecciones de prueba, no nuevas politicas de admision ni tolerancias clinicas.
Se utiliza una sola afín codificada para verificar su procedencia. Casos de
ambiguedad sform/qform se cubriran separadamente como entradas invalidas.

| Dato | Valor |
|---|---|
| Forma almacenada | `(26,18,38)` en indices `(a,b,c)` |
| Intensidad almacenada | `1000*a+20*b+c`, int16 |
| Escala de cabecera | slope=2, intercept=-1000; aplicar antes del calculo |
| Forma de trabajo | `(18,26,38)`, ejes RAS+ |
| Transformacion de trabajo a original | `(a,b,c)=(j,17-i,k)` |
| Espaciado | 2 mm en los tres ejes |
| ROI | `i=[10,14), j=[20,25), k=[30,36)` |
| Forma local | `(4,5,6)` |
| Semilla fondo | `(10,20,30)`; indice local 0 |
| Semilla primer plano | `(12,23,34)`; local `(2,3,4)`; indice C 82 |
| Coordenada original de FG | `(23,5,34)` |
| Coordenada fisica de FG | `(35,39,79)` mm, RAS+ |
| Intensidad almacenada FG | 23134 |
| Intensidad decodificada FG | 45268 |
| Min/max de ROI decodificada | 39220 / 47350 |
| Intensidad normalizada FG | 6048/8130 (comparar float32 con tolerancia explicita) |

```text
H_original = [[0,-2,0,45], [2,0,0,-7], [0,0,2,11], [0,0,0,1]]
T_work_to_original = [[0,1,0,0], [-1,0,0,17], [0,0,1,0], [0,0,0,1]]
H_work = [[2,0,0,11], [0,2,0,-7], [0,0,2,11], [0,0,0,1]]
```

H_work = H_original @ T_work_to_original, con coeficientes exactamente
representables para este caso. El margen cero del oraculo verifica solo esta
geometria exacta; no fija el margen del lector para datos reales. No usar uint8
ni normalizar cada corte para construir A,b. El valor de trabajo es
`2*(1000*j + 20*(17-i) + k) - 1000`. La vista axial de k=34 corresponde a
`work[:,:,34].T`, forma `(26,18)` y pixel FG en fila 23, columna 12. La ROI se
proyecta como `mask[:,:,4].T` de forma `(5,4)` y origen de imagen `(10,20)`.
No convertir el indice plano C 82 de la semilla en una fila de A.

FX-04 no prescribe beta, omega, probabilidades o mascara final: sirve para
verificar reorientacion sin interpolacion, forma, escala, recorte y coordenadas.
Los datos de intensidad se conservan separados de la vista de visualizacion.
No es una referencia anatomica ni un caso clinico.

### 4. Trazabilidad y limites de esta entrega

TR-02/03/04 verificaran la admision real y geometria; TR-06/08 y MT-01/07
compararan el constructor y solver reales con FX-02. UI-01/02/04 compararan
las formas, coordenadas y cortes. IN-02 y AC-02 requeriran las capas reales
conectadas y un caso interior FX-05 para acreditar malla valida. Estos tests
comprueban el material y sus oraculos, no sustituyen dichas pruebas de producto.
No se modifican contratos productivos, dependencias, responsables ni pipeline CI.

## PL05.2b.3 — FX-05, FX-06 y FX-08 (fantomas, malla y metricas)

### 1. Alcance

Estos fixtures son independientes de Traduccion, Metodos y Servicios. Los
oraculos no calculan SOR, no construyen un grafo de producto, no generan una
malla productiva ni implementan el calculo de metricas del sistema. Se conserva
`test_compatibilidad_malla.py` como comprobacion independiente de la libreria.
El paquete sintetico permite compartir las entradas y las expectativas con el
equipo. Las referencias no son datos medicos ni forman parte de la entrada de
segmentacion. No versionar archivos generados ni modificar Detect Secrets.

```bash
python -m pytest -q tests/unit/test_oraculos_aceptacion_resultados.py \
  tests/unit/test_fixtures_aceptacion_resultados.py
python -m tests.apoyo.fixtures_aceptacion_resultados \
  "$HOME/Downloads/NeuroVision_FX_resultados.zip"
```

La generacion reutiliza el escritor NIfTI de PL05.2b.2, usa gzip con mtime=0,
ZIP con marcas temporales fijas y modo exclusivo de escritura. Las cuatro
entradas son `FX-05-8.nii.gz`, `FX-05-8-reference.nii.gz`, `FX-05-16.nii.gz`
y `FX-05-16-reference.nii.gz`. `manifest.json` contiene seleccion,
configuracion, identidades y oraculos FX-06 y FX-08. Cada hash corresponde a los
bytes exactos de su archivo. No enviar el manifiesto entero como request HTTP.

### 2. FX-05 — fantoma interior

| Dato | FX-05-8 | FX-05-16 |
|---|---|---|
| Forma [i,j,k] | (8,8,8) | (16,16,16) |
| Bloque interior de intensidad 1 | [2,6)^3 | [4,12)^3 |
| Exterior | 0 | 0 |
| Semillas de fondo | 296, todas las caras exteriores sin duplicados | 1352, misma regla |
| Semilla primer plano | (4,4,4) | (8,8,8) |
| Incognitas | 215 | 2743 |
| Voxeles de referencia con etiqueta 2 | 64 | 512 |

La forma de trabajo coincide con la original, ROI completa, afin identidad,
RAS+, mm, espaciado isotropico 1 mm, int16 con slope=1 e intercept=0.
Normalizacion esperada min=0, max=1. Se fija beta=ln(100) y umbral=0.5:
pesos 1 para intensidades iguales, 0.01 entre las dos intensidades. Se propone
omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000, inicializacion cero para
la primera prueba; no se establece un omega optimo ni se promete convergencia.
Los tamanos, semillas y parametros son elecciones de prueba controladas, no
limites de produccion. Verificar presupuestos de la app, incluyendo semillas,
incognitas, arreglo, descompresion y respuesta, antes de ejecutar cada caso.
FX-05-16 es un caso de escalamiento, no una exigencia de latencia.

La referencia geometrica usa etiquetas enteras 0 y 2 con la politica sintetica
`ITKSNAP_LABEL_2`, misma cuadricula y archivo independiente. Se define a partir
del diseno del fantoma, no de la ejecucion de SOR. Las semillas se fijan por
coordenadas del fantoma sin cargar esa referencia. No utilizar el archivo de
referencia para preparar ROI, semillas, A, b, probabilidades o mascara. Evaluar
solo despues de obtener una mascara valida, con asociacion documentada de los
archivos sinteticos. No exigir Dice=1 ni IoU=1 respecto del bloque conocido.

En IN-02 se comparara la solucion real con un solucionador de referencia sobre
A,b del constructor real y con el residuo verdadero calculado sobre A,b
originales. Solo en verificacion se permite el solucionador externo. Comprobar
ademas las condiciones de construccion de TR-05/06/07; una solucion de un sistema
incorrecto no valida el modelo. Si SOR converge y la reconstruccion es valida,
las semillas garantizan mascara no vacia y toda la frontera es fondo; no se
publica la referencia como mascara de resultado. Se requiere una malla valida
para acreditar la aceptacion completa de este caso interior. Una ejecucion
fallida conserva diagnostico y bloquea la reconstruccion; no se cambia el
estado para cumplir la prueba ni se impone un numero de barridos esperado.

### 3. FX-06 — oraculo de superficie aislado

Reutiliza exactamente el bloque de `test_compatibilidad_malla.py`. La geometria
completa de prueba es (20,30,40), ROI [10,18)x[20,29)x[30,37), mascara local
(8,9,7) booleana con 27 voxeles en [2,5)x[3,6)x[1,4). No toca la frontera.
H_work tiene bloque 2I y traslacion (5,-7,11) mm; H_original=H_work y T=I.

| Coordenadas de superficie | Minimo | Maximo |
|---|---|---|
| Locales (nivel 0.5) | (1.5,2.5,0.5) | (4.5,5.5,3.5) |
| Fisicas RAS+ mm | (28,38,72) | (34,44,78) |

La transformacion esperada es `H_work @ [v_local + origen_roi, 1]`. Aplicar
espaciado y origen una sola vez. Validar triangulos no degenerados, indices,
finitud, orientacion y extremos en el Servicio real; no fijar numero u orden
exacto de vertices/caras entre versiones de la libreria. Esta mascara aislada
sirve para pruebas de Servicios y no representa una ejecucion convergente.

### 4. FX-08 — oraculos de evaluacion dentro de ROI

Los pares literales son arreglos 2D no cuadrados (2,3), booleanos. Los
conteos esperados son independientes de la futura implementacion productiva.

| Caso | TP | FP | FN | Dice | IoU |
|---|---:|---:|---:|---:|---:|
| partial | 2 | 1 | 1 | 2/3 | 1/2 |
| identical | 3 | 0 | 0 | 1 | 1 |
| disjoint | 0 | 3 | 3 | 0 | 0 |
| mask_empty | 0 | 0 | 3 | 0 | 0 |
| reference_empty | 0 | 3 | 0 | 0 | 0 |
| both_empty | 0 | 0 | 0 | null | null |

`foreground_count=TP+FP`, `reference_count=TP+FN`. Ambas vacias no equivalen
a segmentacion perfecta. Los pares se entregan en JSON como matrices 0/1 de
prueba interna, no como etiquetas de archivos medicos ni como `ArrayDTO` HTTP.
La compatibilidad de geometria y semantica de referencias, el recorte y las
identidades se probaran al integrar Traduccion/Servicios; una forma igual por
si sola no acredita alineacion ni asociacion.

### 5. Trazabilidad y limite

TR-05/06/07/08 y MT-01/07 se comprobaran con sistemas reales, SV-01/02 con
FX-06 y FX-05, SV-03 con FX-08 y las referencias alineadas, IN-02/04 y AC-02
con el flujo real. El material permite preparar esas pruebas; no acredita su
cumplimiento. No modifica las cinco capas ni introduce dependencias. Los
casos invalidos de FX-07, los recorridos de aceptacion y la composicion real
siguen pendientes. Las referencias reales FX-09/10 requieren admision y permisos.

## PL05.2b.4 — FX-07 y guion de aceptacion

### 1. Generacion y alcance

```bash
python -m tests.apoyo.fixtures_aceptacion_invalidos \
  "$HOME/Downloads/NeuroVision_FX_invalidos.zip"
```

El paquete contiene 14 archivos sinteticos y `manifest.json`. Reutiliza el
escritor NIfTI existente y fija las fechas del ZIP y gzip. Las modificaciones
intencionales de encabezado se hacen sobre copias de bytes de un fixture;
no se cambian las fuentes validas. No se suben archivos medicos ni los ZIP
generados al repositorio. El manifiesto contiene hashes de los bytes exactos,
modo, etapa y resultado esperado, no resultados observados del producto.
La escritura es exclusiva: elegir una ruta nueva para regenerar el paquete.

### 2. Archivos adversos y punto de rechazo

| Archivo (prefijo FX-07-) | Defecto | Etapa y expectativa de integracion |
|---|---|---|
| rgb.png | Canales 12,40,90 | input / UNSUPPORTED_COLOR (422) |
| rgba.png | Alfa 100 | input / UNSUPPORTED_COLOR (422) |
| falso.png | GIF real con nombre PNG | input / UNSUPPORTED_FORMAT (415) |
| truncado.png | PNG incompleto, sin carga de pixeles valida | input / INVALID_IMAGE (422) |
| exif.jpg | EXIF 6, no identidad | input / UNSUPPORTED_GEOMETRY (422) |
| 4d.nii | Forma (4,2,2,1), incluso cuarto eje unitario | input / UNSUPPORTED_GEOMETRY (422) |
| units.nii | Unidad espacial desconocida | input / UNSUPPORTED_GEOMETRY (422) |
| anisotropy.nii | Espaciado (1,1,2) mm | input / UNSUPPORTED_GEOMETRY (422) |
| oblique.nii | Rotacion no alineada a los ejes | input / UNSUPPORTED_GEOMETRY (422) |
| singular.nii | sform singular, qform sin codigo valido | input / UNSUPPORTED_GEOMETRY (422) |
| ambiguous.nii | sform identidad y qform desplazada 10 mm, ambas codificadas | input / UNSUPPORTED_GEOMETRY (422) |
| nonfinite.nii | Un escalar NaN almacenado | input / INVALID_IMAGE (422) |
| truncado.nii.gz | Gzip sin trailer | input / INVALID_IMAGE (422) |
| subdesbordamiento.png | PNG escalar **valido**, contraste extremo con beta=1000 | system / INVALID_WEIGHTS (422) |

Los nombres de los archivos son descriptivos, no entradas confiables del
lector. Las expectativas de clasificacion concreta de admision aplican los
codigos existentes C-08 a los casos del plan; ratificar con Traduccion al
integrar si existe una ambiguedad de clasificacion. No admitir ninguno de los
archivos incompatibles ni devolver una mascara. La previsualizacion del PNG
valido de contraste debe poder completarse; su rechazo corresponde solo a
la construccion del sistema con la seleccion y beta del manifiesto. La lectura
por Pillow/NiBabel de un encabezado no acredita admisibilidad por NeuroVision.
La relectura NIfTI adversa comprueba deliberadamente el encabezado sin repararlo.

### 3. Selecciones, grafos y resultados adversos

Los siete fragmentos de seleccion usan las formas de FX-01 y FX-02. Completar
la solicitud con identidad y version de la previsualizacion real, modelo y
solver validos. No enviar el manifiesto entero como JSON de la API. Las pruebas
unitarias actuales usan `parsear_segment_request` con identidad sintetica
porque solo verifican el contrato declarado, no identidad de un archivo.

| Fragmento | Resultado exigido antes de SOR |
|---|---|
| duplicate | DUPLICATE_SEEDS |
| missing_class | MISSING_SEED_CLASS |
| empty_roi | INVALID_ROI |
| exclusive_x / exclusive_k | SEED_OUT_OF_BOUNDS |
| no_unknowns | NO_UNKNOWNS |
| roi_outside_volume | INVALID_ROI |

Para el grafo desconectado de cuatro nodos, las aristas (0,1) y (2,3) tienen
peso 1. Las semillas 0 y 1 tienen etiquetas 0 y 1; el componente de incognitas
2 y 3 no llega a ninguna semilla. La reduccion literal tiene
A=[[1,-1],[-1,1]], b=[0,0]; diagonal positiva, autovalores 0 y 2. Es singular
aunque `LinearSystem` acepte su estructura. Probar el validador del constructor
con el grafo interno controlado y exigir UNSEEDED_COMPONENT; no forzar un
fallo inventado de SOR ni simular un grafo desconectado como ROI rectangular
valida con todos sus pesos positivos. El segundo caso, el PNG de contraste,
tiene g=[0,0,1,1], semillas en los dos primeros pixeles y beta=1000. El peso
central exp(-1000) se convierte en cero en float64: INVALID_WEIGHTS antes de
SOR, sin epsilon, conexion artificial o regularizacion. El oraculo denso es
solo una matriz diminuta de verificacion, no un constructor de produccion.

Las mascaras booleanas aisladas de extraccion (no SolverResult ni reconstruccion
valida con ambas clases de semillas) son:

| Caso | Expectativa SV-02 |
|---|---|
| empty, full | UNAVAILABLE: no hay cruce de nivel 0.5 |
| thin | UNAVAILABLE: dimension insuficiente |
| truncated | Superficie abierta en el borde: PARTIAL si es valida, o UNAVAILABLE/FAILED con motivo; no cerrar con tapas ficticias |

La prueba de Marching Cubes de este incremento verifica el material de ensayo,
no el Servicio productivo. Conservar una mascara calculada valida si falla la
malla. El fragmento ArrayDTO truncado declara cuatro bytes uint8 y transmite
solo tres: debe rechazarse en la validacion de longitud Base64. No rellenar
bytes faltantes, ni reinterpretar un arreglo malformado como mascara vacia.

### 4. Guion de aceptacion posterior a la integracion real

Prerequisito: aplicaciones especializadas revisadas e integradas, composicion
real de Control habilitada, presupuestos explicitos y UI compatible con v2.
Estos pasos no son resultados de IN/AC ni requieren agregar rutas auxiliares.

| Puerta | Material y recorrido | Evidencia de cierre |
|---|---|---|
| IN-01 / AC-01 | FX-01 y FX-03: PNG real, previsualizacion, seleccion, SOR real, reconstruccion, grafica y exportaciones | Sistema y error analitico FX-01, ROI desplazada FX-03, mascara/contorno, diagnostico y archivos coherentes, captura navegador |
| IN-02 / AC-02 | FX-02 y FX-04: NIfTI, cortes, indices y geometria; FX-05-8: segmentacion y malla; FX-06: servicio aislado | Mismo resolver_sor que 2D; A,b y residuo verificados, geometria, malla interior y malla parcial documentada, PNG axial y CSV |
| IN-03 | FX-07: archivos y selecciones adversos, pesos invalidos, no convergencia real; dobles acotados solo para fallos de etapas | Codigo, estado, etapa, llamadas omitidas, ausencia de mascara invalida, diagnostico preservado, sin malla inventada |
| IN-04 | Dos ejecuciones con omega distinto y sistema identico, FX-08 y referencia FX-05 compatible/incompatible, descargas de ejecucion elegida | Identidades y parametros efectivos, conteos y metricas ROI, CSV/PNG asociados al run_id; cambiar referencia no cambia resultado |
| AC-03 | FX-09/10 solo si datos reales admitidos y autorizados | Licencia, procedencia y geometria verificadas, resultados y limitaciones; sin referencia usada para calcular la mascara |
| AC-04 | Entorno limpio, manual, evidencias de contribucion y CI oficial | Comandos, SHA head/base, resultados y limitaciones de cada puerta |

En cada evidencia registrar SHA exacto, fixture_id, identidad del archivo,
modo, ROI, semillas, parametros efectivos, system_id cuando exista, estado,
residuo/tiempo/barridos reales y criterio de aceptacion. Para errores anteriores
al sistema no inventar system_id, run_id, residuo o mascara. En los casos
analiticos verificar A,b y x contra el oraculo independiente; comparar la
mascara no basta. Para exportar no repetir SOR. Identificar cualquier doble y
separar evidencia unitaria, transporte HTTP, integracion real y navegador.

El bloque de fixtures FX-01 a FX-08 queda preparado al aprobar sus pruebas;
la admision de FX-09/10, la composicion real, las pruebas de integracion y la
aceptacion de usuario siguen pendientes. No convertir estos fixtures en
features de produccion ni cambiar contratos para hacer pasar una prueba.
