"""Fantomas y oraculos de resultados; no ejecutan el producto ni SOR."""

from dataclasses import dataclass
from itertools import product
from math import log

import numpy as np
from numpy.typing import NDArray

from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import SeedLabel
from contratos.reconstruccion import ModelConfig
from contratos.solver import SolverConfig, SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection
from tests.apoyo.oraculos_aceptacion_3d import CasoNifti3D


@dataclass(frozen=True, slots=True, eq=False)
class FantomaFX05:
    entrada: CasoNifti3D
    reference_labels: NDArray[np.int16]
    model: ModelConfig
    solver: SolverConfig


def crear_fx05(size: int = 8) -> FantomaFX05:
    """Bloque interior y semillas fijados por diseno, no por una referencia medica."""
    if type(size) is not int or size not in (8, 16):
        raise ValueError("FX-05 admite los tamanos sinteticos 8 y 16")
    shape = (size, size, size)
    lower, upper = size // 4, 3 * size // 4
    block = (slice(lower, upper),) * 3
    stored = np.zeros(shape, dtype=np.int16)
    stored[block] = 1
    # Etiquetas de evaluacion en un arreglo separado. No son la salida esperada de SOR.
    reference = np.zeros(shape, dtype=np.int16)
    reference[block] = 2
    center = size // 2
    border = tuple(
        Seed3D(*position, SeedLabel.BACKGROUND)
        for position in product(range(size), repeat=3)
        if 0 in position or size - 1 in position
    )
    geometry = InputGeometry(
        mode=InputMode.THREE_D,
        original_shape=shape,
        work_shape=shape,
        source_format="NIfTI",
        spatial=SpatialGeometry(
            h_original=np.eye(4, dtype=np.float64),
            h_work=np.eye(4, dtype=np.float64),
            t_work_to_original=np.eye(4, dtype=np.int64),
            spacing_mm=(1.0, 1.0, 1.0),
            axis_codes=("R", "A", "S"),
            affine_source="sform",
            atol_mm=0.0,
        ),
    )
    return FantomaFX05(
        entrada=CasoNifti3D(
            fixture_id=f"FX-05-{size}",
            stored=stored,
            slope=1.0,
            intercept=0.0,
            geometry=geometry,
            roi=ROI3DSelection(0, 0, 0, size, size, size),
            seeds=Seed3DSelection((*border, Seed3D(center, center, center, SeedLabel.FOREGROUND))),
            expected_work=stored.astype(np.float64),
        ),
        reference_labels=reference,
        model=ModelConfig(beta=log(100.0), threshold=0.5),
        solver=SolverConfig(
            method=SolverMethod.SOR, omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000
        ),
    )


@dataclass(frozen=True, slots=True, eq=False)
class OraculoFX06:
    geometry: InputGeometry
    roi: ROI3DSelection
    mask: NDArray[np.bool_]
    local_min: tuple[float, float, float]
    local_max: tuple[float, float, float]
    physical_min: tuple[float, float, float]
    physical_max: tuple[float, float, float]


def oraculo_fx06() -> OraculoFX06:
    # Mismo bloque y transformacion que test_compatibilidad_malla.py.
    affine = np.array([[2, 0, 0, 5], [0, 2, 0, -7], [0, 0, 2, 11], [0, 0, 0, 1]], dtype=np.float64)
    mask = np.zeros((8, 9, 7), dtype=np.bool_)
    mask[2:5, 3:6, 1:4] = True
    return OraculoFX06(
        geometry=InputGeometry(
            mode=InputMode.THREE_D,
            original_shape=(20, 30, 40),
            work_shape=(20, 30, 40),
            source_format="NIfTI",
            spatial=SpatialGeometry(
                h_original=affine,
                h_work=affine.copy(),
                t_work_to_original=np.eye(4, dtype=np.int64),
                spacing_mm=(2.0, 2.0, 2.0),
                axis_codes=("R", "A", "S"),
                affine_source="sform",
                atol_mm=0.0,
            ),
        ),
        roi=ROI3DSelection(10, 20, 30, 18, 29, 37),
        mask=mask,
        local_min=(1.5, 2.5, 0.5),
        local_max=(4.5, 5.5, 3.5),
        physical_min=(28.0, 38.0, 72.0),
        physical_max=(34.0, 44.0, 78.0),
    )


@dataclass(frozen=True, slots=True, eq=False)
class ParFX08:
    name: str
    mask: NDArray[np.bool_]
    reference: NDArray[np.bool_]
    counts: tuple[int, int, int]  # TP, FP, FN
    dice: float | None
    iou: float | None


def oraculos_fx08() -> tuple[ParFX08, ...]:
    """Casos literales, con conteos y cocientes prefijados independientemente."""
    a = [[1, 1, 1], [0, 0, 0]]
    b = [[1, 1, 0], [1, 0, 0]]
    c = [[0, 0, 0], [1, 1, 1]]
    empty = [[0, 0, 0], [0, 0, 0]]
    return tuple(
        ParFX08(name, np.array(mask, dtype=np.bool_), np.array(ref, dtype=np.bool_), counts, d, i)
        for name, mask, ref, counts, d, i in (
            ("partial", a, b, (2, 1, 1), 2 / 3, 1 / 2),
            ("identical", a, a, (3, 0, 0), 1.0, 1.0),
            ("disjoint", a, c, (0, 3, 3), 0.0, 0.0),
            ("mask_empty", empty, a, (0, 0, 3), 0.0, 0.0),
            ("reference_empty", a, empty, (0, 3, 0), 0.0, 0.0),
            ("both_empty", empty, empty, (0, 0, 0), None, None),
        )
    )
