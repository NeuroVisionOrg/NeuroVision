"""Experimento MT-08: efecto de omega en SOR sobre sistemas analíticos y sintéticos.

Uso, desde la raíz del repositorio y con el entorno activado:

    python -m scripts.experimento_omega_sor

Imprime la tabla en pantalla; con ``--salida archivo.md`` también la guarda en ese archivo.

Solo cambia omega. Se mantienen fijos A, b, x0 = 0, rtol = 1e-6, atol = 1e-10, máximo de
2000 barridos y el orden de filas. Cada configuración se ejecuta una vez de calentamiento
y cinco veces medidas; se informa la mediana y el rango del tiempo. La referencia
(analítica o spsolve) solo se usa para medir el error, nunca dentro de la capa 4.
"""

import argparse
import platform
from collections.abc import Callable
from pathlib import Path
from statistics import median

import numpy as np
import scipy
from numpy.typing import NDArray
from scipy.sparse.linalg import spsolve

from capa_4_metodos.api_publica import resolver_sor
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig, SolverMethod
from tests.apoyo.sistemas_3d import caso_tumor_esferico, sistema_fx01, sistema_fx02

OMEGAS = (0.8, 1.0, 1.2, 1.5, 1.8, 1.9)
REPETICIONES = 5


def _referencia_spsolve(sistema: LinearSystem) -> NDArray[np.float64]:
    return np.asarray(spsolve(sistema.A.tocsc(), sistema.b), dtype=np.float64)


SISTEMAS: tuple[tuple[str, Callable[[], LinearSystem], Callable[[LinearSystem], NDArray]], ...] = (
    ("FX-01", sistema_fx01, lambda _: np.array([1 / 3, 2 / 3])),
    ("FX-02", sistema_fx02, lambda _: np.array([1 / 6] * 4 + [5 / 6] * 4)),
    ("Esfera 12x12x12", lambda: caso_tumor_esferico(lado=12).sistema, _referencia_spsolve),
    ("Esfera 24x24x24", lambda: caso_tumor_esferico(lado=24).sistema, _referencia_spsolve),
)


def _fila(nombre: str, sistema: LinearSystem, omega: float, exacta: NDArray) -> str:
    config = SolverConfig(method=SolverMethod.SOR, omega=omega)
    resolver_sor(sistema, config)
    corridas = [resolver_sor(sistema, config) for _ in range(REPETICIONES)]
    resultado = corridas[0]
    tiempos = [c.elapsed_seconds for c in corridas]
    error = "-"
    if resultado.solution is not None:
        error = f"{np.max(np.abs(resultado.solution - exacta)):.1e}"
    return (
        f"| {nombre} | {sistema.n} | {sistema.A.nnz} | {omega} | {resultado.status.value} | "
        f"{resultado.sweeps} | {resultado.final_residual:.2e} | {error} | "
        f"{median(tiempos):.4f} ({min(tiempos):.4f} a {max(tiempos):.4f}) |"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path)
    args = parser.parse_args()
    lineas = [
        "## Resultados medidos",
        "",
        f"Entorno: {platform.platform()}, {platform.machine()}. Python "
        f"{platform.python_version()}, NumPy {np.__version__}, SciPy {scipy.__version__}.",
        "",
        "Configuración común: x0 = 0, rtol = 1e-6, atol = 1e-10, máximo 2000 barridos, orden "
        "creciente de filas. Esferas: beta = 90, ruido 0.05, semilla aleatoria 7.",
        f"Tiempo: mediana y rango de {REPETICIONES} medidas tras un calentamiento.",
        "",
        "| Sistema | n | nnz | omega | estado | barridos | residuo | error | "
        "tiempo (s), mediana (rango) |",
        "| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |",
    ]
    for nombre, construir, referencia in SISTEMAS:
        sistema = construir()
        exacta = referencia(sistema)
        lineas.extend(_fila(nombre, sistema, omega, exacta) for omega in OMEGAS)
    texto = "\n".join(lineas)
    if args.salida:
        args.salida.write_text(texto + "\n", encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main()
