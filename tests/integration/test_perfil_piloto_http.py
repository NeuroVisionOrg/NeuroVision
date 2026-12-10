"""Regresion HTTP del piloto y del perfil optativo para imagenes 2D."""

import json
from base64 import b64decode
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

import nibabel as nib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from capa_2_control.configuracion import limites_piloto_sintetico
from capa_3_traduccion import api_publica as traduccion
from capa_4_metodos import api_publica as metodos
from main import app, crear_app_perfil_demostracion, crear_app_perfil_real_2d
from tests.integration.test_composicion_piloto import comprobar_csv, fixture, post, snapshot
from tests.integration.test_evaluacion_composicion import (
    _comprobar_csv,
    _metricas,
    _payload,
    _png,
    _segmentar,
)
from tests.integration.test_evaluacion_referencia_real import (
    _crear_referencia_real,
)
from tests.integration.test_fixtures_resultados_http_v2 import generar_ejemplos


def test_perfil_piloto_conserva_los_26_ejemplos_http() -> None:
    baseline = generar_ejemplos()
    pilot = generar_ejemplos(limits=limites_piloto_sintetico())
    assert len(pilot["examples"]) == 26
    assert pilot == baseline


def _imagen(width, height, fmt):
    y, x = np.indices((height, width))
    pixels = (255 * (x + y) / max(1, width + height - 2)).astype(np.uint8)

    with BytesIO() as buffer:
        Image.fromarray(pixels).convert("RGB").save(buffer, format=fmt)
        return buffer.getvalue()


def _volumen(shape):
    image = nib.Nifti1Image(np.zeros(shape, dtype=np.int16), np.eye(4))
    image.header.set_xyzt_units("mm")
    return image.to_bytes()


def _http(client, route, payload, *, image=None, reference=None):
    files = {"request": (None, json.dumps(payload), "application/json")}

    if image is not None:
        files["image"] = ("synthetic", image, "application/octet-stream")

    if reference is not None:
        files["reference"] = ("synthetic-reference", reference, "application/octet-stream")

    response = client.post(f"/api/v1/{route}", files=files)

    assert response.headers["cache-control"] == "no-store"
    return response


def _rechazado(response, code):
    assert response.status_code == 413, response.text
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_perfil_real_2d_admite_512_sin_cambiar_piloto(fmt):
    content = _imagen(512, 512, fmt)
    payload = {"contract_version": "2", "mode": "2d"}

    with TestClient(app) as client:
        _rechazado(
            _http(client, "previsualizar", payload, image=content),
            "DECOMPRESSED_LIMIT",
        )

    with TestClient(crear_app_perfil_real_2d()) as client:
        preview = post(client, "previsualizar", payload, content).json()

    assert preview["input_id"] == sha256(content).hexdigest()
    assert preview["geometry"]["original_shape"] == [512, 512]
    assert preview["geometry"]["work_shape"] == [512, 512]
    view = preview["view"]
    assert view["dtype"] == "uint8"
    assert view["shape"] == [512, 512]
    assert view["order"] == "C"
    assert view["encoding"] == "base64"
    assert len(b64decode(view["data"], validate=True)) == 262144


@pytest.mark.parametrize("width,height", [(513, 1), (1, 513)])
def test_perfil_real_2d_rechaza_ejes_excesivos(width, height):
    content = _imagen(width, height, "PNG")

    with TestClient(crear_app_perfil_real_2d()) as client:
        response = _http(
            client,
            "previsualizar",
            {"contract_version": "2", "mode": "2d"},
            image=content,
        )

    _rechazado(response, "DECOMPRESSED_LIMIT")


@pytest.mark.parametrize(
    "shape,allowed",
    [
        ((128, 2, 2), True),
        ((32, 32, 32), True),
        ((129, 2, 2), False),
        ((33, 32, 32), False),
    ],
)
def test_perfil_real_2d_conserva_admision_3d(shape, allowed):
    content = _volumen(shape)
    payload = {"contract_version": "2", "mode": "3d"}

    with TestClient(crear_app_perfil_real_2d()) as client:
        response = _http(client, "previsualizar", payload, image=content)

    if allowed:
        assert response.status_code == 200, response.text
        assert response.json()["geometry"]["work_shape"] == list(shape)
    else:
        _rechazado(response, "DECOMPRESSED_LIMIT")


@pytest.mark.parametrize("side", [32, 64])
def test_perfil_real_2d_flujo_integral(side):
    content = _imagen(512, 512, "JPEG")
    x0, y0 = 200, 180

    roi = {
        "x_min": x0,
        "y_min": y0,
        "x_max": x0 + side,
        "y_max": y0 + side,
    }

    seeds = [
        dict(x=x, y=y, label=label)
        for y in range(y0, y0 + side)
        for x, label in (
            (x0, "background"),
            (x0 + side - 1, "foreground"),
        )
    ]

    # Solucion analitica independiente para beta=0.
    oracle = np.zeros((side, side), dtype=np.uint8)
    oracle[:, side // 2 :] = 1

    reference = _crear_referencia_real("2d", content, roi, oracle)

    with (
        TestClient(crear_app_perfil_real_2d()) as client,
        patch.object(metodos, "resolver_sor", wraps=metodos.resolver_sor) as solver,
        patch.object(
            traduccion,
            "preparar_referencia",
            wraps=traduccion.preparar_referencia,
        ) as reference_spy,
    ):
        preview = post(
            client,
            "previsualizar",
            {"contract_version": "2", "mode": "2d"},
            content,
        ).json()

        request = {
            "contract_version": "2",
            "request_id": str(uuid4()),
            "input_id": preview["input_id"],
            "preparation_version": preview["preparation_version"],
            "mode": "2d",
            "work_shape": [512, 512],
            "roi": roi,
            "seeds": seeds,
            "model": {"beta": 0.0, "threshold": 0.5},
            "solver": {
                "omega": 1.9,
                "rtol": 1e-8,
                "atol": 1e-10,
                "max_iterations": 2000,
            },
        }

        result = post(client, "segmentar", request, content).json()

        assert result["solver"]["status"] == "CONVERGED"
        assert result["reconstruction"]["status"] == "OK"
        assert result["graph"]["status"] == "OK"
        assert solver.call_count == 1
        assert reference_spy.call_count == 0

        mask = result["reconstruction"]["mask"]
        actual = np.frombuffer(
            b64decode(mask["data"], validate=True),
            dtype=np.uint8,
        ).reshape(mask["shape"])

        np.testing.assert_array_equal(actual, oracle)

        saved = deepcopy(snapshot(result))

        metrics = _metricas(client, content, reference, _payload(result, "2d", reference))

        assert metrics["dice"] == metrics["iou"] == 1.0
        assert metrics["true_positives"] == side**2 // 2
        assert metrics["false_positives"] == 0
        assert metrics["false_negatives"] == 0

        _comprobar_csv(client, result, metrics)

        png = _png(client, content, result, "2d")

        with Image.open(BytesIO(png)) as image:
            assert image.size == (512, 512)

        assert snapshot(result) == saved
        assert solver.call_count == 1
        assert reference_spy.call_count == 1

        if side == 64:
            invalid = deepcopy(request)
            invalid["request_id"] = str(uuid4())
            invalid["roi"]["x_max"] += 1

            response = _http(client, "segmentar", invalid, image=content)

            _rechazado(response, "ROI_LIMIT")
            assert solver.call_count == 1


def test_perfil_real_2d_conserva_flujo_integral_3d():
    case = fixture("3d")
    content, roi, _, _, oracle = case
    reference = _crear_referencia_real("3d", content, roi, oracle)

    with (
        TestClient(crear_app_perfil_real_2d()) as client,
        patch.object(metodos, "resolver_sor", wraps=metodos.resolver_sor) as solver,
    ):
        result = _segmentar(client, "3d", case)

        assert result["mesh"]["status"] == "PARTIAL"

        metrics = _metricas(client, content, reference, _payload(result, "3d", reference))

        assert metrics["dice"] == metrics["iou"] == 1.0

        _comprobar_csv(client, result, metrics)

        with Image.open(BytesIO(_png(client, content, result, "3d"))) as image:
            assert image.size == (5, 5)

        assert solver.call_count == 1


@pytest.mark.parametrize("shape", [(129, 5, 5), (33, 32, 32)])
def test_perfil_real_2d_rechaza_geometria_3d_declarada_excesiva(shape):
    case = fixture("3d")
    content, roi, seeds, beta, oracle = case
    reference = _crear_referencia_real("3d", content, roi, oracle)

    with TestClient(crear_app_perfil_real_2d()) as client:
        result = _segmentar(client, "3d", case)

        forwarded = deepcopy(snapshot(result))
        forwarded["geometry"]["original_shape"] = list(shape)
        forwarded["geometry"]["work_shape"] = list(shape)

        evaluation = _payload(result, "3d", reference)
        evaluation["snapshot"] = forwarded

        segment = {
            "contract_version": "2",
            "request_id": str(uuid4()),
            "input_id": result["input_id"],
            "preparation_version": result["preparation_version"],
            "mode": "3d",
            "work_shape": list(shape),
            "roi": roi,
            "seeds": seeds,
            "model": {"beta": beta, "threshold": 0.5},
            "solver": {
                "omega": 1.0,
                "rtol": 1e-10,
                "atol": 1e-12,
                "max_iterations": 200,
            },
        }

        numeric = {
            "contract_version": "2",
            "export_kind": "numeric_csv",
            "snapshot": forwarded,
        }

        processed = {
            "contract_version": "2",
            "export_kind": "processed_png",
            "snapshot": forwarded,
            "slice_index": 3,
        }

        with (
            patch.object(metodos, "resolver_sor", wraps=metodos.resolver_sor) as solver,
            patch.object(traduccion, "leer_datos", wraps=traduccion.leer_datos) as reader,
        ):
            cases = [
                ("segmentar", segment, content, None),
                ("evaluar", evaluation, content, reference),
                ("exportar", numeric, None, None),
                ("exportar", processed, content, None),
            ]

            for route, payload, image, ref in cases:
                response = _http(
                    client,
                    route,
                    payload,
                    image=image,
                    reference=ref,
                )

                _rechazado(response, "DECOMPRESSED_LIMIT")

            solver.assert_not_called()
            reader.assert_not_called()


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_perfil_demostracion_frontera_roi(mode):
    if mode == "2d":
        content = _imagen(512, 512, "PNG")
        roi = dict(x_min=0, x_max=128, y_min=0, y_max=128)
        seeds = [
            dict(x=1, y=1, label="background"),
            dict(x=126, y=126, label="foreground"),
        ]
        expanded_axis = "x_max"
    else:
        content = _volumen((32, 32, 17))
        roi = dict(i_min=0, i_max=32, j_min=0, j_max=32, k_min=0, k_max=16)
        seeds = [
            dict(i=1, j=1, k=1, label="background"),
            dict(i=30, j=30, k=14, label="foreground"),
        ]
        expanded_axis = "k_max"

    with (
        TestClient(crear_app_perfil_demostracion()) as client,
        patch.object(metodos, "resolver_sor", wraps=metodos.resolver_sor) as solver,
    ):
        preview = post(
            client,
            "previsualizar",
            {"contract_version": "2", "mode": mode},
            content,
        ).json()

        request = {
            "contract_version": "2",
            "request_id": str(uuid4()),
            "input_id": preview["input_id"],
            "preparation_version": preview["preparation_version"],
            "mode": mode,
            "work_shape": preview["geometry"]["work_shape"],
            "roi": roi,
            "seeds": seeds,
            "model": {"beta": 0.0, "threshold": 0.5},
            "solver": {
                "omega": 1.0,
                "rtol": 1e-6,
                "atol": 1e-10,
                "max_iterations": 1,
            },
        }

        # Un barrido verifica admision sin exigir convergencia universal.
        result = post(client, "segmentar", request, content).json()

        solver.assert_called_once()
        assert solver.call_args.args[0].n == 16_382
        assert result["solver"]["status"] == "MAX_ITERATIONS"
        assert result["reconstruction"]["status"] == "NOT_RUN"

        comprobar_csv(client, result)

        excessive = deepcopy(request)
        excessive["request_id"] = str(uuid4())
        excessive["roi"][expanded_axis] += 1

        _rechazado(
            _http(client, "segmentar", excessive, image=content),
            "ROI_LIMIT",
        )
        solver.assert_called_once()

        with TestClient(crear_app_perfil_real_2d()) as previous:
            _rechazado(
                _http(previous, "segmentar", request, image=content),
                "ROI_LIMIT",
            )
            _rechazado(
                _http(
                    previous,
                    "exportar",
                    {
                        "contract_version": "2",
                        "export_kind": "numeric_csv",
                        "snapshot": snapshot(result),
                    },
                ),
                "ROI_LIMIT",
            )

        solver.assert_called_once()
