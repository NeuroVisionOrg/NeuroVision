"""Genera bajo demanda un ZIP FX-07 con archivos y manifiesto de expectativas."""

import argparse
import gzip
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import nibabel as nib
import numpy as np
from numpy.typing import NDArray

from tests.apoyo.fixtures_aceptacion_3d import codificar_nifti
from tests.apoyo.oraculos_aceptacion_3d import crear_fx02
from tests.apoyo.oraculos_aceptacion_invalidos import (
    ArchivoFX07,
    archivos_fx07_2d,
    arreglo_fx07,
    grafo_fx07,
    mascaras_fx07,
    selecciones_fx07,
)


def _nifti(datos: NDArray[np.generic], affine: NDArray[np.float64], units: str = "mm") -> bytes:
    image = nib.Nifti1Image(datos, affine)
    image.header.set_xyzt_units(units)
    image.set_sform(affine, code=1)
    image.set_qform(affine, code=0)
    image.header.set_slope_inter(1.0, 0.0)
    return image.to_bytes()


def _cambiar_afin(raw: bytes, affine: NDArray[np.float64], *, qform: bool) -> bytes:
    # Alterar solo el encabezado de un NIfTI valido. No actualizar el affine
    # del objeto imagen (el escritor podria reparar el defecto deliberado).
    header = nib.Nifti1Header(raw[:348], check=False)
    if qform:
        header.set_qform(affine, code=1)
    else:
        header.set_sform(affine, code=1)
    return header.binaryblock + raw[348:]


def archivos_fx07_3d() -> tuple[ArchivoFX07, ...]:
    case = crear_fx02()
    raw = codificar_nifti(case)
    identity = np.eye(4, dtype=np.float64)
    nonfinite = case.stored.astype(np.float32)
    nonfinite[0, 0, 0] = np.nan
    conflict = identity.copy()
    conflict[0, 3] = 10.0
    oblique = np.array(
        [[0.6, -0.8, 0, 0], [0.8, 0.6, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]],
        dtype=np.float64,
    )
    geometry_cases = (
        ("4d", _nifti(case.stored[..., None], identity)),
        ("units", _nifti(case.stored, identity, units="unknown")),
        ("anisotropy", _nifti(case.stored, np.diag([1.0, 1.0, 2.0, 1.0]))),
        ("oblique", _nifti(case.stored, oblique)),
        ("singular", _cambiar_afin(raw, np.diag([0.0, 1.0, 1.0, 1.0]), qform=False)),
        ("ambiguous", _cambiar_afin(raw, conflict, qform=True)),
    )
    return (
        *(
            ArchivoFX07(f"FX-07-{name}.nii", content, "3d", "input", "UNSUPPORTED_GEOMETRY", 422)
            for name, content in geometry_cases
        ),
        ArchivoFX07(
            "FX-07-nonfinite.nii", _nifti(nonfinite, identity), "3d", "input", "INVALID_IMAGE", 422
        ),
        ArchivoFX07(
            "FX-07-truncado.nii.gz",
            gzip.compress(raw, mtime=0)[:-8],
            "3d",
            "input",
            "INVALID_IMAGE",
            422,
        ),
    )


def crear_paquete_invalidos() -> bytes:
    buffer = BytesIO()
    files = []
    with ZipFile(buffer, "w") as archive:
        for case in (*archivos_fx07_2d(), *archivos_fx07_3d()):
            archive.writestr(ZipInfo(case.filename), case.content)
            files.append(
                {
                    "filename": case.filename,
                    "input_id": sha256(case.content).hexdigest(),
                    "mode": case.mode,
                    "stage": case.stage,
                    "expected_code": case.code,
                    "expected_http_status": case.http_status,
                }
            )
        masks = {
            name: {"shape": list(mask.shape), "mask": mask.astype(np.uint8).tolist()}
            for name, mask in mascaras_fx07().items()
        }
        manifest = {
            "fixture_version": 1,
            "synthetic": True,
            "fixture_id": "FX-07",
            "files": files,
            "selection_fragments": [
                {"name": case.name, "fragment": case.fragment, "expected_code": case.code}
                for case in selecciones_fx07()
            ],
            "graphs": grafo_fx07(),
            "isolated_mesh_masks": masks,
            "truncated_array": arreglo_fx07(),
        }
        archive.writestr(
            ZipInfo("manifest.json"),
            json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        )
    return buffer.getvalue()


def escribir_paquete_invalidos(destino: Path) -> None:
    content = crear_paquete_invalidos()
    with destino.open("xb") as output:
        output.write(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="Ruta nueva del ZIP de fixtures")
    args = parser.parse_args()
    escribir_paquete_invalidos(args.destino)


if __name__ == "__main__":
    main()
