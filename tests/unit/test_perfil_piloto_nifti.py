"""Presupuestos de archivo sobre NIfTI sinteticos, no pruebas de lector real."""

import gzip
from collections.abc import Callable
from io import BytesIO
from zipfile import ZipFile

import pytest

from capa_2_control.configuracion import limites_piloto_sintetico
from tests.apoyo.fixtures_aceptacion_3d import crear_paquete_3d
from tests.apoyo.fixtures_aceptacion_resultados import crear_paquete_resultados


@pytest.mark.parametrize("factory", [crear_paquete_3d, crear_paquete_resultados])
def test_archivos_nifti_y_referencias_dentro_del_perfil(factory: Callable[[], bytes]) -> None:
    limits = limites_piloto_sintetico()
    with ZipFile(BytesIO(factory())) as archive:
        names = [name for name in archive.namelist() if name.endswith((".nii", ".nii.gz"))]
        assert len(names) == 4
        for name in names:
            content = archive.read(name)
            limits.validar_archivo(len(content))
            # Solo archivos diminutos de nuestros generadores; no es un lector acotado.
            raw = gzip.decompress(content) if name.endswith(".gz") else content
            limits.validar_descompresion(len(raw))
