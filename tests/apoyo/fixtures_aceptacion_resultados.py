"""Paquete sintetico FX-05/06/08; nunca una ejecucion de segmentacion."""

import argparse
import gzip
import json
from dataclasses import asdict, replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import numpy as np

from tests.apoyo.fixtures_aceptacion_3d import codificar_nifti
from tests.apoyo.oraculos_aceptacion_resultados import (
    FantomaFX05,
    crear_fx05,
    oraculo_fx06,
    oraculos_fx08,
)


def _agregar_fantoma(archive: ZipFile, phantom: FantomaFX05) -> dict[str, object]:
    case = phantom.entrada
    original = gzip.compress(codificar_nifti(case), mtime=0)
    # Reutiliza solo el escritor NIfTI; la referencia no se envia al solver.
    reference_case = replace(
        case,
        stored=phantom.reference_labels,
        expected_work=phantom.reference_labels.astype(np.float64),
    )
    reference = gzip.compress(codificar_nifti(reference_case), mtime=0)
    filename = f"{case.fixture_id}.nii.gz"
    reference_name = f"{case.fixture_id}-reference.nii.gz"
    archive.writestr(ZipInfo(filename), original)
    archive.writestr(ZipInfo(reference_name), reference)
    return {
        "fixture_id": case.fixture_id,
        "mode": "3d",
        "filename": filename,
        "input_id": sha256(original).hexdigest(),
        "reference_filename": reference_name,
        "reference_id": sha256(reference).hexdigest(),
        "reference_policy": "ITKSNAP_LABEL_2",
        "reference_role": "evaluation_only_synthetic",
        "work_shape": list(case.geometry.work_shape),
        "H_work": np.eye(4).tolist(),
        "spacing_mm": [1, 1, 1],
        "roi": asdict(case.roi),
        "seeds": [asdict(seed) for seed in case.seeds.seeds],
        "model": {"beta": phantom.model.beta, "threshold": phantom.model.threshold},
        "solver": {
            "omega": phantom.solver.omega,
            "rtol": phantom.solver.rtol,
            "atol": phantom.solver.atol,
            "max_iterations": phantom.solver.max_iterations,
        },
        "expected": {
            "normalization_min": 0,
            "normalization_max": 1,
            "unknown_count": case.roi.volume - len(case.seeds.seeds),
            "reference_foreground_count": int(np.count_nonzero(phantom.reference_labels == 2)),
            "touches_boundary_if_valid_reconstruction": False,
        },
    }


def _malla() -> dict[str, object]:
    oracle = oraculo_fx06()
    spatial = oracle.geometry.spatial
    assert spatial is not None
    return {
        "fixture_id": "FX-06",
        "role": "isolated_mesh_fixture",
        "work_shape": list(oracle.geometry.work_shape),
        "roi": asdict(oracle.roi),
        "H_work": spatial.h_work.tolist(),
        "units": "mm",
        "frame": "RAS+",
        "mask": oracle.mask.astype(np.uint8).tolist(),
        "expected": {
            "touches_boundary": False,
            "local_min": oracle.local_min,
            "local_max": oracle.local_max,
            "physical_min": oracle.physical_min,
            "physical_max": oracle.physical_max,
        },
    }


def _metricas() -> list[dict[str, object]]:
    return [
        {
            "fixture_id": "FX-08",
            "case": pair.name,
            "role": "isolated_metrics_fixture",
            "domain": "roi",
            "mask": pair.mask.astype(np.uint8).tolist(),
            "reference": pair.reference.astype(np.uint8).tolist(),
            "expected": {
                "true_positives": pair.counts[0],
                "false_positives": pair.counts[1],
                "false_negatives": pair.counts[2],
                "foreground_count": pair.counts[0] + pair.counts[1],
                "reference_count": pair.counts[0] + pair.counts[2],
                "dice": pair.dice,
                "iou": pair.iou,
            },
        }
        for pair in oraculos_fx08()
    ]


def crear_paquete_resultados() -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        cases = [_agregar_fantoma(archive, crear_fx05(size)) for size in (8, 16)]
        manifest = {
            "fixture_version": 1,
            "synthetic": True,
            "phantoms": cases,
            "mesh_oracle": _malla(),
            "metrics_oracles": _metricas(),
        }
        archive.writestr(
            ZipInfo("manifest.json"),
            json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        )
    return buffer.getvalue()


def escribir_paquete_resultados(destino: Path) -> None:
    content = crear_paquete_resultados()
    with destino.open("xb") as output:
        output.write(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="Ruta nueva del ZIP de fixtures")
    args = parser.parse_args()
    escribir_paquete_resultados(args.destino)


if __name__ == "__main__":
    main()
