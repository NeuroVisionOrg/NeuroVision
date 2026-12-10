"""Valida los oraculos algebraicos y espaciales sin lectores ni solvers de producto."""

from collections.abc import Callable
from math import log

import numpy as np
import pytest

from contratos.imagen import SeedLabel
from tests.apoyo.oraculos_aceptacion_3d import (
    CasoNifti3D,
    crear_fx02,
    crear_fx04,
    oraculo_fx02,
)


def test_fx02_planos_y_semillas() -> None:
    case = crear_fx02()
    assert case.stored.shape == (4, 2, 2)
    assert case.stored.dtype == np.int16
    assert case.roi.shape == (4, 2, 2)
    np.testing.assert_array_equal(case.stored[:2], np.zeros((2, 2, 2)))
    np.testing.assert_array_equal(case.stored[2:], np.ones((2, 2, 2)))
    np.testing.assert_array_equal(case.expected_work, case.stored)
    indices = [4 * s.i + 2 * s.j + s.k for s in case.seeds.seeds]
    assert indices == [0, 1, 2, 3, 12, 13, 14, 15]
    assert [s.label for s in case.seeds.seeds] == [SeedLabel.BACKGROUND] * 4 + [
        SeedLabel.FOREGROUND
    ] * 4


def test_fx02_sistema_csr_y_matriz_spd() -> None:
    system = oraculo_fx02().system
    assert system.n == 8
    assert system.A.has_canonical_format
    assert system.A.dtype == system.b.dtype == np.dtype("float64")
    assert system.A.nnz == 32
    dense = system.A.toarray()
    np.testing.assert_array_equal(dense, dense.T)
    np.testing.assert_array_equal(np.diag(dense), np.full(8, 3.25))
    np.testing.assert_array_equal(dense[0], [3.25, -1, -1, 0, -0.25, 0, 0, 0])
    np.testing.assert_array_equal(dense[7], [0, 0, 0, -0.25, 0, -1, -1, 3.25])
    np.testing.assert_allclose(
        np.linalg.eigvalsh(dense), [1, 1.5, 3, 3, 3.5, 3.5, 5, 5.5], rtol=0, atol=1e-14
    )
    np.testing.assert_array_equal(system.b, [0, 0, 0, 0, 1, 1, 1, 1])


def test_fx02_solucion_analitica_independiente() -> None:
    oracle = oraculo_fx02()
    np.testing.assert_array_equal(oracle.solution, [1 / 6] * 4 + [5 / 6] * 4)
    np.testing.assert_allclose(
        oracle.system.A @ oracle.solution, oracle.system.b, rtol=0, atol=1e-14
    )
    np.testing.assert_allclose(
        np.linalg.solve(oracle.system.A.toarray(), oracle.system.b),
        oracle.solution,
        rtol=0,
        atol=1e-14,
    )


def test_fx02_probabilidades_mascara_y_frontera() -> None:
    oracle = oraculo_fx02()
    np.testing.assert_array_equal(oracle.probability_map[:, 0, 0], [0, 1 / 6, 5 / 6, 1])
    np.testing.assert_array_equal(oracle.probability_map[1:3].ravel(order="C"), oracle.solution)
    assert oracle.mask.shape == (4, 2, 2)
    assert oracle.mask.dtype == np.bool_
    np.testing.assert_array_equal(oracle.mask, oracle.probability_map >= 0.5)
    assert not np.any(oracle.mask[:2])
    assert np.all(oracle.mask[2:])
    assert np.any(oracle.mask[-1])  # El caso toca la frontera; no exige malla cerrada.


def test_fx02_configuracion_y_umbral_de_parada() -> None:
    oracle = oraculo_fx02()
    assert oracle.model.beta == log(4)
    assert oracle.model.threshold == 0.5
    config = oracle.solver
    assert config.method.value == "sor"
    assert config.omega == 1.2
    assert config.rtol == 1e-6
    assert config.atol == 1e-10
    assert config.max_iterations == 2000
    assert config.x0 is None
    tau = max(config.atol, config.rtol * np.linalg.norm(oracle.system.b))
    assert tau == pytest.approx(2e-6, rel=0, abs=1e-15)


def test_fx04_transformacion_y_posicion_fisica() -> None:
    case = crear_fx04()
    assert case.stored.shape == (26, 18, 38)
    assert case.expected_work.shape == (18, 26, 38)
    spatial = case.geometry.spatial
    assert spatial is not None
    assert spatial.axis_codes == ("R", "A", "S")
    assert spatial.spacing_mm == (2, 2, 2)
    np.testing.assert_array_equal(spatial.h_original @ spatial.t_work_to_original, spatial.h_work)
    work = np.array([12, 23, 34, 1])
    source = spatial.t_work_to_original @ work
    np.testing.assert_array_equal(source, [23, 5, 34, 1])
    np.testing.assert_array_equal(spatial.h_original @ source, [35, 39, 79, 1])
    np.testing.assert_array_equal(spatial.h_work @ work, [35, 39, 79, 1])


def test_fx04_permutacion_inversion_y_escala() -> None:
    case = crear_fx04()
    assert case.slope == 2.0
    assert case.intercept == -1000.0
    assert case.stored[23, 5, 34] == 23134
    scaled = case.stored.transpose(1, 0, 2)[::-1].astype(np.float64) * 2 - 1000
    np.testing.assert_array_equal(scaled, case.expected_work)
    assert case.expected_work[12, 23, 34] == 45268
    assert case.expected_work[0, 0, 0] == -320


def test_fx04_roi_exclusiva_y_normalizacion() -> None:
    case = crear_fx04()
    crop = case.expected_work[10:14, 20:25, 30:36]
    assert case.roi.shape == crop.shape == (4, 5, 6)
    assert crop.min() == 39220
    assert crop.max() == 47350
    assert crop[2, 3, 4] == 45268
    normalized = (crop[2, 3, 4] - crop.min()) / (crop.max() - crop.min())
    assert normalized == pytest.approx(6048 / 8130, rel=0, abs=1e-15)
    assert not case.roi.contains((14, 23, 34))
    assert not case.roi.contains((12, 25, 34))
    assert not case.roi.contains((12, 23, 36))


def test_fx04_indices_y_corte_axial() -> None:
    case = crear_fx04()
    i, j, k = case.seeds.seeds[1].position
    local = tuple(p - lo for p, lo in zip((i, j, k), case.roi.origin, strict=True))
    assert local == (2, 3, 4)
    assert np.ravel_multi_index(local, case.roi.shape, order="C") == 82
    axial = case.expected_work[:, :, k].T
    assert axial.shape == (26, 18)
    assert axial[j, i] == 45268
    assert axial[12, 13] == 23228  # Patron asimetrico en otro punto.
    crop = case.expected_work[10:14, 20:25, 30:36]
    np.testing.assert_array_equal(crop[:, :, 4].T, axial[20:25, 10:14])


@pytest.mark.parametrize("factory", [crear_fx02, crear_fx04])
def test_casos_independientes(factory: Callable[[], CasoNifti3D]) -> None:
    a = factory()
    b = factory()
    assert not np.shares_memory(a.stored, b.stored)
    assert not np.shares_memory(a.expected_work, b.expected_work)
    assert a.geometry.spatial is not None and b.geometry.spatial is not None
    assert not np.shares_memory(a.geometry.spatial.h_work, b.geometry.spatial.h_work)


def test_oraculos_independientes() -> None:
    a = oraculo_fx02()
    b = oraculo_fx02()
    for left, right in (
        (a.system.A.data, b.system.A.data),
        (a.system.b, b.system.b),
        (a.solution, b.solution),
        (a.probability_map, b.probability_map),
        (a.mask, b.mask),
    ):
        assert not np.shares_memory(left, right)
