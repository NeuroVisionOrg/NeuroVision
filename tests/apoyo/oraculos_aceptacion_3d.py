"""Oraculos sinteticos 3D; independientes del lector y del solver del producto."""

from dataclasses import dataclass
from math import log

import numpy as np
from numpy.typing import NDArray
from scipy.sparse import csr_array

from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import SeedLabel
from contratos.reconstruccion import ModelConfig
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig, SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection


@dataclass(frozen=True, slots=True, eq=False)
class CasoNifti3D:
    """Datos almacenados, escala de cabecera y cuadricula esperada."""

    fixture_id: str
    stored: NDArray[np.int16]
    slope: float
    intercept: float
    geometry: InputGeometry
    roi: ROI3DSelection
    seeds: Seed3DSelection
    expected_work: NDArray[np.float64]


def crear_fx02() -> CasoNifti3D:
    stored = np.zeros((4, 2, 2), dtype=np.int16)
    stored[2:, :, :] = 1
    seeds = tuple(
        Seed3D(i, j, k, label)
        for i, label in ((0, SeedLabel.BACKGROUND), (3, SeedLabel.FOREGROUND))
        for j in range(2)
        for k in range(2)
    )
    geometry = InputGeometry(
        mode=InputMode.THREE_D,
        original_shape=(4, 2, 2),
        work_shape=(4, 2, 2),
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
    return CasoNifti3D(
        fixture_id="FX-02",
        stored=stored,
        slope=1.0,
        intercept=0.0,
        geometry=geometry,
        roi=ROI3DSelection(0, 0, 0, 4, 2, 2),
        seeds=Seed3DSelection(seeds),
        expected_work=np.broadcast_to(
            np.array([0.0, 0.0, 1.0, 1.0])[:, None, None], (4, 2, 2)
        ).copy(),
    )


def crear_fx04() -> CasoNifti3D:
    # Coordenadas originales (a,b,c), no indices del visor axial.
    a, b, c = np.indices((26, 18, 38), dtype=np.int64)
    stored = (1000 * a + 20 * b + c).astype(np.int16)
    h_original = np.array(
        [[0, -2, 0, 45], [2, 0, 0, -7], [0, 0, 2, 11], [0, 0, 0, 1]],
        dtype=np.float64,
    )
    transform = np.array(
        [[0, 1, 0, 0], [-1, 0, 0, 17], [0, 0, 1, 0], [0, 0, 0, 1]],
        dtype=np.int64,
    )
    h_work = np.array(
        [[2, 0, 0, 11], [0, 2, 0, -7], [0, 0, 2, 11], [0, 0, 0, 1]],
        dtype=np.float64,
    )
    geometry = InputGeometry(
        mode=InputMode.THREE_D,
        original_shape=(26, 18, 38),
        work_shape=(18, 26, 38),
        source_format="NIfTI",
        spatial=SpatialGeometry(
            h_original=h_original,
            h_work=h_work,
            t_work_to_original=transform,
            spacing_mm=(2.0, 2.0, 2.0),
            axis_codes=("R", "A", "S"),
            affine_source="sform",
            atol_mm=0.0,
        ),
    )
    # Oraculo explicito en coordenadas de trabajo, sin usar reorientador NIfTI.
    i, j, k = np.indices((18, 26, 38), dtype=np.int64)
    expected = (2 * (1000 * j + 20 * (17 - i) + k) - 1000).astype(np.float64)
    return CasoNifti3D(
        fixture_id="FX-04",
        stored=stored,
        slope=2.0,
        intercept=-1000.0,
        geometry=geometry,
        roi=ROI3DSelection(10, 20, 30, 14, 25, 36),
        seeds=Seed3DSelection(
            (
                Seed3D(10, 20, 30, SeedLabel.BACKGROUND),
                Seed3D(12, 23, 34, SeedLabel.FOREGROUND),
            )
        ),
        expected_work=expected,
    )


@dataclass(frozen=True, slots=True, eq=False)
class OraculoFX02:
    system: LinearSystem
    solution: NDArray[np.float64]
    probability_map: NDArray[np.float64]
    mask: NDArray[np.bool_]
    model: ModelConfig
    solver: SolverConfig


def oraculo_fx02() -> OraculoFX02:
    # Bloques literales del modelo matematico. No construye un grafo generico.
    block = np.array(
        [[3.25, -1, -1, 0], [-1, 3.25, 0, -1], [-1, 0, 3.25, -1], [0, -1, -1, 3.25]],
        dtype=np.float64,
    )
    between = -0.25 * np.eye(4, dtype=np.float64)
    system = LinearSystem(
        A=csr_array(np.block([[block, between], [between, block]])),
        b=np.repeat([0.0, 1.0], 4),
    )
    probabilities = np.broadcast_to(
        np.array([0.0, 1 / 6, 5 / 6, 1.0])[:, None, None], (4, 2, 2)
    ).copy()
    return OraculoFX02(
        system=system,
        solution=np.repeat([1 / 6, 5 / 6], 4),
        probability_map=probabilities,
        mask=np.broadcast_to(np.array([False, False, True, True])[:, None, None], (4, 2, 2)).copy(),
        model=ModelConfig(beta=log(4.0), threshold=0.5),
        solver=SolverConfig(
            method=SolverMethod.SOR, omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000
        ),
    )
