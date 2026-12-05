"""Registro de SOR por tamaño (PF-02): iteraciones, error final y tiempo de procesamiento.

Uso, desde la raíz del repositorio y con el entorno activado:

    python -m scripts.registro_sor

Imprime la tabla en pantalla; con ``--salida archivo.md`` también la guarda en ese archivo.

Casos: el fantoma FX-05 en 3D (8, 16 y 32 de lado) y su versión 2D (32 y 64 de lado).
Se resuelve con omega = 1.8, el valor elegido en MT-08. Parámetros fijos: x0 = 0,
rtol = 1e-6, atol = 1e-10, máximo 2000 barridos y orden creciente de filas. Con omega 1.8
cada caso se ejecuta una vez de calentamiento, en la que también se mide la memoria pico con
tracemalloc (solo memoria de Python), y tres veces medidas; se informa la mediana y el
rango del tiempo del solver.

Como referencia, cada caso se resuelve también una vez con omega = 1.0 (Gauss-Seidel con la
misma implementación), sin calentamiento ni memoria, para que el registro no tarde demasiado.

La referencia spsolve solo se usa para medir el error, nunca dentro de la capa 4.
"""

import argparse
import platform
import tracemalloc
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import numpy as np
import scipy
from numpy.typing import NDArray
from scipy.sparse.linalg import spsolve

from capa_4_metodos.api_publica import resolver_sor
from contratos.resultados import SolverResult
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig, SolverMethod
from tests.apoyo.sistemas_3d import CasoRandomWalker3D, caso_fantoma_2d, caso_fantoma_fx05

OMEGA = 1.8
OMEGA_REFERENCIA = 1.0
REPETICIONES = 3
MAXIMO = 2000

CASOS: tuple[tuple[str, Callable[[], CasoRandomWalker3D]], ...] = (
    ("2D 32x32", lambda: caso_fantoma_2d(32)),
    ("2D 64x64", lambda: caso_fantoma_2d(64)),
    ("3D 8x8x8", lambda: caso_fantoma_fx05(8)),
    ("3D 16x16x16", lambda: caso_fantoma_fx05(16)),
    ("3D 32x32x32", lambda: caso_fantoma_fx05(32)),
)


@dataclass(frozen=True, slots=True)
class Registro:
    """Lo que se registra de una configuración (caso + omega)."""

    caso: str
    voxeles: int
    semillas: int
    n: int
    nnz: int
    omega: float
    estado: str
    iteraciones: int
    residuo_inicial: float | None
    residuo_final: float | None
    umbral: float
    error_final: float | None
    tiempos: tuple[float, ...]
    memoria_pico_mib: float | None

    def fila(self) -> str:
        tiempo = f"{median(self.tiempos):.4f} ({min(self.tiempos):.4f} a {max(self.tiempos):.4f})"
        error = "-" if self.error_final is None else f"{self.error_final:.1e}"
        residuo = "-" if self.residuo_final is None else f"{self.residuo_final:.2e}"
        memoria = "-" if self.memoria_pico_mib is None else f"{self.memoria_pico_mib:.1f}"
        return (
            f"| {self.caso} | {self.n} | {self.nnz} | {self.omega} | {self.estado} | "
            f"{self.iteraciones} | {residuo} | {self.umbral:.2e} | {error} | {tiempo} | "
            f"{memoria} |"
        )


def _resolver(sistema: LinearSystem, omega: float, max_iterations: int) -> SolverResult:
    config = SolverConfig(method=SolverMethod.SOR, omega=omega, max_iterations=max_iterations)
    return resolver_sor(sistema, config)


@dataclass(frozen=True, slots=True)
class Medicion:
    """Cómo se mide: repeticiones medidas, máximo de barridos y si hay calentamiento.

    Con ``calentar`` se hace antes una ejecución de calentamiento bajo tracemalloc para
    medir la memoria pico; sin él, la memoria queda sin medir.
    """

    repeticiones: int = REPETICIONES
    max_iterations: int = MAXIMO
    calentar: bool = True


def registrar(
    nombre: str, caso: CasoRandomWalker3D, omega: float, medicion: Medicion = Medicion()
) -> Registro:
    """Ejecuta SOR según ``medicion`` y devuelve lo registrado."""
    sistema = caso.sistema
    repeticiones, max_iterations = medicion.repeticiones, medicion.max_iterations
    pico: float | None = None
    previas = []
    if medicion.calentar:
        tracemalloc.start()
        previas.append(_resolver(sistema, omega, max_iterations))
        pico = tracemalloc.get_traced_memory()[1] / 2**20
        tracemalloc.stop()
    corridas = [_resolver(sistema, omega, max_iterations) for _ in range(repeticiones)]
    resultado = corridas[0]
    for otra in (*previas, *corridas[1:]):
        if otra.residual_history != resultado.residual_history:
            raise RuntimeError("SOR no dio el mismo resultado en todas las repeticiones")
    error = None
    if resultado.solution is not None:
        referencia: NDArray[np.float64] = np.asarray(spsolve(sistema.A.tocsc(), sistema.b))
        error = float(np.max(np.abs(resultado.solution - referencia)))
    return Registro(
        caso=nombre,
        voxeles=int(np.prod(caso.forma)),
        semillas=int(caso.semillas_tumor.sum() + caso.semillas_fondo.sum()),
        n=sistema.n,
        nnz=sistema.A.nnz,
        omega=omega,
        estado=resultado.status.value,
        iteraciones=resultado.iterations,
        residuo_inicial=resultado.initial_residual,
        residuo_final=resultado.final_residual,
        umbral=resultado.stopping_threshold,
        error_final=error,
        tiempos=tuple(c.elapsed_seconds for c in corridas),
        memoria_pico_mib=pico,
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
        "creciente de filas. Fantomas con beta = ln(100).",
        f"Omega {OMEGA}: tiempo del solver como mediana y rango de {REPETICIONES} medidas tras "
        "un calentamiento; memoria pico de tracemalloc en el calentamiento (solo Python).",
        f"Omega {OMEGA_REFERENCIA} (referencia): una sola medida, sin memoria.",
        "",
        "| Caso | n | nnz | omega | estado | iteraciones | residuo final | umbral | "
        "error final | tiempo (s), mediana (rango) | memoria (MiB) |",
        "| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for nombre, construir in CASOS:
        caso = construir()
        lineas.append(registrar(nombre, caso, OMEGA).fila())
        print(lineas[-1], flush=True)
        una_medida = Medicion(repeticiones=1, calentar=False)
        referencia = registrar(nombre, caso, OMEGA_REFERENCIA, una_medida)
        lineas.append(referencia.fila())
        print(lineas[-1], flush=True)
    texto = "\n".join(lineas)
    if args.salida:
        args.salida.write_text(texto + "\n", encoding="utf-8")
    print()
    print(texto)


if __name__ == "__main__":
    main()
