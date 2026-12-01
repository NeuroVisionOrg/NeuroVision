"""Entradas de exportacion CSV/PNG sin HTTP ni vector solucion."""

from dataclasses import dataclass
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from contratos.geometria import InputMode, validar_forma
from contratos.reconstruccion import ModelConfig, NormalizationRecord
from contratos.resultados import SolverStatus
from contratos.seleccion import Selection
from contratos.servicios import MetricsResult
from contratos.solver import SolverMethod


@dataclass(frozen=True, slots=True, kw_only=True)
class NumericDiagnostic:
    """Diagnostico de un snapshot ya validado; nunca construir SolverResult ficticio."""

    method: SolverMethod
    status: SolverStatus
    iterations: int
    sweeps: int
    initial_residual: float | None
    final_residual: float | None
    residual_history: tuple[float, ...]
    elapsed_seconds: float
    omega_used: float
    rtol: float
    atol: float
    max_iterations: int
    stopping_threshold: float
    initialization: str
    failure_code: str | None
    failed_at_sweep: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class NumericExportData:
    """Resumen de ejecucion y metricas opcionales para el CSV de Servicios.

    El llamador valida estructura y coherencia del snapshot antes de proyectarlo.
    No prueba autenticidad. No incluye mascaras, referencia ni datos de imagen.
    Servicios conserva ausencias, escapa celdas de texto externas contra formulas
    y genera el CSV UTF-8 segun el contrato documentado, sin ejecutar SOR.
    """

    run_id: UUID
    system_id: str
    mode: InputMode
    preparation_version: str
    selection: Selection
    model: ModelConfig
    normalization: NormalizationRecord
    connectivity: int
    probability_atol: float
    diagnostic: NumericDiagnostic
    reconstruction_status: str
    metrics: MetricsResult | None = None


@dataclass(frozen=True, slots=True, eq=False, kw_only=True)
class ProcessedImageExportData:
    """Plano de vista y mascara local; Servicios genera la superposicion PNG.

    Ambos arreglos usan [fila, columna]. origin_xy ubica la mascara en la vista
    completa. En 3D slice_index es k global de trabajo (RAS+), nunca k local.
    La imagen de vista no es una intensidad fisica ni una imagen diagnostica.
    El servicio no debe mutar los arreglos recibidos.
    """

    run_id: UUID
    mode: InputMode
    preparation_version: str
    slice_index: int | None
    view: NDArray[np.uint8]
    mask: NDArray[np.bool_]
    boundary_mask: NDArray[np.bool_] | None
    origin_xy: tuple[int, int]

    def __post_init__(self) -> None:
        self._validar_identidad()
        self._validar_planos()

    def _validar_identidad(self) -> None:
        if not isinstance(self.run_id, UUID) or not self.preparation_version.strip():
            raise ValueError("identidad de exportacion invalida")
        if not isinstance(self.mode, InputMode):
            raise ValueError("modo de exportacion invalido")
        if self.mode == InputMode.TWO_D:
            if self.slice_index is not None or self.boundary_mask is None:
                raise ValueError("PNG 2D requiere contorno y no admite indice de corte")
        else:
            k = self.slice_index
            if k is None or type(k) is not int or k < 0:
                raise ValueError("PNG 3D requiere indice axial global no negativo")
            if self.boundary_mask is not None:
                raise ValueError("PNG 3D no dispone de contorno reconstruido")

    def _validar_planos(self) -> None:
        validar_forma(self.view.shape, 2)
        validar_forma(self.mask.shape, 2)
        if self.view.dtype != np.dtype("uint8") or self.mask.dtype != np.dtype("bool"):
            raise ValueError("tipos de vista o mascara incompatibles")
        x, y = self.origin_xy
        if any(type(v) is not int or v < 0 for v in (x, y)):
            raise ValueError("origen de mascara invalido")
        if (
            x + self.mask.shape[1] > self.view.shape[1]
            or y + self.mask.shape[0] > self.view.shape[0]
        ):
            raise ValueError("mascara excede el plano de vista")
        boundary = self.boundary_mask
        if boundary is not None and (
            boundary.shape != self.mask.shape or boundary.dtype != np.dtype("bool")
        ):
            raise ValueError("contorno incompatible con mascara")

    @property
    def filename(self) -> str:
        """Nombre canonico propuesto: identidad tecnica, sin nombres de origen."""
        suffix = "" if self.slice_index is None else f"-k{self.slice_index}"
        return f"segmentation-{self.run_id}{suffix}.png"
