"""Comprueba el punto de entrada ASGI con proveedores reales."""

import csv
import json
from base64 import b64decode
from gzip import compress
from hashlib import sha256
from io import BytesIO, StringIO
from itertools import product
from math import log
from uuid import uuid4

import nibabel as nib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from capa_2_control.api.dto_snapshot import RunSnapshotDTO
from main import app


def fixture(mode):
    """Entradas sinteticas con mascaras conocidas."""
    if mode == "2d":
        original = np.array(
            [[0, 0, 255], [0, 80, 80], [0, 80, 80]],
            dtype=np.uint8,
        )
        buffer = BytesIO()
        Image.fromarray(original).save(buffer, format="PNG")
        return (
            buffer.getvalue(),
            dict(x_min=1, y_min=1, x_max=3, y_max=3),
            [
                dict(x=1, y=1, label="background"),
                dict(x=2, y=1, label="foreground"),
            ],
            2.0,
            np.array([[0, 1], [0, 1]], dtype=np.uint8),
        )

    volume = np.zeros((5, 5, 5), dtype=np.int16)
    volume[2, 2, 3] = 100
    volume[0, 0, 0] = 200

    image = nib.Nifti1Image(volume, np.eye(4))
    image.header.set_xyzt_units("mm")

    seeds = [
        dict(
            i=i,
            j=j,
            k=k,
            label="foreground" if (i, j, k) == (2, 2, 3) else "background",
        )
        for i, j, k in product(range(1, 4), repeat=3)
        if (i, j, k) != (2, 2, 2)
    ]

    expected = np.zeros((3, 3, 3), dtype=np.uint8)
    expected[1, 1, 2] = 1

    return (
        compress(image.to_bytes()),
        dict(i_min=1, j_min=1, k_min=1, i_max=4, j_max=4, k_max=4),
        seeds,
        log(4),
        expected,
    )


def post(client, route, payload, content=None):
    """Envio multipart por la API HTTP real."""
    files = {"request": (None, json.dumps(payload), "application/json")}

    if content is not None:
        files["image"] = ("synthetic", content, "application/octet-stream")

    response = client.post(f"/api/v1/{route}", files=files)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"

    return response


def snapshot(result):
    return {key: result[key] for key in RunSnapshotDTO.model_fields}


def comprobar_csv(client, result):
    response = post(
        client,
        "exportar",
        {
            "contract_version": "2",
            "export_kind": "numeric_csv",
            "snapshot": snapshot(result),
        },
    )

    rows = list(csv.DictReader(StringIO(response.content.decode("utf-8"))))

    history = result["solver"]["residual_history"]

    assert len(rows) == len(history)

    for index, row in enumerate(rows):
        assert row["run_id"] == result["run_id"]
        assert row["system_id"] == result["system_id"]
        assert row["status"] == result["solver"]["status"]
        assert int(row["iteration"]) == index
        assert float(row["residual"]) == history[index]
        assert row["dice"] == ""
        assert row["iou"] == ""


def test_rutas_publicadas():
    paths = app.openapi()["paths"]

    assert "/api/v1/health" in paths
    assert "/api/v1/previsualizar" in paths
    assert "/api/v1/segmentar" in paths
    assert "/api/v1/exportar" in paths
    assert "/api/v1/evaluar" in paths

    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        response = client.post("/api/v1/evaluar")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "MALFORMED_REQUEST"
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_segmentacion_real_y_exportaciones(mode):
    content, roi, seeds, beta, expected = fixture(mode)

    with TestClient(app) as client:
        preview = post(
            client,
            "previsualizar",
            {"contract_version": "2", "mode": mode},
            content,
        ).json()

        assert preview["input_id"] == sha256(content).hexdigest()

        request = {
            "contract_version": "2",
            "request_id": str(uuid4()),
            "input_id": preview["input_id"],
            "preparation_version": preview["preparation_version"],
            "mode": mode,
            "work_shape": preview["geometry"]["work_shape"],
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

        result = post(client, "segmentar", request, content).json()

        solver = result["solver"]

        assert solver["status"] == "CONVERGED"
        assert solver["iterations"] > 0
        assert solver["final_residual"] <= solver["stopping_threshold"]
        assert result["reconstruction"]["status"] == "OK"

        mask = result["reconstruction"]["mask"]

        actual = np.frombuffer(
            b64decode(mask["data"], validate=True),
            dtype=np.uint8,
        ).reshape(mask["shape"])

        np.testing.assert_array_equal(actual, expected)

        assert result["graph"]["status"] == "OK"

        with Image.open(BytesIO(b64decode(result["graph"]["png_base64"]))) as graph:
            assert graph.format == "PNG"
            graph.load()

        if mode == "3d":
            assert result["mesh"]["status"] == "PARTIAL"
            assert result["mesh"]["frame"] == "RAS+"
            assert result["mesh"]["units"] == "mm"
        else:
            assert result["mesh"]["status"] == "NOT_APPLICABLE"

        comprobar_csv(client, result)

        payload = {
            "contract_version": "2",
            "export_kind": "processed_png",
            "snapshot": snapshot(result),
        }

        if mode == "3d":
            payload["slice_index"] = 3

        response = post(client, "exportar", payload, content)

        with Image.open(BytesIO(response.content)) as image:
            assert image.format == "PNG"

            if mode == "2d":
                assert image.size == (3, 3)
                assert image.getpixel((2, 1)) == (255, 200, 0)
                assert image.getpixel((2, 2)) == (255, 200, 0)
                assert image.getpixel((1, 1)) == (80, 80, 80)
            else:
                assert image.size == (5, 5)
                assert image.getpixel((2, 2)) == (64, 159, 149)

        request["request_id"] = str(uuid4())
        request["solver"]["omega"] = 0.8
        request["solver"]["max_iterations"] = 1

        failed = post(client, "segmentar", request, content).json()

        assert failed["system_id"] == result["system_id"]
        assert failed["run_id"] != result["run_id"]
        assert failed["solver"]["status"] == "MAX_ITERATIONS"
        assert failed["reconstruction"]["status"] == "NOT_RUN"
        assert failed["reconstruction"]["mask"] is None

        assert failed["mesh"]["status"] == ("NOT_RUN" if mode == "3d" else "NOT_APPLICABLE")

        comprobar_csv(client, failed)
