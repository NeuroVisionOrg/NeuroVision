"""Entradas PNG y oraculos de prueba; no implementa Traduccion ni SOR."""

import argparse
import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from scipy.sparse import csr_array

from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig, SolverMethod


@dataclass(frozen=True, slots=True, eq=False)
class CasoPNG2D:
    """Entrada sintetica y seleccion en coordenadas globales de trabajo."""

    fixture_id: str
    pixels: NDArray[np.uint8]
    roi: ROISelection
    seeds: SeedSelection

    def png(self) -> bytes:
        buffer = BytesIO()
        Image.fromarray(self.pixels).save(buffer, format="PNG")
        return buffer.getvalue()


def crear_fx01() -> CasoPNG2D:
    return CasoPNG2D(
        fixture_id="FX-01",
        pixels=np.full((2, 2), 128, dtype=np.uint8),
        roi=ROISelection(x_min=0, y_min=0, x_max=2, y_max=2),
        seeds=SeedSelection(
            (
                Seed(0, 0, SeedLabel.BACKGROUND),
                Seed(1, 0, SeedLabel.FOREGROUND),
            )
        ),
    )


def crear_fx03() -> CasoPNG2D:
    # Patron asimetrico. La ROI no contiene el rango completo de la imagen.
    y, x = np.indices((80, 120), dtype=np.int64)
    pixels = ((2 * x + y) % 256).astype(np.uint8)
    return CasoPNG2D(
        fixture_id="FX-03",
        pixels=pixels,
        roi=ROISelection(x_min=20, y_min=10, x_max=60, y_max=50),
        seeds=SeedSelection(
            (
                Seed(20, 10, SeedLabel.BACKGROUND),
                Seed(34, 25, SeedLabel.FOREGROUND),
            )
        ),
    )


@dataclass(frozen=True, slots=True, eq=False)
class OraculoFX01:
    """Solucion analitica del plan de pruebas, nunca entrada de segmentacion."""

    system: LinearSystem
    solution: NDArray[np.float64]
    probability_map: NDArray[np.float64]
    mask: NDArray[np.bool_]
    boundary_mask: NDArray[np.bool_]
    model: ModelConfig
    solver: SolverConfig


def oraculo_fx01() -> OraculoFX01:
    # Matriz literal del plan: no invoca al constructor de Traduccion.
    system = LinearSystem(
        A=csr_array(np.array([[2.0, -1.0], [-1.0, 2.0]], dtype=np.float64)),
        b=np.array([0.0, 1.0], dtype=np.float64),
    )
    return OraculoFX01(
        system=system,
        solution=np.array([1 / 3, 2 / 3], dtype=np.float64),
        probability_map=np.array([[0.0, 1.0], [1 / 3, 2 / 3]], dtype=np.float64),
        mask=np.array([[False, True], [False, True]], dtype=np.bool_),
        boundary_mask=np.array([[False, True], [False, True]], dtype=np.bool_),
        model=ModelConfig(beta=0.0, threshold=0.5),
        solver=SolverConfig(
            method=SolverMethod.SOR, omega=1.2, rtol=1e-6, atol=1e-10, max_iterations=2000
        ),
    )


def _metadatos(caso: CasoPNG2D, png: bytes) -> dict[str, object]:
    return {
        "fixture_id": caso.fixture_id,
        "filename": f"{caso.fixture_id}.png",
        "mode": "2d",
        "work_shape": list(caso.pixels.shape),
        "input_id": sha256(png).hexdigest(),
        "roi": asdict(caso.roi),
        "seeds": [asdict(seed) for seed in caso.seeds.seeds],
    }


def _esperado_fx01() -> dict[str, object]:
    oracle = oraculo_fx01()
    return {
        "raw_intensity": 128,
        "normalization_min": 128,
        "normalization_max": 128,
        "constant_intensity": True,
        "normalized_roi": [[0.0, 0.0], [0.0, 0.0]],
        "seed_flat_indices": [0, 1],
        "unknown_flat_indices": [2, 3],
        "A_dense_oracle": oracle.system.A.toarray().tolist(),
        "b": oracle.system.b.tolist(),
        "solution": oracle.solution.tolist(),
        "probability_map": oracle.probability_map.tolist(),
        "mask": oracle.mask.astype(np.uint8).tolist(),
        "boundary_mask": oracle.boundary_mask.astype(np.uint8).tolist(),
        "touches_boundary": True,
        "model": {"beta": oracle.model.beta, "threshold": oracle.model.threshold},
        "solver": {
            "omega": oracle.solver.omega,
            "rtol": oracle.solver.rtol,
            "atol": oracle.solver.atol,
            "max_iterations": oracle.solver.max_iterations,
        },
        "initialization": "zero",
        "stopping_threshold": 1e-6,
        "solution_error_inf_max": 1e-6,
    }


def _esperado_fx03() -> dict[str, object]:
    return {
        "roi_shape": [40, 40],
        "roi_origin_xy": [20, 10],
        "foreground_global_xy": [34, 25],
        "foreground_local_xy": [14, 15],
        "foreground_local_flat_index": 614,
        "seed_flat_indices": [0, 614],
        "normalization_min": 50,
        "normalization_max": 167,
        "foreground_raw_intensity": 93,
        "foreground_normalized_intensity": 43 / 117,
    }


def crear_paquete_2d() -> bytes:
    """ZIP determinista en un mismo entorno, con PNG y manifiesto de prueba."""
    buffer = BytesIO()
    casos = ((crear_fx01(), _esperado_fx01()), (crear_fx03(), _esperado_fx03()))
    entries: list[dict[str, object]] = []
    with ZipFile(buffer, "w") as archive:
        for caso, esperado in casos:
            png = caso.png()
            info = _metadatos(caso, png)
            info["expected"] = esperado
            entries.append(info)
            # ZipInfo evita usar la hora de ejecucion como metadato del archivo.
            archive.writestr(ZipInfo(f"{caso.fixture_id}.png"), png)
        manifest = {"fixture_version": 1, "synthetic": True, "cases": entries}
        archive.writestr(
            ZipInfo("manifest.json"),
            json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        )
    return buffer.getvalue()


def escribir_paquete_2d(destino: Path) -> None:
    """Escribe un archivo nuevo; no sobreescribe un paquete existente."""
    content = crear_paquete_2d()
    with destino.open("xb") as output:
        output.write(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="Ruta nueva del ZIP de fixtures")
    args = parser.parse_args()
    escribir_paquete_2d(args.destino)


if __name__ == "__main__":
    main()
