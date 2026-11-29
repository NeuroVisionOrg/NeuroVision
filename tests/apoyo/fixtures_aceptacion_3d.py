"""Generacion bajo demanda de NIfTI sinteticos y manifiesto de aceptacion."""

import argparse
import gzip
import json
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import nibabel as nib
import numpy as np

from tests.apoyo.oraculos_aceptacion_3d import (
    CasoNifti3D,
    crear_fx02,
    crear_fx04,
    oraculo_fx02,
)


def codificar_nifti(caso: CasoNifti3D) -> bytes:
    spatial = caso.geometry.spatial
    assert spatial is not None
    image = nib.Nifti1Image(caso.stored, spatial.h_original)
    image.header.set_xyzt_units("mm")
    image.set_sform(spatial.h_original, code=1)
    image.set_qform(spatial.h_original, code=0)
    image.header.set_slope_inter(caso.slope, caso.intercept)
    return image.to_bytes()


def _metadatos(caso: CasoNifti3D) -> dict[str, object]:
    spatial = caso.geometry.spatial
    assert spatial is not None
    return {
        "fixture_id": caso.fixture_id,
        "mode": "3d",
        "original_shape": list(caso.geometry.original_shape),
        "work_shape": list(caso.geometry.work_shape),
        "stored_dtype": "int16",
        "scl_slope": caso.slope,
        "scl_inter": caso.intercept,
        "units": "mm",
        "H_original": spatial.h_original.tolist(),
        "H_work": spatial.h_work.tolist(),
        "T_work_to_original": spatial.t_work_to_original.tolist(),
        "spacing_mm": list(spatial.spacing_mm),
        "axis_codes": list(spatial.axis_codes),
        "affine_source": "sform",
        "sform_code": 1,
        "qform_code": 0,
        "roi": asdict(caso.roi),
        "seeds": [asdict(seed) for seed in caso.seeds.seeds],
    }


def _esperado_fx02() -> dict[str, object]:
    oracle = oraculo_fx02()
    return {
        "normalization_min": 0,
        "normalization_max": 1,
        "constant_intensity": False,
        "seed_flat_indices": [0, 1, 2, 3, 12, 13, 14, 15],
        "unknown_flat_indices": list(range(4, 12)),
        "A_dense_oracle": oracle.system.A.toarray().tolist(),
        "b": oracle.system.b.tolist(),
        "solution": oracle.solution.tolist(),
        "probability_map": oracle.probability_map.tolist(),
        "mask": oracle.mask.astype(np.uint8).tolist(),
        "touches_boundary": True,
        "model": {"beta": oracle.model.beta, "threshold": oracle.model.threshold},
        "solver": {
            "omega": oracle.solver.omega,
            "rtol": oracle.solver.rtol,
            "atol": oracle.solver.atol,
            "max_iterations": oracle.solver.max_iterations,
        },
        "initialization": "zero",
        "stopping_threshold": 2e-6,
        "solution_error_inf_max": 1e-6,
    }


def _esperado_fx04() -> dict[str, object]:
    return {
        "roi_shape": [4, 5, 6],
        "roi_origin_ijk": [10, 20, 30],
        "foreground_global_ijk": [12, 23, 34],
        "foreground_original_abc": [23, 5, 34],
        "foreground_local_ijk": [2, 3, 4],
        "foreground_local_flat_index": 82,
        "foreground_physical_ras_mm": [35, 39, 79],
        "seed_flat_indices": [0, 82],
        "foreground_stored_intensity": 23134,
        "foreground_scaled_intensity": 45268,
        "normalization_min": 39220,
        "normalization_max": 47350,
        "foreground_normalized_intensity": 6048 / 8130,
        "axial_slice_k": 34,
        "axial_view_shape": [26, 18],
        "axial_roi_mask_shape": [5, 4],
    }


def crear_paquete_3d() -> bytes:
    """Cada variante conserva su propio SHA-256; ZIP sin timestamps variables."""
    buffer = BytesIO()
    entries: list[dict[str, object]] = []
    with ZipFile(buffer, "w") as archive:
        for caso, esperado in ((crear_fx02(), _esperado_fx02()), (crear_fx04(), _esperado_fx04())):
            nii = codificar_nifti(caso)
            files = []
            for extension, content in ((".nii", nii), (".nii.gz", gzip.compress(nii, mtime=0))):
                filename = f"{caso.fixture_id}{extension}"
                archive.writestr(ZipInfo(filename), content)
                files.append({"filename": filename, "input_id": sha256(content).hexdigest()})
            info = _metadatos(caso)
            info["files"] = files
            info["expected"] = esperado
            entries.append(info)
        manifest = {"fixture_version": 1, "synthetic": True, "cases": entries}
        archive.writestr(
            ZipInfo("manifest.json"),
            json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        )
    return buffer.getvalue()


def escribir_paquete_3d(destino: Path) -> None:
    content = crear_paquete_3d()
    with destino.open("xb") as output:
        output.write(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="Ruta nueva del ZIP de fixtures")
    args = parser.parse_args()
    escribir_paquete_3d(args.destino)


if __name__ == "__main__":
    main()
