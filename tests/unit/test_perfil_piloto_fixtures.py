"""PL05.2c.3b: presupuestos de Control sobre oraculos, no ejecucion del producto."""

import json
from dataclasses import asdict
from hashlib import sha256
from math import prod
from uuid import UUID

import numpy as np
import pytest

from capa_2_control.api.dto_arreglos import decodificar_arreglo
from capa_2_control.api.dto_previsualizacion import PreviewDTO
from capa_2_control.api.limites import parsear_segmentacion_acotada, serializar_preview_acotada
from capa_2_control.configuracion import limites_piloto_sintetico
from capa_2_control.recursos import ResourceCode, ResourceLimitError, validar_datos_decodificados
from contratos.datos import DecodedData, PreviewData
from contratos.geometria import InputGeometry, InputMode
from contratos.imagen import Seed
from contratos.reconstruccion import ROI, ModelConfig
from contratos.solver import SolverConfig
from contratos.volumen import Seed3D
from tests.apoyo.fixtures_aceptacion_2d import CasoPNG2D, crear_fx01, crear_fx03, oraculo_fx01
from tests.apoyo.oraculos_aceptacion_3d import CasoNifti3D, crear_fx02, crear_fx04, oraculo_fx02
from tests.apoyo.oraculos_aceptacion_resultados import crear_fx05, oraculo_fx06, oraculos_fx08


def _comprobar_transporte(
    data: DecodedData,
    roi: ROI,
    seeds: tuple[Seed | Seed3D, ...],
    model: ModelConfig,
    solver: SolverConfig,
) -> None:
    """Entrada y vista de prueba; no sustituye admision ni normalizacion reales."""
    limits = limites_piloto_sintetico()
    validar_datos_decodificados(data, limits)
    geometry = data.geometry
    # Patron de transporte independiente de intensidades; no es la vista del lector.
    view = np.arange(prod(geometry.work_shape), dtype=np.int64).astype(np.uint8)
    view = view.reshape(geometry.work_shape)
    preview = PreviewData(
        geometry=geometry,
        uint8_view=view,
        display_min=0.0,
        display_max=255.0,
        input_id=data.source_digest,
        preparation_version="fixture-transport-only",
    )
    response = serializar_preview_acotada(preview, limits)
    dto = PreviewDTO.model_validate_json(response, strict=True)
    assert dto.geometry.work_shape == geometry.work_shape
    np.testing.assert_array_equal(
        decodificar_arreglo(dto.view, max_bytes=limits.max_array_bytes), view
    )
    request = {
        "contract_version": "2",
        "request_id": str(UUID(int=1, version=4)),
        "input_id": dto.input_id,
        "preparation_version": dto.preparation_version,
        "mode": geometry.mode.value,
        "work_shape": geometry.work_shape,
        "roi": asdict(roi),
        "seeds": [asdict(seed) for seed in seeds],
        "model": {"beta": model.beta, "threshold": model.threshold},
        "solver": {
            "omega": solver.omega,
            "rtol": solver.rtol,
            "atol": solver.atol,
            "max_iterations": solver.max_iterations,
        },
    }
    raw = json.dumps(request, allow_nan=False).encode()
    parsed = parsear_segmentacion_acotada(raw, limits)
    selected_roi, selected_seeds = parsed.seleccion()
    assert selected_roi == roi
    assert selected_seeds.seeds == seeds
    assert parsed.input_id == data.source_digest
    assert parsed.solver.max_iterations == solver.max_iterations


@pytest.mark.parametrize("case", [crear_fx01(), crear_fx03()], ids=lambda case: case.fixture_id)
def test_png_y_seleccion_dentro_del_perfil(case: CasoPNG2D) -> None:
    limits = limites_piloto_sintetico()
    png = case.png()
    limits.validar_archivo(len(png))
    geometry = InputGeometry(InputMode.TWO_D, case.pixels.shape, case.pixels.shape, "PNG")
    oracle = oraculo_fx01()
    # FX-03 solo comprueba transporte con parametros de ensayo, no su solucion.
    data = DecodedData(geometry, case.pixels.astype(np.float64), sha256(png).hexdigest())
    _comprobar_transporte(data, case.roi, case.seeds.seeds, oracle.model, oracle.solver)


@pytest.mark.parametrize(
    "case,model,solver",
    [
        pytest.param(crear_fx02(), oraculo_fx02().model, oraculo_fx02().solver, id="FX-02"),
        pytest.param(crear_fx04(), oraculo_fx02().model, oraculo_fx02().solver, id="FX-04"),
        *[
            pytest.param(p.entrada, p.model, p.solver, id=p.entrada.fixture_id)
            for p in (crear_fx05(8), crear_fx05(16))
        ],
    ],
)
def test_volumen_y_seleccion_dentro_del_perfil(
    case: CasoNifti3D, model: ModelConfig, solver: SolverConfig
) -> None:
    # Oraculo de datos decodificados; el SHA es ficticio, no de un NIfTI.
    data = DecodedData(case.geometry, case.expected_work, "0" * 64)
    _comprobar_transporte(data, case.roi, case.seeds.seeds, model, solver)


def test_fx04_distingue_presupuesto_de_dominio_y_roi() -> None:
    limits = limites_piloto_sintetico()
    case = crear_fx04()
    assert prod(case.geometry.work_shape) == 17_784 > limits.max_roi_elements
    assert case.roi.volume == 120
    limits.validar_forma(case.geometry.work_shape)
    limits.validar_roi(case.roi.volume, len(case.seeds.seeds))
    with pytest.raises(ResourceLimitError) as error:
        limits.validar_roi(prod(case.geometry.work_shape), len(case.seeds.seeds))
    assert error.value.code == ResourceCode.ROI_LIMIT


def test_fx05_16_alcanza_roi_maxima_con_semillas_validas() -> None:
    limits = limites_piloto_sintetico()
    case = crear_fx05(16).entrada
    assert case.roi.volume == limits.max_roi_elements == 4096
    assert len(case.seeds.seeds) == 1353
    assert case.roi.volume - len(case.seeds.seeds) == 2743
    limits.validar_roi(case.roi.volume, len(case.seeds.seeds))


def test_fx06_y_fx08_no_exigen_sistema_para_validar_arreglos() -> None:
    limits = limites_piloto_sintetico()
    mesh = oraculo_fx06()
    limits.validar_forma(mesh.geometry.work_shape)
    assert mesh.mask.size == mesh.roi.volume == 504
    limits.validar_arreglo(mesh.mask.nbytes)
    for pair in oraculos_fx08():
        limits.validar_arreglo(pair.mask.nbytes)
        limits.validar_arreglo(pair.reference.nbytes)


@pytest.mark.parametrize("shape", [(32, 32), (64, 64), (8, 8, 8), (16, 16, 16)])
def test_tamanos_pf02_iniciales_admitidos_con_dos_semillas(shape: tuple[int, ...]) -> None:
    limits = limites_piloto_sintetico()
    limits.validar_forma(shape)
    limits.validar_roi(prod(shape), 2)


def test_pf02_32_cubico_admitido_como_dominio_no_como_roi_completa() -> None:
    limits = limites_piloto_sintetico()
    shape = (32, 32, 32)
    assert prod(shape) == limits.max_domain_elements
    limits.validar_forma(shape)
    with pytest.raises(ResourceLimitError) as error:
        limits.validar_roi(prod(shape), 2)
    assert error.value.code == ResourceCode.ROI_LIMIT
