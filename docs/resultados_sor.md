# Resultados de SOR: convergencia y elección de omega (MT-08)

Experimento P1 del plan de pruebas. Usa sistemas analíticos (FX-01 y FX-02) y dos tamaños
de la esfera sintética del generador de pruebas. No son resonancias reales.

Reproducir desde la raíz del repositorio:

```bash
python -m scripts.experimento_omega_sor
```

El script imprime la tabla de la sección Resultados medidos.

El número de barridos no depende del equipo; los tiempos sí.

## Conclusiones

1. SOR convergió en las 24 ejecuciones, con el residuo por debajo del umbral en todas. Es
   coherente con la teoría: A es simétrica definida positiva y 0 < omega < 2. Esto no
   garantiza rapidez ni precisión clínica.
2. En los sistemas pequeños (FX-01 y FX-02) el mejor omega fue 1.2, con 10 barridos.
3. En la esfera de 12x12x12, omega 1.5 y 1.8 empataron en 65 barridos, con tiempos casi
   iguales. Con 1.8 el error frente a la referencia fue menor.
4. En la esfera de 24x24x24 el menor número de barridos fue con omega 1.8: 65, frente a 71
   con 1.5 y 228 con 1.0. Los tiempos de 1.5 y 1.8 fueron parecidos y sus rangos se
   solapan, así que la diferencia de tiempo entre ellos no es concluyente.
5. Omega 1.9 necesitó unas dos veces más barridos que 1.8 en todos los casos. El mayor
   omega no es el mejor.
6. En estos cuatro casos, el omega con menos barridos fue 1.2 en los sistemas pequeños y
   1.8 en la esfera de 24x24x24. Son solo cuatro sistemas sintéticos, así que no se
   generaliza una relación entre el tamaño y el mejor omega. Propuesta provisional: omega
   1.8 para volúmenes 3D del tamaño del piloto. No es un valor de producción: debe
   confirmarse con los sistemas reales que construya Traducción.

## Límites aritméticos conocidos

SOR trabaja en float64, cuyo mayor valor finito es cerca de 1.8e308 y cuyo menor valor
positivo es cerca de 4.9e-324. Se evitaron los desbordamientos que no son necesarios:

1. La norma del residuo y la de b se calculan escaladas por el mayor valor absoluto, así
   que sus cuadrados no desbordan ni se pierden como cero.
2. El umbral de parada se calcula escalado cuando ||b|| desborda pero rtol * ||b|| cabe en
   float64 (MT-AUD-06).
3. En cada actualización se divide entre a_ii antes de multiplicar por omega (MT-AUD-05).

Quedan límites que no se pueden quitar sin cambiar la aritmética:

1. Si el residuo verdadero es mayor que 1.8e308, no se puede registrar como número finito.
   Con x0 = 0 y ||b|| > 1.8e308 la ejecución termina en NUMERICAL_FAILURE con código
   NONFINITE_INITIAL_RESIDUAL. No se declara convergencia ni se inventa un residuo.
2. Si la suma de a_ij * x_j de una fila, o el producto A x del residuo, desborda aunque el
   resultado final cupiera, la ejecución termina en NUMERICAL_FAILURE (NONFINITE_ITERATE o
   NONFINITE_RESIDUAL).
3. Si rtol * ||b|| es menor que el menor positivo de float64 y atol = 0, el umbral efectivo
   es 0 y la configuración se rechaza antes de iterar.

Los sistemas de Random Walker normalizados tienen pesos entre 0 y 1 y probabilidades entre 0
y 1, así que estos límites quedan muy lejos de los casos reales del proyecto.

## Resultados medidos

Entorno: Windows-11-10.0.26200-SP0, AMD64. Python 3.13.3, NumPy 2.5.5, SciPy 1.18.1.

Configuración común: x0 = 0, rtol = 1e-6, atol = 1e-10, máximo 2000 barridos, orden creciente de filas. Esferas: beta = 90, ruido 0.05, semilla aleatoria 7.
Tiempo: mediana y rango de 5 medidas tras un calentamiento.

| Sistema | n | nnz | omega | estado | barridos | residuo | error | tiempo (s), mediana (rango) |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| FX-01 | 2 | 4 | 0.8 | CONVERGED | 19 | 7.95e-07 | 5.8e-07 | 0.0003 (0.0002 a 0.0003) |
| FX-01 | 2 | 4 | 1.0 | CONVERGED | 11 | 4.77e-07 | 3.2e-07 | 0.0002 (0.0001 a 0.0002) |
| FX-01 | 2 | 4 | 1.2 | CONVERGED | 10 | 2.61e-07 | 1.7e-07 | 0.0001 (0.0001 a 0.0001) |
| FX-01 | 2 | 4 | 1.5 | CONVERGED | 21 | 8.61e-07 | 4.2e-07 | 0.0002 (0.0002 a 0.0003) |
| FX-01 | 2 | 4 | 1.8 | CONVERGED | 62 | 8.67e-07 | 6.4e-07 | 0.0006 (0.0006 a 0.0007) |
| FX-01 | 2 | 4 | 1.9 | CONVERGED | 131 | 9.48e-07 | 6.9e-07 | 0.0011 (0.0011 a 0.0019) |
| FX-02 | 8 | 32 | 0.8 | CONVERGED | 32 | 1.52e-06 | 6.6e-07 | 0.0004 (0.0004 a 0.0004) |
| FX-02 | 8 | 32 | 1.0 | CONVERGED | 20 | 1.17e-06 | 5.2e-07 | 0.0003 (0.0003 a 0.0003) |
| FX-02 | 8 | 32 | 1.2 | CONVERGED | 10 | 1.14e-06 | 3.2e-07 | 0.0001 (0.0001 a 0.0001) |
| FX-02 | 8 | 32 | 1.5 | CONVERGED | 22 | 1.01e-06 | 3.9e-07 | 0.0003 (0.0003 a 0.0003) |
| FX-02 | 8 | 32 | 1.8 | CONVERGED | 63 | 1.73e-06 | 7.7e-07 | 0.0008 (0.0008 a 0.0008) |
| FX-02 | 8 | 32 | 1.9 | CONVERGED | 137 | 1.17e-06 | 4.6e-07 | 0.0018 (0.0016 a 0.0026) |
| Esfera 12x12x12 | 992 | 6320 | 0.8 | CONVERGED | 325 | 3.42e-06 | 4.0e-06 | 0.2721 (0.2453 a 0.2893) |
| Esfera 12x12x12 | 992 | 6320 | 1.0 | CONVERGED | 216 | 3.33e-06 | 4.0e-06 | 0.1786 (0.1768 a 0.2059) |
| Esfera 12x12x12 | 992 | 6320 | 1.2 | CONVERGED | 142 | 3.42e-06 | 4.1e-06 | 0.1123 (0.1068 a 0.1191) |
| Esfera 12x12x12 | 992 | 6320 | 1.5 | CONVERGED | 65 | 3.40e-06 | 3.5e-06 | 0.0503 (0.0483 a 0.0510) |
| Esfera 12x12x12 | 992 | 6320 | 1.8 | CONVERGED | 65 | 2.65e-06 | 5.5e-07 | 0.0497 (0.0486 a 0.0636) |
| Esfera 12x12x12 | 992 | 6320 | 1.9 | CONVERGED | 134 | 3.47e-06 | 1.2e-06 | 0.1025 (0.0996 a 0.1094) |
| Esfera 24x24x24 | 10512 | 70488 | 0.8 | CONVERGED | 343 | 1.49e-05 | 8.2e-06 | 3.0741 (3.0129 a 3.1018) |
| Esfera 24x24x24 | 10512 | 70488 | 1.0 | CONVERGED | 228 | 1.47e-05 | 8.5e-06 | 2.0277 (1.9998 a 2.0352) |
| Esfera 24x24x24 | 10512 | 70488 | 1.2 | CONVERGED | 151 | 1.42e-05 | 8.7e-06 | 1.3775 (1.3300 a 1.4938) |
| Esfera 24x24x24 | 10512 | 70488 | 1.5 | CONVERGED | 71 | 1.36e-05 | 8.5e-06 | 0.7184 (0.6651 a 0.7341) |
| Esfera 24x24x24 | 10512 | 70488 | 1.8 | CONVERGED | 65 | 1.26e-05 | 1.8e-06 | 0.7294 (0.5734 a 1.1372) |
| Esfera 24x24x24 | 10512 | 70488 | 1.9 | CONVERGED | 134 | 1.45e-05 | 1.4e-06 | 2.1311 (2.1033 a 2.1650) |
