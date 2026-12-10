"""Pruebas de las cinco operaciones públicas de Servicios con datos sintéticos."""

import csv
import json
from dataclasses import asdict, replace
from io import BytesIO, StringIO
from uuid import UUID

import numpy as np
import pytest
from PIL import Image

from capa_5_servicios import api_publica as servicios
from contratos.datos import AlignedReference, ReferencePolicy
from contratos.exportacion import NumericDiagnostic, NumericExportData, ProcessedImageExportData
from contratos.fallos_segmentacion import (
    ExportLimitError,
    InvalidReferenceError,
    InvalidResultError,
)
from contratos.geometria import InputGeometry, InputMode
from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig, NormalizationRecord
from contratos.resultados import SolverStatus
from contratos.segmentacion import VolumeSegmentationResult
from contratos.servicios import MeshStatus
from tests.apoyo.oraculos_aceptacion_resultados import oraculo_fx06, oraculos_fx08
from tests.unit.test_reconstruccion import diagnostico


def referencia_2d(mask):
    """Asocia una máscara de prueba a una ROI y a la política del modo 2D."""
    alto, ancho = mask.shape
    geo = InputGeometry(InputMode.TWO_D, mask.shape, mask.shape, "PNG")
    return AlignedReference(
        geo, ROISelection(0, 0, ancho, alto), mask, "ref", ReferencePolicy.BRISC_BIN_128
    )


@pytest.mark.parametrize("caso", oraculos_fx08(), ids=lambda caso: caso.name)
def test_metricas_contra_oraculos(caso):
    salida = servicios.calcular_metricas(caso.mask, referencia_2d(caso.reference))
    assert (salida.true_positives, salida.false_positives, salida.false_negatives) == caso.counts
    assert (salida.dice, salida.iou) == (caso.dice, caso.iou)


def test_metricas_rechazan_tipo_y_forma():
    mask = np.zeros((2, 3), dtype=bool)
    ref = referencia_2d(mask)
    with pytest.raises(InvalidResultError):
        servicios.calcular_metricas(mask.astype(np.uint8), ref)
    with pytest.raises(InvalidReferenceError):
        servicios.calcular_metricas(mask[:1], ref)


def test_metricas_3d():
    caso = oraculo_fx06()
    ref = AlignedReference(
        caso.geometry, caso.roi, caso.mask, "ref3d", ReferencePolicy.ITKSNAP_LABEL_2
    )
    salida = servicios.calcular_metricas(caso.mask, ref)
    assert salida.mode == InputMode.THREE_D
    assert salida.reference_id == ref.reference_id
    assert salida.true_positives == 27
    assert salida.iou == 1


def volumen(mask, toca):
    """Completa el contrato de segmentación usado por el fantoma físico FX-06."""
    caso = oraculo_fx06()
    return VolumeSegmentationResult(
        caso.geometry, caso.roi, 0.5, mask.astype(float), mask, diagnostico(np.array([0.5])), toca
    )


def test_malla_en_mm_y_con_caras_exteriores():
    caso = oraculo_fx06()
    salida = servicios.generar_malla(volumen(caso.mask, False))
    assert salida.status == MeshStatus.OK
    mesh = salida.mesh
    assert mesh is not None
    np.testing.assert_allclose(mesh.vertices.min(axis=0), caso.physical_min)
    np.testing.assert_allclose(mesh.vertices.max(axis=0), caso.physical_max)
    tri = mesh.vertices[mesh.faces]
    normales = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    centro = (np.array(caso.physical_min) + caso.physical_max) / 2
    assert np.all((normales * (tri.mean(axis=1) - centro)).sum(axis=1) > 0)


def test_malla_parcial_abierta():
    mask = oraculo_fx06().mask.copy()
    mask[:3, 3:6, 1:4] = True
    salida = servicios.generar_malla(volumen(mask, True))
    assert salida.status == MeshStatus.PARTIAL
    assert salida.mesh is not None
    caras = salida.mesh.faces
    bordes = np.sort(np.concatenate([caras[:, [0, 1]], caras[:, [1, 2]], caras[:, [2, 0]]]), axis=1)
    _, repeticiones = np.unique(bordes, axis=0, return_counts=True)
    assert np.any(repeticiones == 1)


@pytest.mark.parametrize("valor", [False, True])
def test_malla_uniforme(valor):
    mask = np.full(oraculo_fx06().mask.shape, valor)
    salida = servicios.generar_malla(volumen(mask, valor))
    assert salida.status == MeshStatus.UNAVAILABLE
    assert salida.mesh is None and salida.reason


def test_grafica_historial_y_vacio():
    diag = diagnostico(np.array([0.5]))
    archivo = servicios.generar_grafica(diag)
    assert archivo is not None
    with Image.open(BytesIO(archivo.content)) as imagen:
        assert imagen.format == "PNG"
        imagen.verify()
    fallo = replace(
        diag,
        status=SolverStatus.NUMERICAL_FAILURE,
        solution=None,
        iterations=0,
        sweeps=0,
        initial_residual=None,
        final_residual=None,
        residual_history=(),
        failure_code="INICIAL",
    )
    assert servicios.generar_grafica(fallo) is None


@pytest.mark.parametrize("modo", [InputMode.TWO_D, InputMode.THREE_D])
def test_exportar_plano(modo):
    es_2d = modo == InputMode.TWO_D
    vista = np.full((4, 5), 80, dtype=np.uint8)
    mask = np.array([[True, False], [False, True]])
    data = ProcessedImageExportData(
        run_id=UUID(int=1),
        mode=modo,
        preparation_version="1",
        slice_index=None if es_2d else 7,
        view=vista,
        mask=mask,
        boundary_mask=np.array([[True, False], [False, False]]) if es_2d else None,
        origin_xy=(2, 1),
    )
    archivo = servicios.exportar_imagen(data, max_bytes=4096)
    assert archivo.filename == data.filename
    with Image.open(BytesIO(archivo.content)) as imagen:
        assert imagen.size == (5, 4)
        assert imagen.getpixel((2, 1)) == ((255, 200, 0) if es_2d else (40, 135, 125))
        assert imagen.getpixel((2, 2)) == (80, 80, 80)
        assert imagen.getpixel((0, 0)) == (80, 80, 80)
    assert np.all(vista == 80)
    with pytest.raises(ExportLimitError):
        servicios.exportar_imagen(data, max_bytes=len(archivo.content) - 1)


def resumen():
    """Construye el mismo tipo de resumen numérico que entrega Control."""
    solver = diagnostico(np.array([0.5]))
    diag = NumericDiagnostic(
        **{k: getattr(solver, k) for k in NumericDiagnostic.__dataclass_fields__}
    )
    roi = ROISelection(0, 0, 2, 2)
    semillas = SeedSelection((Seed(0, 0, SeedLabel.BACKGROUND), Seed(1, 1, SeedLabel.FOREGROUND)))
    return NumericExportData(
        run_id=UUID(int=2),
        system_id="a" * 64,
        mode=InputMode.TWO_D,
        preparation_version=" =1+2",
        selection=(roi, semillas),
        model=ModelConfig(beta=2.0),
        normalization=NormalizationRecord(0, 255),
        connectivity=4,
        probability_atol=0,
        diagnostic=diag,
        reconstruction_status="OK",
    )


def test_csv_historial_limites_y_texto_externo():
    data = resumen()
    archivo = servicios.exportar_numerico(data, max_bytes=8192)
    filas = list(csv.DictReader(StringIO(archivo.content.decode("utf-8"))))
    assert [r["iteration"] for r in filas] == ["0", "1"]
    assert [float(r["residual"]) for r in filas] == list(data.diagnostic.residual_history)
    assert filas[0]["dice"] == ""
    assert filas[0]["preparation_version"] == "' =1+2"
    assert json.loads(filas[0]["roi"])["x_max"] == 2

    # SV-AUD-01: conservar las semillas completas en la primera fila.
    semillas_esperadas = json.loads(json.dumps(asdict(data.selection[1])))
    assert json.loads(filas[0]["seeds"]) == semillas_esperadas

    # Las filas posteriores no deben repetir las semillas.
    assert all(fila["seeds"] == "" for fila in filas[1:])

    # Las demás columnas deben conservar sus valores.
    for fila in filas[1:]:
        for columna in filas[0]:
            if columna not in {"seeds", "iteration", "residual"}:
                assert fila[columna] == filas[0][columna]

    with pytest.raises(ExportLimitError):
        servicios.exportar_numerico(data, max_bytes=len(archivo.content) - 1)


def test_csv_fallo_sin_historial():
    data = resumen()
    diag = replace(
        data.diagnostic,
        residual_history=(),
        initial_residual=None,
        final_residual=None,
        iterations=0,
        sweeps=0,
        status=SolverStatus.NUMERICAL_FAILURE,
        failure_code="INICIAL",
    )
    salida = servicios.exportar_numerico(
        replace(data, diagnostic=diag, reconstruction_status="NOT_RUN"), max_bytes=8192
    )
    (fila,) = csv.DictReader(StringIO(salida.content.decode()))
    assert (fila["iteration"], fila["residual"], fila["failure_code"]) == ("", "", "INICIAL")
    # Incluso sin historial, la fila diagnóstica conserva las semillas.
    semillas_esperadas = json.loads(json.dumps(asdict(data.selection[1])))
    assert json.loads(fila["seeds"]) == semillas_esperadas


def test_csv_estres_sv_aud_01():
    """Valida 2048 semillas y 2001 residuos dentro del presupuesto de 4 MiB."""
    data = resumen()
    limite = 4 * 1024 * 1024

    # Construir una ROI con espacio suficiente para todas las semillas.
    roi = ROISelection(0, 0, 64, 64)

    # Generar 2048 semillas únicas de ambas clases.
    semillas = SeedSelection(
        tuple(
            Seed(
                indice % 64,
                indice // 64,
                SeedLabel.FOREGROUND if indice % 2 == 0 else SeedLabel.BACKGROUND,
            )
            for indice in range(2048)
        )
    )

    # Simular un historial de 2000 barridos y el residuo inicial.
    historial = tuple(1.0 / (indice + 1) for indice in range(2001))

    diag = replace(
        data.diagnostic,
        residual_history=historial,
        initial_residual=historial[0],
        final_residual=historial[-1],
        iterations=2000,
        sweeps=2000,
        max_iterations=2000,
        status=SolverStatus.MAX_ITERATIONS,
        failure_code=None,
        failed_at_sweep=None,
    )

    data = replace(
        data,
        selection=(roi, semillas),
        diagnostic=diag,
        reconstruction_status="NOT_RUN",
    )

    # Exportar utilizando el presupuesto real de 4 MiB.
    archivo = servicios.exportar_numerico(data, max_bytes=limite)

    # Comprobar que el archivo no supera el límite.
    assert 0 < len(archivo.content) <= limite

    filas = list(csv.DictReader(StringIO(archivo.content.decode("utf-8"))))

    # Conservar las 2001 entradas del historial.
    assert len(filas) == 2001
    assert [int(fila["iteration"]) for fila in filas] == list(range(2001))
    assert [float(fila["residual"]) for fila in filas] == list(historial)

    # Conservar las 2048 semillas completas y en el mismo orden.
    semillas_esperadas = json.loads(json.dumps(asdict(semillas)))
    assert json.loads(filas[0]["seeds"]) == semillas_esperadas

    # Evitar la repetición de semillas en las siguientes 2000 filas.
    assert all(fila["seeds"] == "" for fila in filas[1:])

    # Comprobar que las demás columnas permanecen intactas.
    for fila in filas[1:]:
        for columna in filas[0]:
            if columna not in {"seeds", "iteration", "residual"}:
                assert fila[columna] == filas[0][columna]

    # Verificar que la protección del presupuesto sigue funcionando.
    with pytest.raises(ExportLimitError):
        servicios.exportar_numerico(data, max_bytes=len(archivo.content) - 1)

    print(f"\nCSV de estrés: {len(archivo.content):,} bytes")
