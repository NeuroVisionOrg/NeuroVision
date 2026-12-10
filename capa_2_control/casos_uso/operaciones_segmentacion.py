"""Puertos de coordinacion de Control para el caso de uso de segmentacion."""

from typing import Protocol

from capa_2_control.casos_uso.previsualizacion import PreviewOperations
from contratos.datos import DecodedData
from contratos.reconstruccion import (
    ModelConfig,
    PreparedROI,
    ReconstructionContext,
    SystemBuildResult,
)
from contratos.resultados import SolverResult
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult
from contratos.seleccion import Selection
from contratos.servicios import ExportResult, MeshResult
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig


class TranslationOperations(PreviewOperations, Protocol):
    """Traduccion prepara, construye y reconstruye; no ejecuta SOR."""

    def preparar_roi(self, data: DecodedData, selection: Selection) -> PreparedROI: ...

    def construir_sistema(
        self, prepared: PreparedROI, model_config: ModelConfig
    ) -> SystemBuildResult: ...

    def reconstruir(
        self, context: ReconstructionContext, result: SolverResult
    ) -> SegmentationResult | VolumeSegmentationResult: ...


class NumericalOperations(Protocol):
    """Metodos recibe el mismo contrato algebraico para 2D y 3D."""

    def resolver_sor(self, system: LinearSystem, config: SolverConfig) -> SolverResult: ...


class ServiceOperations(Protocol):
    """Servicios consume resultados, sin resolver ni reconstruir."""

    def generar_malla(self, result: VolumeSegmentationResult) -> MeshResult: ...

    def generar_grafica(self, result: SolverResult) -> ExportResult | None: ...
