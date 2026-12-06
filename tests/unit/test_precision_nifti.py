"""Regresiones DT3-AUD-01 desde NIfTI hasta la vista y la ROI públicas."""

import nibabel as nib
import numpy as np
import pytest

from capa_3_traduccion.api_publica import leer_datos, preparar_roi, previsualizar
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.geometria import InputMode
from contratos.imagen import SeedLabel
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection

_LIMITES = DataReadLimits(max_axis_length=5, max_domain_elements=5, max_decompressed_bytes=4096)


def leer(valores, pendiente=1.0, offset=0.0):
    """Crea un NIfTI-1 con tipo explícito para mantener los 64 bits originales."""
    arreglo = np.asarray(valores).reshape(1, 1, -1)
    imagen = nib.Nifti1Image(arreglo, np.eye(4), dtype=arreglo.dtype)
    imagen.header.set_xyzt_units("mm")
    imagen.header.set_slope_inter(pendiente, offset)
    return leer_datos(imagen.to_bytes(), InputMode.THREE_D, limits=_LIMITES)


def preparar(datos, inicio=0):
    """Prepara tres vóxeles contiguos con una semilla en cada extremo."""
    roi = ROI3DSelection(0, 0, inicio, 1, 1, inicio + 3)
    marcas = Seed3DSelection(
        (
            Seed3D(0, 0, inicio, SeedLabel.BACKGROUND),
            Seed3D(0, 0, inicio + 2, SeedLabel.FOREGROUND),
        )
    )
    return preparar_roi(datos, (roi, marcas))


@pytest.mark.parametrize(
    "tipo,base", [(np.int64, 2**53), (np.uint64, 2**53), (np.int64, -(2**53) - 2)]
)
def test_contraste_entero_exacto(tipo, base):
    originales = np.array([base, base + 1, base + 2], dtype=tipo)
    datos = leer(originales)
    vista = previsualizar(datos)
    roi = preparar(datos)
    np.testing.assert_array_equal(vista.uint8_view.ravel(), [0, 128, 255])
    np.testing.assert_array_equal(roi.normalized.voxels.ravel(), [0, 0.5, 1])
    np.testing.assert_array_equal(datos.intensities.ravel(), originales)
    assert not roi.normalization_record.constant_intensity


def test_distancias_enteras_al_cruzar_cero():
    datos = leer(np.array([-(2**63), 0, 2**62], dtype=np.int64))
    np.testing.assert_allclose(preparar(datos).normalized.voxels.ravel(), [0, 2 / 3, 1])


def test_rango_global_y_local():
    base = 2**53
    datos = leer(np.array([base, base + 2, base + 3, base + 4, base + 8], dtype=np.uint64))
    np.testing.assert_array_equal(previsualizar(datos).uint8_view.ravel(), [0, 64, 96, 128, 255])
    np.testing.assert_array_equal(preparar(datos, 1).normalized.voxels.ravel(), [0, 0.5, 1])


def test_extremos_no_representables_se_rechazan_en_ambas_rutas():
    datos = leer(np.array([2**64 - 3, 2**64 - 2, 2**64 - 1], dtype=np.uint64))
    for operacion in (previsualizar, preparar):
        with pytest.raises(DataReadError) as fallo:
            operacion(datos)
        assert fallo.value.code == DataReadCode.UNSUPPORTED_FORMAT


@pytest.mark.parametrize("tipo", [np.int64, np.uint64, np.float32, np.float64])
def test_escala_extrema_con_contraste_verificable(tipo):
    datos = leer(np.array([0, 1, 2], dtype=tipo), pendiente=2.0**80, offset=2.0**81)
    np.testing.assert_array_equal(previsualizar(datos).uint8_view.ravel(), [0, 128, 255])
    np.testing.assert_array_equal(preparar(datos).normalized.voxels.ravel(), [0, 0.5, 1])


@pytest.mark.parametrize("tipo", [np.int64, np.uint64, np.float32, np.float64])
def test_escala_que_oculta_el_voxel_intermedio_se_rechaza(tipo):
    with pytest.raises(DataReadError) as fallo:
        leer(np.array([0, 1, 2], dtype=tipo), offset=float(2**53))
    assert fallo.value.code == DataReadCode.UNSUPPORTED_FORMAT


def test_constante_y_escala_negativa():
    valores = np.array([2, 2, 2], dtype=np.int16)
    datos = leer(valores, pendiente=-2.0, offset=10.0)
    np.testing.assert_array_equal(datos.intensities.ravel(), [6, 6, 6])
    np.testing.assert_array_equal(previsualizar(datos).uint8_view.ravel(), [0, 0, 0])
    assert preparar(datos).normalization_record.constant_intensity


def test_float64_subnormal_se_rechaza_si_pierde_el_contraste_al_escalar():
    minimo = np.nextafter(0.0, 1.0)
    with pytest.raises(DataReadError) as fallo:
        leer(np.array([0.0, minimo, minimo * 2]), pendiente=0.5)
    assert fallo.value.code == DataReadCode.UNSUPPORTED_FORMAT
