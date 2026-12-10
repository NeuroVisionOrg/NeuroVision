"""Punto de entrada ASGI del piloto sintetico de NeuroVision."""

from fastapi import FastAPI

from capa_2_control.api.app import create_app
from capa_2_control.api.evaluacion import ConfiguracionEvaluacionHTTP
from capa_2_control.api.exportacion import ConfiguracionExportacionHTTP
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP
from capa_2_control.casos_uso.ejecucion_segmentacion import OperacionesSegmentacion
from capa_2_control.casos_uso.evaluacion import EvaluationOperations
from capa_2_control.casos_uso.exportacion import ProcessedExportOperations
from capa_2_control.configuracion import (
    limites_perfil_demostracion,
    limites_perfil_real_2d,
    limites_piloto_sintetico,
)
from capa_2_control.recursos import ResourceLimits
from capa_3_traduccion import api_publica as traduccion
from capa_4_metodos import api_publica as metodos
from capa_5_servicios import api_publica as servicios


def _crear_app(limits: ResourceLimits) -> FastAPI:
    return create_app(
        limits,
        segmentation=ConfiguracionSegmentacionHTTP(
            operaciones=OperacionesSegmentacion(
                translation=traduccion,
                numerical=metodos,
                services=servicios,
            ),
            probability_atol=0.0,
            mesh_atol_mm=1e-5,
        ),
        evaluation=ConfiguracionEvaluacionHTTP(
            operaciones=EvaluationOperations(
                translation=traduccion,
                services=servicios,
            ),
            geometry_atol_mm=1e-5,
        ),
        exportation=ConfiguracionExportacionHTTP(
            numeric=servicios,
            processed=ProcessedExportOperations(
                translation=traduccion,
                services=servicios,
            ),
            geometry_atol_mm=1e-5,
        ),
    )


def crear_app_perfil_real_2d() -> FastAPI:
    """Activa exclusivamente la ampliacion del dominio 2D."""
    return _crear_app(limites_perfil_real_2d())


def crear_app_perfil_demostracion() -> FastAPI:
    """Activa el perfil optativo con ROI ampliada en ambos modos."""
    return _crear_app(limites_perfil_demostracion())


app = _crear_app(limites_piloto_sintetico())
