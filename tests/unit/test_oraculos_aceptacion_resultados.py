"""Valida material sintetico FX-05/06/08, no las operaciones de Servicios."""

import numpy as np
import pytest

from contratos.imagen import SeedLabel
from tests.apoyo.oraculos_aceptacion_resultados import (
    ParFX08,
    crear_fx05,
    oraculo_fx06,
    oraculos_fx08,
)


@pytest.mark.parametrize(
    ("size", "background_count", "unknown_count", "reference_count"),
    [(8, 296, 215, 64), (16, 1352, 2743, 512)],
)
def test_fx05_geometria_semillas_y_referencia(
    size: int, background_count: int, unknown_count: int, reference_count: int
) -> None:
    phantom = crear_fx05(size)
    case = phantom.entrada
    assert case.geometry.work_shape == case.geometry.original_shape == (size,) * 3
    assert case.roi.origin == (0, 0, 0)
    assert case.roi.shape == (size,) * 3
    assert case.stored.dtype == phantom.reference_labels.dtype == np.dtype("int16")
    assert case.expected_work.dtype == np.dtype("float64")
    assert set(np.unique(case.stored)) == {0, 1}
    assert set(np.unique(phantom.reference_labels)) == {0, 2}
    np.testing.assert_array_equal(case.expected_work, case.stored)
    expected_block = np.zeros((size,) * 3, dtype=np.bool_)
    lo, hi = size // 4, 3 * size // 4
    expected_block[lo:hi, lo:hi, lo:hi] = True
    np.testing.assert_array_equal(case.stored == 1, expected_block)
    np.testing.assert_array_equal(phantom.reference_labels == 2, expected_block)
    assert np.count_nonzero(phantom.reference_labels == 2) == reference_count
    assert not np.shares_memory(case.stored, phantom.reference_labels)
    assert not np.shares_memory(case.stored, case.expected_work)

    boundary = np.ones((size,) * 3, dtype=np.bool_)
    boundary[1:-1, 1:-1, 1:-1] = False
    expected_bg = {tuple(p) for p in np.argwhere(boundary)}
    actual_bg = {s.position for s in case.seeds.seeds if s.label == SeedLabel.BACKGROUND}
    actual_fg = {s.position for s in case.seeds.seeds if s.label == SeedLabel.FOREGROUND}
    assert actual_bg == expected_bg
    assert len(actual_bg) == background_count
    assert actual_fg == {(size // 2,) * 3}
    assert case.roi.volume - len(case.seeds.seeds) == unknown_count
    assert len(case.seeds.seeds) == background_count + 1
    assert all(case.stored[p] == 0 for p in actual_bg)
    assert all(case.stored[p] == 1 for p in actual_fg)
    assert np.exp(-phantom.model.beta) == pytest.approx(0.01)
    assert phantom.model.threshold == 0.5
    assert phantom.solver.omega == 1.2
    assert phantom.solver.x0 is None


@pytest.mark.parametrize("size", [0, 7, 32, True])
def test_fx05_no_acepta_tamanos_fuera_del_fixture(size: int) -> None:
    with pytest.raises(ValueError, match="tamanos"):
        crear_fx05(size)


def test_fx06_mascara_interior_y_dominio_local() -> None:
    oracle = oraculo_fx06()
    assert oracle.mask.dtype == np.dtype("bool")
    assert oracle.mask.shape == oracle.roi.shape == (8, 9, 7)
    assert oracle.geometry.work_shape == (20, 30, 40)
    assert np.count_nonzero(oracle.mask) == 27
    assert np.count_nonzero(oracle.mask[1:-1, 1:-1, 1:-1]) == 27
    positions = np.argwhere(oracle.mask)
    np.testing.assert_array_equal(positions.min(axis=0) - 0.5, oracle.local_min)
    np.testing.assert_array_equal(positions.max(axis=0) + 0.5, oracle.local_max)


def test_fx06_limites_fisicos_incluyen_origen_y_afin_una_vez() -> None:
    oracle = oraculo_fx06()
    spatial = oracle.geometry.spatial
    assert spatial is not None
    origin = np.array(oracle.roi.origin, dtype=np.float64)
    assert spatial.spacing_mm == (2.0, 2.0, 2.0)
    for local, expected in (
        (oracle.local_min, (28, 38, 72)),
        (oracle.local_max, (34, 44, 78)),
    ):
        world = spatial.h_work @ np.append(np.array(local) + origin, 1.0)
        np.testing.assert_array_equal(world, [*expected, 1])
    assert oracle.physical_min == (28, 38, 72)
    assert oracle.physical_max == (34, 44, 78)


@pytest.mark.parametrize("pair", oraculos_fx08(), ids=lambda pair: pair.name)
def test_fx08_conteos_y_cocientes_del_oraculo(pair: ParFX08) -> None:
    assert pair.mask.dtype == pair.reference.dtype == np.dtype("bool")
    assert pair.mask.shape == pair.reference.shape == (2, 3)
    foreground = set(np.flatnonzero(pair.mask))
    reference = set(np.flatnonzero(pair.reference))
    tp = len(foreground & reference)
    fp = len(foreground - reference)
    fn = len(reference - foreground)
    assert (tp, fp, fn) == pair.counts
    if not foreground | reference:
        assert pair.dice is None and pair.iou is None
    else:
        assert pair.dice == pytest.approx(2 * tp / (len(foreground) + len(reference)))
        assert pair.iou == pytest.approx(tp / len(foreground | reference))
