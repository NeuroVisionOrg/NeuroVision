"""Transporte del diagnostico SOR v2, sin publicar el vector solucion."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from capa_2_control.api.dto_entrada import (
    NonNegativeFloat,
    Omega,
    PositiveInt,
    RequestDTO,
    SolverParameters,
)
from contratos.resultados import SolverResult, SolverStatus, validar_coherencia_parada
from contratos.solver import SolverMethod

type NonNegativeInt = Annotated[int, Field(ge=0, strict=True)]
type PositiveFloat = Annotated[float, Field(gt=0, strict=True)]
type Initialization = Annotated[str, Field(pattern=r"^(zero|provided)$")]
type FailureCode = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]*$")]


class SolverDiagnosticDTO(RequestDTO):
    """Evidencia numerica publicada; no acredita la exactitud de una solucion.

    Las verificaciones de coherencia son de transporte, no calculos de SOR.
    No usar este modelo aislado para aceptar un snapshot de un cliente.
    """

    method: SolverMethod
    status: SolverStatus
    iterations: NonNegativeInt
    sweeps: NonNegativeInt
    initial_residual: NonNegativeFloat | None
    final_residual: NonNegativeFloat | None
    residual_history: tuple[NonNegativeFloat, ...]
    elapsed_seconds: NonNegativeFloat
    omega_used: Omega
    rtol: NonNegativeFloat
    atol: NonNegativeFloat
    max_iterations: PositiveInt
    stopping_threshold: PositiveFloat
    initialization: Initialization
    failure_code: FailureCode | None
    failed_at_sweep: PositiveInt | None

    @model_validator(mode="after")
    def validar_diagnostico(self) -> Self:
        SolverParameters(
            omega=self.omega_used,
            rtol=self.rtol,
            atol=self.atol,
            max_iterations=self.max_iterations,
        )
        if self.iterations != self.sweeps or self.iterations > self.max_iterations:
            raise ValueError("recuento de barridos incoherente")
        self._validar_historial()
        validar_coherencia_parada(
            self.residual_history,
            initialization=self.initialization,
            rtol=self.rtol,
            atol=self.atol,
            stopping_threshold=self.stopping_threshold,
        )
        self._validar_estado()
        return self

    def _validar_historial(self) -> None:
        if not self.residual_history:
            if (
                self.status != SolverStatus.NUMERICAL_FAILURE
                or self.iterations != 0
                or self.initial_residual is not None
                or self.final_residual is not None
                or self.failed_at_sweep is not None
            ):
                raise ValueError("historial vacio incompatible con el diagnostico")
            return
        if len(self.residual_history) != self.iterations + 1:
            raise ValueError("longitud de historial incoherente")
        if (
            self.initial_residual != self.residual_history[0]
            or self.final_residual != self.residual_history[-1]
        ):
            raise ValueError("extremos del historial incoherentes")

    def _validar_estado(self) -> None:
        if self.status == SolverStatus.NUMERICAL_FAILURE:
            self._validar_fallo()
            return
        if self.failure_code is not None or self.failed_at_sweep is not None:
            raise ValueError("detalles de fallo sin estado NUMERICAL_FAILURE")
        if self.final_residual is None:
            raise ValueError("falta el residuo final")
        if self.status == SolverStatus.CONVERGED:
            if self.final_residual > self.stopping_threshold:
                raise ValueError("residuo final superior al umbral de parada")
        elif (
            self.iterations != self.max_iterations or self.final_residual <= self.stopping_threshold
        ):
            raise ValueError("MAX_ITERATIONS incoherente con el criterio de parada")

    def _validar_fallo(self) -> None:
        if self.failure_code is None:
            raise ValueError("NUMERICAL_FAILURE requiere un codigo de fallo")
        if not self.residual_history:
            return
        if (
            self.failed_at_sweep is None
            or self.failed_at_sweep != self.iterations + 1
            or self.failed_at_sweep > self.max_iterations
            or self.residual_history[-1] <= self.stopping_threshold
        ):
            raise ValueError("barrido fallido incompatible con el historial")


def a_dto_solver(result: SolverResult) -> SolverDiagnosticDTO:
    """Copia solo campos publicos, sin recalcular residuos ni inventar valores."""
    return SolverDiagnosticDTO(
        method=result.method,
        status=result.status,
        iterations=result.iterations,
        sweeps=result.sweeps,
        initial_residual=result.initial_residual,
        final_residual=result.final_residual,
        residual_history=result.residual_history,
        elapsed_seconds=result.elapsed_seconds,
        omega_used=result.omega_used,
        rtol=result.rtol,
        atol=result.atol,
        max_iterations=result.max_iterations,
        stopping_threshold=result.stopping_threshold,
        initialization=result.initialization,
        failure_code=result.failure_code,
        failed_at_sweep=result.failed_at_sweep,
    )
