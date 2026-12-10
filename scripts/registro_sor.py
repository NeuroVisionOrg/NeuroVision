"""Registro de SOR por tamaño (PF-02): iteraciones, error final y tiempo de procesamiento.

Uso, desde la raíz del repositorio y con el entorno activado:

    python -m scripts.registro_sor

Imprime la tabla en pantalla; con ``--salida archivo.md`` también la guarda en ese archivo.

Casos: variantes experimentales de FX-05 en 3D (8, 16 y 32 de lado)
y su versión 2D (32 y 64 de lado).
Se resuelve con omega = 1.8, un valor experimental de MT-08. Parámetros fijos: x0 = 0,
rtol = 1e-6, atol = 1e-10, máximo 2000 barridos y orden creciente de filas. Con omega 1.8
cada caso se ejecuta una vez de calentamiento, en la que también se mide la memoria pico con
tracemalloc (memoria rastreada, no RSS total), y tres veces medidas; se informa la mediana y el
rango del tiempo del solver.

Como referencia, cada caso se resuelve también una vez con omega = 1.0 (Gauss-Seidel con la
misma implementación), sin calentamiento ni memoria, para que el registro no tarde demasiado.

La referencia spsolve solo se usa para medir el error, nunca dentro de la capa 4.
"""

import argparse
import json
import os
import platform
import tracemalloc
from collections.abc import Callable
from dataclasses import asdict, dataclass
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
from tests.apoyo.sistemas_3d import CasoRandomWalker3D, caso_fantoma_2d, caso_fantoma_fx05_variante

OMEGA = 1.8
OMEGA_REFERENCIA = 1.0
REPETICIONES = 3
MAXIMO = 2000
RTOL = 1e-6
ATOL = 1e-10
UMBRAL_MASCARA = 0.5

CASOS: tuple[tuple[str, Callable[[], CasoRandomWalker3D]], ...] = (
    ("FX-05-V 2D 32x32", lambda: caso_fantoma_2d(32)),
    ("FX-05-V 2D 64x64", lambda: caso_fantoma_2d(64)),
    ("FX-05-V 3D 8x8x8", lambda: caso_fantoma_fx05_variante(8)),
    ("FX-05-V 3D 16x16x16", lambda: caso_fantoma_fx05_variante(16)),
    ("FX-05-V 3D 32x32x32", lambda: caso_fantoma_fx05_variante(32)),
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
    discrepancias_mascara: int | None
    margen_minimo: float | None
    tiempos: tuple[float, ...]
    memoria_pico_mib: float | None

    def fila(self) -> str:
        tiempo = f"{median(self.tiempos):.4f} ({min(self.tiempos):.4f} a {max(self.tiempos):.4f})"
        error = "-" if self.error_final is None else f"{self.error_final:.1e}"
        residuo = "-" if self.residuo_final is None else f"{self.residuo_final:.2e}"
        memoria = "-" if self.memoria_pico_mib is None else f"{self.memoria_pico_mib:.1f}"
        discrepancias = (
            "-" if self.discrepancias_mascara is None else str(self.discrepancias_mascara)
        )
        margen = "-" if self.margen_minimo is None else f"{self.margen_minimo:.2e}"
        return (
            f"| {self.caso} | {self.voxeles} | {self.semillas} | {self.n} | "
            f"{self.nnz} | {self.omega} | {self.estado} | {self.iteraciones} | "
            f"{residuo} | {self.umbral:.2e} | {error} | {discrepancias} | "
            f"{margen} | {tiempo} | {memoria} |"
        )


def _resolver(sistema: LinearSystem, omega: float, max_iterations: int) -> SolverResult:
    config = SolverConfig(
        method=SolverMethod.SOR,
        omega=omega,
        rtol=RTOL,
        atol=ATOL,
        max_iterations=max_iterations,
    )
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


def _comparar_soluciones(
    caso: CasoRandomWalker3D,
    aproximacion: NDArray[np.float64],
    referencia: NDArray[np.float64],
) -> tuple[float, int, float]:
    """Compara soluciones y clasificaciones en el dominio completo."""
    if aproximacion.shape != referencia.shape or referencia.shape != caso.sistema.b.shape:
        raise ValueError("soluciones de dimensiones incompatibles")
    if not np.all(np.isfinite(referencia)) or not np.all(np.isfinite(aproximacion)):
        raise ValueError("soluciones no finitas")

    error = float(np.max(np.abs(aproximacion - referencia)))

    mascara_sor = caso.reconstruir(aproximacion) >= UMBRAL_MASCARA
    mascara_ref = caso.reconstruir(referencia) >= UMBRAL_MASCARA

    discrepancias = int(np.count_nonzero(mascara_sor != mascara_ref))
    margen = float(np.min(np.abs(referencia - UMBRAL_MASCARA)))

    return error, discrepancias, margen


def registrar(
    nombre: str, caso: CasoRandomWalker3D, omega: float, medicion: Medicion = Medicion()
) -> Registro:
    """Ejecuta SOR y registra los resultados sin ocultar fallos."""
    sistema = caso.sistema
    repeticiones, max_iterations = medicion.repeticiones, medicion.max_iterations

    if repeticiones < 1:
        raise ValueError("se requiere al menos una repeticion")

    pico: float | None = None
    previas = []

    if medicion.calentar:
        if tracemalloc.is_tracing():
            raise RuntimeError("ya existe una medicion de memoria activa")
        tracemalloc.start()
        try:
            previas.append(_resolver(sistema, omega, max_iterations))
            pico = tracemalloc.get_traced_memory()[1] / 2**20
        finally:
            tracemalloc.stop()

    corridas = [_resolver(sistema, omega, max_iterations) for _ in range(repeticiones)]
    resultado = corridas[0]

    for otra in (*previas, *corridas[1:]):
        if (
            otra.status != resultado.status
            or otra.residual_history != resultado.residual_history
            or not np.array_equal(otra.solution, resultado.solution)
        ):
            raise RuntimeError("SOR no dio el mismo resultado en todas las repeticiones")

    error = None
    discrepancias = None
    margen = None

    if resultado.solution is not None:
        referencia = np.asarray(spsolve(sistema.A.tocsc(), sistema.b), dtype=np.float64)
        error, discrepancias, margen = _comparar_soluciones(caso, resultado.solution, referencia)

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
        discrepancias_mascara=discrepancias,
        margen_minimo=margen,
        tiempos=tuple(c.elapsed_seconds for c in corridas),
        memoria_pico_mib=pico,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path)
    parser.add_argument("--salida-json", type=Path)
    args = parser.parse_args()

    entorno = {
        "plataforma": platform.platform(),
        "arquitectura": platform.machine(),
        "procesador": platform.processor() or "no informado",
        "cpu_logicas": os.cpu_count(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "scipy": scipy.__version__,
    }

    configuracion = {
        "x0": "cero",
        "rtol": RTOL,
        "atol": ATOL,
        "max_iterations": MAXIMO,
        "orden": "filas crecientes",
        "beta": "ln(100)",
        "umbral_mascara": UMBRAL_MASCARA,
        "omega": OMEGA,
        "omega_referencia": OMEGA_REFERENCIA,
        "repeticiones": REPETICIONES,
        "dominio": "experimento aislado de metodos",
    }

    lineas = [
        "## Resultados medidos",
        "",
        "Entorno: " + ", ".join(f"{k}={v}" for k, v in entorno.items()),
        "",
        f"Configuracion: {configuracion}",
        "",
        "Fantomas experimentales: variantes de FX-05.",
        "Error: norma infinito frente a spsolve; residuo: norma 2.",
        "Discrepancias: elementos de las mascaras completas que difieren a umbral 0.5.",
        "Margen: distancia minima de las probabilidades de referencia al umbral.",
        f"Omega {OMEGA}: mediana y rango de {REPETICIONES} medidas tras calentamiento.",
        "Memoria: pico rastreado por tracemalloc, no RSS ni toda la memoria nativa.",
        f"Omega {OMEGA_REFERENCIA}: una medida, sin calentamiento ni memoria.",
        "",
        "| Caso | N | semillas | n | nnz | omega | estado | barridos | "
        "residuo final | umbral | error infinito | discrepancias | margen | "
        "tiempo (s), mediana (rango) | memoria (MiB) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | "
        "---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    registros = []

    for nombre, construir in CASOS:
        caso = construir()
        for omega, medicion in (
            (OMEGA, Medicion()),
            (OMEGA_REFERENCIA, Medicion(repeticiones=1, calentar=False)),
        ):
            registro = registrar(nombre, caso, omega, medicion)
            registros.append(registro)
            lineas.append(registro.fila())
            print(lineas[-1], flush=True)

    texto = "\n".join(lineas)

    if args.salida:
        args.salida.write_text(texto + "\n", encoding="utf-8")

    if args.salida_json:
        evidencia = {
            "entorno": entorno,
            "configuracion": configuracion,
            "registros": [asdict(registro) for registro in registros],
        }
        args.salida_json.write_text(
            json.dumps(evidencia, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )

    print()
    print(texto)


if __name__ == "__main__":
    main()
