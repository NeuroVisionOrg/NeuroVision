# Registro experimental de SOR por tamaño (PF-02)

Contribución aislada de Métodos Numéricos a PF-02. No representa una
medición integral del transporte, la aplicación HTTP ni el navegador.

## Identidad de los fantomas

Se utilizan variantes experimentales de FX-05, denominadas FX-05-V.
En 3D se fijan ocho semillas centrales de primer plano y todas las
caras exteriores como fondo. En 2D se fijan cuatro semillas centrales
y el borde exterior como fondo. El contraste interior/exterior es
1/0 y beta = ln(100).

Los fixtures oficiales FX-05-8 y FX-05-16 de aceptación usan una
única semilla de primer plano. Por tanto, sus sistemas lineales no son
idénticos a los de este registro.

## Límites del experimento

El caso 32^3 contiene 32768 elementos, 5776 semillas y 26992 incógnitas.
Excede los límites actuales de ROI (4096), semillas (2048) e incógnitas
(4094) del piloto web. Se ejecuta exclusivamente como ensayo aislado
del solver y no justifica ampliar los presupuestos del producto.

## Interpretación matemática

Se registra el residuo verdadero en norma 2 y el error máximo
en norma infinito frente a spsolve. Ambas cantidades son distintas;
su relación depende de la matriz del sistema.

Un error pequeño no garantiza una clasificación idéntica a umbral 0.5.
Se comparan las máscaras completas, incluidas las incógnitas, y se
registra el número de discrepancias. Una coincidencia frente a spsolve
no constituye una validación anatómica ni clínica.

El margen mínimo es la menor distancia de las probabilidades de
referencia al umbral. Si el error máximo es estrictamente menor
que ese margen, la clasificación de las incógnitas coincide.

Omega 1.8 es un valor experimental, no un óptimo universal ni una
modificación del valor predeterminado de NeuroVision.

## Protocolo de reproducción

Desde la raíz del repositorio:

```bash
python -m scripts.registro_sor --salida registro.md --salida-json registro.json
```

Guardar el SHA exacto del código medido, la configuración, el entorno,
el modelo de CPU y los resultados completos fuera del repositorio.

Para omega 1.8 se registra la mediana y el rango de tres ejecuciones
tras un calentamiento. Para omega 1.0 se realiza una sola medición.
La comparación de tiempos tiene esta limitación metodológica.

El pico de tracemalloc corresponde a las asignaciones rastreadas,
no al RSS total del proceso ni necesariamente a toda la memoria nativa.

## Registro histórico de Jennifer

Mediciones anteriores a R1, correspondientes al commit
`ff9a1160018989b43a4eda8923ab35f266036dc9`.

Se conservan los datos originales como evidencia histórica. Todavía
no incluyen discrepancias de máscaras ni margen mínimo. No se
presentan como resultados de la revisión R1.


Entorno: Windows-11-10.0.26200-SP0, AMD64. Python 3.13.3, NumPy 2.5.5, SciPy 1.18.1.

Configuración común: x0 = 0, rtol = 1e-6, atol = 1e-10, máximo 2000 barridos, orden creciente de filas. Fantomas con beta = ln(100).
Omega 1.8: tiempo del solver como mediana y rango de 3 medidas tras un calentamiento; memoria pico de tracemalloc en el calentamiento (solo Python).
Omega 1.0 (referencia): una sola medida, sin memoria.

| Caso | n | nnz | omega | estado | iteraciones | residuo final | umbral | error final | tiempo (s), mediana (rango) | memoria (MiB) |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2D 32x32 | 896 | 4352 | 1.8 | CONVERGED | 125 | 2.73e-06 | 2.83e-06 | 1.0e-05 | 0.0613 (0.0584 a 0.0615) | 0.4 |
| 2D 32x32 | 896 | 4352 | 1.0 | CONVERGED | 1301 | 2.82e-06 | 2.83e-06 | 1.3e-05 | 0.6193 (0.6193 a 0.6193) | - |
| 2D 64x64 | 3840 | 18944 | 1.8 | CONVERGED | 599 | 2.81e-06 | 2.83e-06 | 2.3e-05 | 1.2488 (1.2036 a 1.2545) | 1.9 |
| 2D 64x64 | 3840 | 18944 | 1.0 | MAX_ITERATIONS | 2000 | 1.80e-03 | 2.83e-06 | - | 4.0797 (4.0797 a 4.0797) | - |
| 3D 8x8x8 | 208 | 1216 | 1.8 | CONVERGED | 64 | 4.74e-06 | 4.90e-06 | 7.8e-07 | 0.0082 (0.0082 a 0.0083) | 0.1 |
| 3D 8x8x8 | 208 | 1216 | 1.0 | CONVERGED | 71 | 4.33e-06 | 4.90e-06 | 2.5e-06 | 0.0101 (0.0101 a 0.0101) | - |
| 3D 16x16x16 | 2736 | 17952 | 1.8 | CONVERGED | 65 | 4.62e-06 | 4.90e-06 | 1.2e-06 | 0.1123 (0.1123 a 0.1204) | 1.6 |
| 3D 16x16x16 | 2736 | 17952 | 1.0 | CONVERGED | 790 | 4.89e-06 | 4.90e-06 | 6.3e-06 | 1.3667 (1.3667 a 1.3667) | - |
| 3D 32x32x32 | 26992 | 183520 | 1.8 | CONVERGED | 477 | 4.79e-06 | 4.90e-06 | 9.2e-06 | 8.3134 (8.2351 a 8.3509) | 17.1 |
| 3D 32x32x32 | 26992 | 183520 | 1.0 | MAX_ITERATIONS | 2000 | 1.55e-03 | 4.90e-06 | - | 34.9073 (34.9073 a 34.9073) | - |

## Reproducción R1 — 9 de diciembre de 2026 (COT)

Reproducción experimental realizada por Jherson con autorización de Jennifer.
Se mantiene el registro histórico para contrastar resultados y entornos.

- Commit medido: `24a979d36e2736bd4ae5b6a8e70f7ea5b265bbc7`.
- Árbol medido: `15ed3ce9896cf5820de497ae10d521ade786f40c`.
- Procesador: AMD Ryzen 5 6600H with Radeon Graphics.
- Núcleos físicos: 6; procesadores lógicos: 12.
- Memoria física informada por el sistema: 15.19 GiB.

### Resultados medidos en R1

Entorno: plataforma=Windows-11-10.0.26300-SP0, arquitectura=AMD64, procesador=AMD64 Family 25 Model 68 Stepping 1, AuthenticAMD, cpu_logicas=12, python=3.13.17, numpy=2.5.5, scipy=1.18.1

Configuracion: {'x0': 'cero', 'rtol': 1e-06, 'atol': 1e-10, 'max_iterations': 2000, 'orden': 'filas crecientes', 'beta': 'ln(100)', 'umbral_mascara': 0.5, 'omega': 1.8, 'omega_referencia': 1.0, 'repeticiones': 3, 'dominio': 'experimento aislado de metodos'}

Fantomas experimentales: variantes de FX-05.
Error: norma infinito frente a spsolve; residuo: norma 2.
Discrepancias: elementos de las mascaras completas que difieren a umbral 0.5.
Margen: distancia minima de las probabilidades de referencia al umbral.
Omega 1.8: mediana y rango de 3 medidas tras calentamiento.
Memoria: pico rastreado por tracemalloc, no RSS ni toda la memoria nativa.
Omega 1.0: una medida, sin calentamiento ni memoria.

| Caso | N | semillas | n | nnz | omega | estado | barridos | residuo final | umbral | error infinito | discrepancias | margen | tiempo (s), mediana (rango) | memoria (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| FX-05-V 2D 32x32 | 1024 | 128 | 896 | 4352 | 1.8 | CONVERGED | 125 | 2.73e-06 | 2.83e-06 | 1.0e-05 | 0 | 2.81e-01 | 0.1786 (0.1748 a 0.1804) | 0.4 |
| FX-05-V 2D 32x32 | 1024 | 128 | 896 | 4352 | 1.0 | CONVERGED | 1301 | 2.82e-06 | 2.83e-06 | 1.3e-05 | 0 | 2.81e-01 | 1.6548 (1.6548 a 1.6548) | - |
| FX-05-V 2D 64x64 | 4096 | 256 | 3840 | 18944 | 1.8 | CONVERGED | 599 | 2.81e-06 | 2.83e-06 | 2.3e-05 | 0 | 9.36e-02 | 3.4706 (3.2702 a 3.4912) | 1.9 |
| FX-05-V 2D 64x64 | 4096 | 256 | 3840 | 18944 | 1.0 | MAX_ITERATIONS | 2000 | 1.80e-03 | 2.83e-06 | - | - | - | 11.5113 (11.5113 a 11.5113) | - |
| FX-05-V 3D 8x8x8 | 512 | 304 | 208 | 1216 | 1.8 | CONVERGED | 64 | 4.74e-06 | 4.90e-06 | 7.8e-07 | 0 | 4.39e-01 | 0.0290 (0.0248 a 0.0296) | 0.1 |
| FX-05-V 3D 8x8x8 | 512 | 304 | 208 | 1216 | 1.0 | CONVERGED | 71 | 4.33e-06 | 4.90e-06 | 2.5e-06 | 0 | 4.39e-01 | 0.0285 (0.0285 a 0.0285) | - |
| FX-05-V 3D 16x16x16 | 4096 | 1360 | 2736 | 17952 | 1.8 | CONVERGED | 65 | 4.62e-06 | 4.90e-06 | 1.2e-06 | 0 | 2.60e-01 | 0.3152 (0.3067 a 0.3220) | 1.6 |
| FX-05-V 3D 16x16x16 | 4096 | 1360 | 2736 | 17952 | 1.0 | CONVERGED | 790 | 4.89e-06 | 4.90e-06 | 6.3e-06 | 0 | 2.60e-01 | 3.4606 (3.4606 a 3.4606) | - |
| FX-05-V 3D 32x32x32 | 32768 | 5776 | 26992 | 183520 | 1.8 | CONVERGED | 477 | 4.79e-06 | 4.90e-06 | 9.2e-06 | 0 | 4.48e-04 | 22.7275 (21.6243 a 29.6587) | 17.1 |
| FX-05-V 3D 32x32x32 | 32768 | 5776 | 26992 | 183520 | 1.0 | MAX_ITERATIONS | 2000 | 1.55e-03 | 4.90e-06 | - | - | - | 64.5752 (64.5752 a 64.5752) | - |

### Interpretación de los resultados R1

- Se verificaron diez configuraciones experimentales.
- Con omega 1.8 convergieron los cinco sistemas.
- Con omega 1.0 convergieron tres de cinco sistemas.
- Los dos casos restantes alcanzaron MAX_ITERATIONS.
- Los ocho casos convergentes produjeron máscaras idénticas a
  las reconstruidas mediante la solución lineal de referencia.
- Error máximo observado frente a spsolve: 2.31267478e-05.
- Menor margen de referencia respecto al umbral: 4.48013005e-04.
- En cada configuración convergente, el error máximo fue
  estrictamente menor que su margen mínimo de clasificación.
- Mayor pico rastreado por tracemalloc: 17.10 MiB.
- Los estados y barridos coinciden con el registro histórico.
- Los tiempos dependen del equipo y de las condiciones de ejecución.
- En el caso 3D 8^3, omega 1.8 necesitó menos barridos,
  pero no presentó menor tiempo en estas mediciones.

No se establece un omega óptimo universal. Las medidas de tiempo
para omega 1.0 corresponden a una sola ejecución, mientras que
para omega 1.8 se emplean tres medidas tras calentamiento.

El caso 32^3 permanece fuera de los presupuestos de selección
del piloto web. Los resultados corresponden al solver aislado
sobre sistemas sintéticos y no acreditan rendimiento integral,
validación anatómica ni precisión clínica.

### Integridad de las evidencias

Archivos originales conservados fuera del repositorio:

| Archivo | SHA-256 |
| --- | --- |
| `registro.json` | `28ef66a6cd653cd3d261aa8539b49e1414177f4c0dafc3f9afc98aa403ad8a89` |
| `registro.md` | `daf7c2afdf8feea39d17db6453371c1eb1740fc32a5f47efdd94c9e8f68830cb` |
| `hardware.json` | `d4e54e37cf9d69ab96839791c9feade42d82ebe38a0150a0c09e0e316338cb23` |
| `head-medido.txt` | `4869be7ecbac3f4f04fc56c90bc586dc900746356a11096b3460686d0d1ddd3b` |
| `tree-medido.txt` | `8c221f08094700a268930276c445cb2a318688d9ab85a84c082007a676be1c39` |
| `correcciones.patch` | `9992700bb6b2e0c589cbccdc929827ae321d4b1183cbf499ba2d9cc75fca047a` |
