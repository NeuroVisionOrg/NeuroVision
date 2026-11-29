"""Composicion HTTP; no crea implementaciones de las capas especializadas."""

from fastapi import FastAPI

from capa_2_control.api.errores import registrar_errores
from capa_2_control.api.frontera_http import HTTPBoundary
from capa_2_control.api.health import router as health_router
from capa_2_control.api.previsualizacion import crear_router_preview
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP, crear_router_segmentacion
from capa_2_control.casos_uso.previsualizacion import PreviewOperations
from capa_2_control.recursos import ProcessingCapacity, ResourceLimits


def create_app(
    limits: ResourceLimits | None = None,
    *,
    translation: PreviewOperations | None = None,
    segmentation: ConfiguracionSegmentacionHTTP | None = None,
) -> FastAPI:
    """Publica solo operaciones configuradas; ambas rutas comparten cupo por app."""
    if (translation is not None or segmentation is not None) and limits is None:
        raise ValueError("las operaciones requieren limites explicitos")
    if segmentation is not None:
        if translation is not None and translation is not segmentation.operaciones.translation:
            raise ValueError("previsualizacion y segmentacion requieren la misma Traduccion")
        translation = segmentation.operaciones.translation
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
    return app
