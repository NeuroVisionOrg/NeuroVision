# Resultados experimentales de NeuroVision

Fecha: 10 de diciembre de 2026.

Base experimental original: `261fc90945039ef7c49975805777d3e49f65568b`.

Base funcional de cierre: `74c76b41569139357c1cbb6913660edc2b169102`.

Prototipo académico, no clínico.

## 1. Experimentos originales

Random Walker binario con conectividad 4/6 y SOR propio en CSR.
Beta=20, umbral=0.5, rtol=1e-6, atol=1e-10, máximo 2000 barridos.
La referencia se consultó después de fijar las selecciones iniciales.

| Caso | Omega | Estado | Barridos | Residuo final | SOR (s) | Dice | IoU |
|---|---:|---|---:|---:|---:|---:|---:|
| BRISC-2D-01 | 1.0 | MAX_ITERATIONS | 2000 | 6.69023832e-03 | 10.3107 | -- | -- |
| BRISC-2D-01 | 1.5 | MAX_ITERATIONS | 2000 | 1.00044855e-04 | 9.3461 | -- | -- |
| BRISC-2D-01 | 1.8 | CONVERGED | 1018 | 3.37908189e-06 | 4.7994 | 0.000000 | 0.000000 |
| BRISC-2D-02 | 1.8 | CONVERGED | 658 | 3.95190555e-06 | 1.7601 | 0.783617 | 0.644219 |
| ITKSNAP-3D-01 | 1.0 | MAX_ITERATIONS | 2000 | 1.87417604e-04 | 7.3681 | -- | -- |
| ITKSNAP-3D-01 | 1.5 | CONVERGED | 978 | 5.44375967e-06 | 3.6105 | 0.873573 | 0.775525 |
| ITKSNAP-3D-01 | 1.8 | CONVERGED | 315 | 5.36933864e-06 | 1.0343 | 0.873573 | 0.775525 |

MAX_ITERATIONS significa que no se alcanzó la tolerancia dentro
del presupuesto; no demuestra divergencia matemática.
Se conservan todos los resultados, incluido BRISC-2D-01.

## 2. Cobertura y conteos dentro de ROI

| Caso (omega 1.8) | TP | FP | FN | TN | Referencia ROI | Referencia total | Cobertura |
|---|---:|---:|---:|---:|---:|---:|---:|
| BRISC-2D-01 | 0 | 1612 | 0 | 2484 | 0 | 1151 | 0.00% |
| BRISC-2D-02 | 1588 | 0 | 877 | 1631 | 2465 | 5042 | 48.89% |
| ITKSNAP-3D-01 | 3137 | 0 | 908 | 51 | 4045 | 72310 | 5.59% |

## 3. Ensayo de capacidad del perfil ampliado

Se reutilizaron casos con referencia conocida; no es una evaluación
independiente. Se conservaron semillas y parámetros salvo ROI y omega.

| Modalidad | ROI | Incógnitas | NNZ | SOR (s) | HTTP (s) | Respuesta (bytes) |
|---|---|---:|---:|---:|---:|---:|
| 2d | 96x96 | 9207 | 45615 | 4.0809 | 4.4551 | 69305 |
| 2d | 128x128 | 16375 | 81327 | 17.1878 | 17.6667 | 109765 |
| 3d | 20x20x20 | 7988 | 53444 | 1.3404 | 1.4602 | 72813 |
| 3d | 24x24x24 | 13812 | 93156 | 4.6924 | 4.8515 | 102680 |

Pico acumulado de memoria del proceso: 145.44 MiB.
TestClient y aplicación compartían proceso; no es RSS aislado de SOR.
Son mediciones individuales, no garantías de latencia o memoria.

## 4. Reproducción en navegador

| Demostración | ROI | Omega | Barridos | SOR (s) | Dice | IoU |
|---|---|---:|---:|---:|---:|---:|
| DEMO-2D-01 | 96 x 96 | 1.9 | 751 | 4.5713 | 0.840830 | 0.725373 |
| DEMO-2D-02 | 128 x 128 | 1.9 | 1720 | 19.4228 | 0.746319 | 0.595302 |
| DEMO-3D-01 | 20 x 20 x 20 | 1.9 | 237 | 2.2565 | 0.843543 | 0.729421 |
| DEMO-3D-02 | 24 x 24 x 24 | 1.9 | 456 | 7.8558 | 0.836093 | 0.718350 |

Las cuatro configuraciones usan dos originales reales.
No representan cuatro pacientes independientes.
La repetición de DEMO-3D-01 se conserva fuera de esta tabla.

## 5. Limitaciones

- BRISC-2D-01 no contenía anotación de primer plano dentro de la ROI.
- El primer caso 3D tiene 4045 vóxeles anotados de 4096;
  una máscara llena obtendría Dice cercano a 0.9937.
- Las demostraciones reutilizan referencias conocidas.
- No se acredita precisión clínica ni generalización poblacional.
- No se garantiza convergencia en toda ROI admitida.
- La frontera 3D de 16384 elementos se probó con un barrido;
  la mayor demostración real convergente tiene 13824 elementos.
- Las máscaras alcanzan límites de ROI y las mallas 3D son parciales.
- El volumen completo 3D no está admitido por el perfil actual.

## 6. Inventario de evidencia local

| Directorio | SHA-256 del manifiesto |
|---|---|
| BRISC-2D-01 | `2513e6e5dc8fe795e9ef94b1635f830d713277515cee732e5202eeb8a2dd4358` |
| BRISC-2D-02 | `06b52fb647f2c6cccbf1e708b38acb3684f56b3526a8949b05057694ee3d50c5` |
| ITKSNAP-3D-01 | `cd66840de861610135e072c86e1f566faf8397ee2da08c65f82f7f9e1fd1c8e8` |
| PF-ROI-AMPLIADA-lLOQua | `3d65d4ae47dcb3408f29300232c039e03ef5aae5a9f94066cbd3b88eae1a141d` |
| ROI-DEMO-CANDIDATO-WZwjuv | `e61bd2c153b39324a4c02524a71bdcb6bda384ef320f423c58fae51001d355d5` |
| navegador | `f9b0ea8b682ae554aa417d4b1d299dec32b6c0f6ffbf5322a5d17bfd7e246301` |
| NeuroVision-demostracion | `3d34040c4ea38768c671a2f7290635a05d1ee37fb928db4747c38bf1ae65010e` |

Las evidencias completas permanecen bajo custodia local.
No publicar originales, referencias, capturas médicas ni exportaciones.
