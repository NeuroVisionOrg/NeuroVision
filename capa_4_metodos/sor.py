"""Método SOR, único solucionador de NeuroVision.

Sigue ``docs/modelo_matematico.md`` (sección 6) y el contrato C-03 de ``docs/contratos.md``:
recorre las filas en orden creciente, actualiza cada incógnita en sitio usando los valores
ya actualizados y calcula el residuo verdadero antes del primer barrido y después de cada
barrido completo. No conoce imágenes, semillas ni HTTP: solo recibe ``A``, ``b`` y la
configuración.

Códigos de fallo (``SolverResult.failure_code``), todos con estado NUMERICAL_FAILURE:

- ``NONFINITE_INITIAL_RESIDUAL``: el residuo de la aproximación inicial no es finito.
- ``NONFINITE_ITERATE``: una actualización de ``x_i`` dentro de un barrido no es finita.
- ``NONFINITE_RESIDUAL``: el residuo calculado después de un barrido no es finito.
"""

from dataclasses import dataclass, field
from math import isfinite
from time import perf_counter

import numpy as np
from numpy.typing import NDArray

from capa_4_metodos.residuo import norma_residuo, umbral_parada
from contratos.resultados import SolverResult, SolverStatus
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig

FALLO_RESIDUO_INICIAL = "NONFINITE_INITIAL_RESIDUAL"
FALLO_ITERADO = "NONFINITE_ITERATE"
FALLO_RESIDUO = "NONFINITE_RESIDUAL"


class FilasCSR:
    """Copia de ``A`` y ``b`` en listas de Python para recorrerlas fila por fila.

    Recorrer listas es más rápido que indexar arreglos de NumPy elemento a elemento.
    Se copian los datos, de modo que el sistema original nunca se modifica.
    """

    def __init__(self, sistema: LinearSystem) -> None:
        self.inicio_fila = sistema.A.indptr.tolist()
        self.columnas = sistema.A.indices.tolist()
        self.valores = sistema.A.data.tolist()
        self.diagonal = sistema.A.diagonal().tolist()
        self.b = sistema.b.tolist()

    def barrido(self, x: list[float], omega: float) -> bool:
        """Aplica un barrido de SOR sobre ``x``, en sitio y en orden creciente de filas.

        x_i <- (1 - w) x_i + w * ((b_i - suma de a_ij x_j con j distinto de i) / a_ii)

        Devuelve ``False`` en cuanto una actualización no es finita; el barrido se detiene
        ahí y no se cuenta como evaluado.
        """
        for i in range(len(x)):
            suma = 0.0
            for k in range(self.inicio_fila[i], self.inicio_fila[i + 1]):
                j = self.columnas[k]
                if j != i:
                    suma += self.valores[k] * x[j]
            # Primero se divide entre a_ii y después se multiplica por omega: así el valor
            # intermedio no desborda cuando b_i - suma y a_ii son ambos enormes (MT-AUD-05).
            gauss_seidel = (self.b[i] - suma) / self.diagonal[i]
            nuevo = (1 - omega) * x[i] + omega * gauss_seidel
            if not isfinite(nuevo):
                return False
            x[i] = nuevo
        return True


def aplicar_barrido(
    sistema: LinearSystem, x: NDArray[np.float64], omega: float
) -> NDArray[np.float64]:
    """Auxiliar de pruebas: resultado de un barrido de SOR, sin modificar ``x``.

    No forma parte de la API pública; permite comprobar el orden secuencial (MT-02) sin
    exponer una solución no convergida en ``SolverResult``.
    """
    actual = x.tolist()
    if not FilasCSR(sistema).barrido(actual, omega):
        raise ArithmeticError("el barrido produjo un valor no finito")
    return np.array(actual, dtype=np.float64)


@dataclass(slots=True)
class _Registro:
    """Evidencia acumulada durante una ejecución."""

    historial: list[float] = field(default_factory=list)
    estado: SolverStatus = SolverStatus.MAX_ITERATIONS
    solucion: NDArray[np.float64] | None = None
    codigo_fallo: str | None = None
    barrido_fallido: int | None = None

    def convergio(self, x: NDArray[np.float64]) -> "_Registro":
        self.estado = SolverStatus.CONVERGED
        self.solucion = x.copy()
        return self

    def fallo(self, codigo: str) -> "_Registro":
        self.estado = SolverStatus.NUMERICAL_FAILURE
        self.codigo_fallo = codigo
        if self.historial:
            # El historial tiene r0 más un valor por barrido: el siguiente es el fallido.
            self.barrido_fallido = len(self.historial)
        return self


def _iterar(
    sistema: LinearSystem, config: SolverConfig, tau: float, x0: NDArray[np.float64]
) -> _Registro:
    registro = _Registro()
    r0 = norma_residuo(sistema, x0)
    if not isfinite(r0):
        return registro.fallo(FALLO_RESIDUO_INICIAL)
    registro.historial.append(r0)
    if r0 <= tau:
        return registro.convergio(x0)
    filas = FilasCSR(sistema)
    x = x0.tolist()
    for _ in range(config.max_iterations):
        if not filas.barrido(x, config.omega):
            return registro.fallo(FALLO_ITERADO)
        vector = np.array(x, dtype=np.float64)
        residuo = norma_residuo(sistema, vector)
        if not isfinite(residuo):
            return registro.fallo(FALLO_RESIDUO)
        registro.historial.append(residuo)
        if residuo <= tau:
            return registro.convergio(vector)
    return registro


def resolver_sor(system: LinearSystem, config: SolverConfig) -> SolverResult:
    """Resuelve ``Ax = b`` con SOR y devuelve la evidencia completa de la ejecución.

    Una configuración inválida para este sistema (``x0`` de otra longitud o umbral de
    parada nulo) lanza ``InvalidSolverConfigError`` antes de iterar. No modifica ``A``,
    ``b`` ni ``x0``.
    """
    tau = umbral_parada(system, config.rtol, config.atol)
    config.validar_para_sistema(system, tau)
    x0 = np.zeros(system.n, dtype=np.float64) if config.x0 is None else config.x0.copy()
    inicio = perf_counter()
    with np.errstate(all="ignore"):
        registro = _iterar(system, config, tau, x0)
    duracion = perf_counter() - inicio
    historial = registro.historial
    iteraciones = max(len(historial) - 1, 0)
    resultado = SolverResult(
        method=config.method,
        status=registro.estado,
        solution=registro.solucion,
        iterations=iteraciones,
        sweeps=iteraciones,
        initial_residual=historial[0] if historial else None,
        final_residual=historial[-1] if historial else None,
        residual_history=tuple(historial),
        elapsed_seconds=duracion,
        omega_used=config.omega,
        rtol=config.rtol,
        atol=config.atol,
        max_iterations=config.max_iterations,
        stopping_threshold=tau,
        initialization="zero" if config.x0 is None else "provided",
        failure_code=registro.codigo_fallo,
        failed_at_sweep=registro.barrido_fallido,
    )
    resultado.validar_para_sistema(system)
    return resultado
