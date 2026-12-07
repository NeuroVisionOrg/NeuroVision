# Registro de SOR por tamaño: iteraciones, error final y tiempo (PF-02)

Prueba de escalamiento del plan de pruebas para el método elegido, SOR con omega = 1.8.
Usa el fantoma FX-05 en 3D (8, 16 y 32 de lado) y su versión 2D (32 y 64 de lado). Son
imágenes sintéticas, no resonancias reales.

Reproducir desde la raíz del repositorio (tarda unos 5 minutos):

```bash
python -m scripts.registro_sor
```

Las iteraciones y el error no dependen del equipo; los tiempos sí. Código medido: commit
ff9a116 de la rama feat/methods-registro.

## Qué se registra

1. Iteraciones: barridos completos de SOR hasta cumplir ||b - Ax|| <= max(atol, rtol * ||b||).
2. Error final: mayor diferencia entre la solución de SOR y la de spsolve, que solo se usa
   como referencia para medir.
3. Tiempo: solo el del solver, sin construir el sistema. Mediana y rango de 3 medidas.
4. Memoria: pico de tracemalloc durante una ejecución (solo memoria de Python).

## Conclusiones

1. Con omega 1.8, SOR convergió en los 5 tamaños, con el residuo por debajo del umbral en
   todos. El error final frente a spsolve fue como máximo 2.3e-5 en 2D y 9.2e-6 en 3D.
2. Iteraciones con omega 1.8: 125 en 2D 32x32 y 599 en 2D 64x64; 64 en 3D 8x8x8, 65 en
   16x16x16 y 477 en 32x32x32.
3. Tiempo con omega 1.8: de 0.008 s (8x8x8) a 8.3 s (32x32x32). De 16x16x16 a 32x32x32 hay
   10 veces más incógnitas y 7 veces más iteraciones, y el tiempo creció unas 74 veces.
4. Memoria pico: 17.1 MiB en el caso más grande.
5. Con omega 1.0 (Gauss-Seidel), SOR necesitó muchas más iteraciones (1301 contra 125 en
   2D 32x32 y 790 contra 65 en 3D 16x16x16) y no alcanzó a converger en 2000 barridos en
   2D 64x64 ni en 3D 32x32x32. La relajación con omega 1.8 es la que hace viable el método
   en los casos grandes.
6. El error final es un poco mayor que el residuo final, porque el criterio de parada
   controla el residuo y no el error. Un error de 1e-5 no cambia la segmentación con
   umbral 0.5.
7. Son solo cinco fantomas sintéticos y omega 1.8 no se ajustó para cada tamaño. No se
   generaliza una relación entre tamaño, iteraciones y omega óptimo; debe confirmarse con
   los sistemas reales que construya Traducción.

## Resultados medidos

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
