"""Composicion HTTP; no crea implementaciones de las capas especializadas."""

from fastapi import FastAPI

from capa_2_control.api.errores import registrar_errores
from capa_2_control.api.evaluacion import ConfiguracionEvaluacionHTTP, crear_router_evaluacion
from capa_2_control.api.exportacion import ConfiguracionExportacionHTTP, crear_router_exportacion
from capa_2_control.api.frontera_http import HTTPBoundary
from capa_2_control.api.health import router as health_router
from capa_2_control.api.previsualizacion import crear_router_preview
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP, crear_router_segmentacion
from capa_2_control.casos_uso.previsualizacion import PreviewOperations
from capa_2_control.recursos import ProcessingCapacity, ResourceLimits


def _traduccion_comun(*candidates: PreviewOperations | None) -> PreviewOperations | None:
    selected: PreviewOperations | None = None
    for candidate in candidates:
        if candidate is None:
            continue
        if selected is not None and selected is not candidate:
            raise ValueError("las operaciones requieren la misma Traduccion")
        selected = candidate
    return selected


def create_app(
    limits: ResourceLimits | None = None,
    *,
    translation: PreviewOperations | None = None,
    segmentation: ConfiguracionSegmentacionHTTP | None = None,
    evaluation: ConfiguracionEvaluacionHTTP | None = None,
    exportation: ConfiguracionExportacionHTTP | None = None,
) -> FastAPI:
    """Publica solo operaciones configuradas; las rutas comparten cupo por app."""
    if limits is None and any(
        operation is not None for operation in (translation, segmentation, evaluation, exportation)
    ):
        raise ValueError("las operaciones requieren limites explicitos")
    translation = _traduccion_comun(
        translation,
        segmentation.operaciones.translation if segmentation is not None else None,
        evaluation.operaciones.translation if evaluation is not None else None,
        exportation.processed.translation if exportation is not None else None,
    )
    app = FastAPI(title="NeuroVision", version="0.1.0")
    registrar_errores(app)
    app.add_middleware(HTTPBoundary, limits=limits)
    app.include_router(health_router, prefix="/api/v1")
    if limits is not None:
        capacity = ProcessingCapacity(limits)
        if translation is not None:
            app.include_router(
                crear_router_preview(limits, translation, capacity=capacity), prefix="/api/v1"
            )
        if segmentation is not None:
            app.include_router(
                crear_router_segmentacion(limits, segmentation, capacity), prefix="/api/v1"
            )
        if evaluation is not None:
            app.include_router(
                crear_router_evaluacion(limits, evaluation, capacity), prefix="/api/v1"
            )
        if exportation is not None:
            app.include_router(
                crear_router_exportacion(limits, exportation, capacity), prefix="/api/v1"
            )
    return app
