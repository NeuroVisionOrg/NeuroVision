"""Regresiones IN-04 sobre la composicion real del piloto."""

import csv
import json
from copy import deepcopy
from dataclasses import asdict
from io import BytesIO, StringIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from capa_4_metodos import api_publica as metodos
from capa_5_servicios import api_publica as servicios
from contratos.fallos_segmentacion import ExportUnavailableError
from main import app
from tests.apoyo.fixtures_aceptacion_2d import crear_fx01, crear_fx03
from tests.apoyo.fixtures_aceptacion_3d import codificar_nifti
from tests.apoyo.oraculos_aceptacion_3d import crear_fx02, crear_fx04
from tests.integration.test_composicion_piloto import post, snapshot


def _entrada(client, mode):
    case = crear_fx03() if mode == "2d" else crear_fx04()
    content = case.png() if mode == "2d" else codificar_nifti(case)

    preview = post(
        client,
        "previsualizar",
        {"contract_version": "2", "mode": mode},
        content,
    ).json()

    request = {
        "contract_version": "2",
        "input_id": preview["input_id"],
        "preparation_version": preview["preparation_version"],
        "mode": mode,
        "work_shape": preview["geometry"]["work_shape"],
        "roi": asdict(case.roi),
        "seeds": [asdict(seed) for seed in case.seeds.seeds],
        "model": {"beta": 0.0, "threshold": 0.5},
        "solver": {
            "omega": 1.8 if mode == "2d" else 1.2,
            "rtol": 1e-6,
            "atol": 1e-10,
            "max_iterations": 2000,
        },
    }

    return content, request


def _segmentar(client, content, base, **changes):
    payload = deepcopy(base)
    payload.update(deepcopy(changes))
    payload["request_id"] = str(uuid4())

    result = post(client, "segmentar", payload, content).json()

    assert result["request_id"] == payload["request_id"]
    assert result["input_id"] == payload["input_id"]
    assert result["solver"]["status"] == "CONVERGED"
    assert result["reconstruction"]["status"] == "OK"

    assert result["solver"]["final_residual"] <= result["solver"]["stopping_threshold"]

    for key, value in payload["solver"].items():
        assert result["effective_solver"][key] == value

    for key, value in payload["model"].items():
        assert result["effective_model"][key] == value

    return result


def _variantes(client, mode, content, request):
    solver = dict(
        request["solver"],
        omega=1.9 if mode == "2d" else 1.8,
    )

    roi = dict(request["roi"])
    axis = "x_max" if mode == "2d" else "i_max"
    roi[axis] -= 1

    seeds = deepcopy(request["seeds"])

    for seed in seeds:
        seed["label"] = "background" if seed["label"] == "foreground" else "foreground"

    changes = {
        "B": {"solver": solver},
        "C": {"solver": dict(solver, rtol=1e-5)},
        "D": {
            "solver": solver,
            "model": dict(request["model"], beta=1.0),
        },
        "E": {"solver": solver, "roi": roi},
        "F": {"solver": solver, "seeds": seeds},
    }

    return {key: _segmentar(client, content, request, **change) for key, change in changes.items()}


def _diferencias(first, second):
    assert first.keys() == second.keys()

    return {key for key in first if first[key] != second[key]}


def _comprobar_identidades(results):
    a, b, c, d, e, f = (results[key] for key in "ABCDEF")

    assert len({result["run_id"] for result in results.values()}) == 6

    assert a["system_id"] == b["system_id"] == c["system_id"]

    assert _diferencias(
        a["effective_solver"],
        b["effective_solver"],
    ) == {"omega"}

    assert _diferencias(
        a["effective_solver"],
        c["effective_solver"],
    ) == {"omega", "rtol", "stopping_threshold"}

    assert a["effective_model"] == b["effective_model"] == c["effective_model"]

    assert len({result["system_id"] for result in (a, d, e, f)}) == 4

    assert a["reconstruction"]["mask"] != f["reconstruction"]["mask"]


def _payload(result, kind, mode):
    payload = {
        "contract_version": "2",
        "export_kind": kind,
        "snapshot": deepcopy(snapshot(result)),
    }

    if kind == "processed_png" and mode == "3d":
        payload["slice_index"] = 34

    return payload


def _csv(client, result, mode):
    response = post(
        client,
        "exportar",
        _payload(result, "numeric_csv", mode),
    )

    assert response.headers["content-type"].startswith("text/csv")
    assert result["run_id"] in response.headers["content-disposition"]

    rows = list(csv.DictReader(StringIO(response.content.decode("utf-8"))))

    solver = result["solver"]
    history = solver["residual_history"]

    assert len(rows) == len(history)

    for index, row in enumerate(rows):
        assert row["run_id"] == result["run_id"]
        assert row["system_id"] == result["system_id"]
        assert row["status"] == solver["status"]
        assert float(row["omega"]) == solver["omega_used"]
        assert float(row["rtol"]) == solver["rtol"]
        assert float(row["atol"]) == solver["atol"]
        assert int(row["iteration"]) == index
        assert float(row["residual"]) == history[index]
        assert row["dice"] == ""
        assert row["iou"] == ""

    return response.content


def _png(client, result, mode, content):
    response = post(
        client,
        "exportar",
        _payload(result, "processed_png", mode),
        content,
    )

    assert response.headers["content-type"] == "image/png"
    assert result["run_id"] in response.headers["content-disposition"]

    with Image.open(BytesIO(response.content)) as image:
        assert image.format == "PNG"
        image.load()

    return response.content


def _rechazo(client, payload, code, content=None):
    files = {
        "request": (None, json.dumps(payload), "application/json"),
    }

    if content is not None:
        files["image"] = ("synthetic", content, "application/octet-stream")

    response = client.post("/api/v1/exportar", files=files)

    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code
    assert response.headers["cache-control"] == "no-store"
    assert "content-disposition" not in response.headers


def _comprobar_original(client, result, mode):
    content = crear_fx01().png() if mode == "2d" else codificar_nifti(crear_fx02())

    _rechazo(
        client,
        _payload(result, "processed_png", mode),
        "INPUT_MISMATCH",
        content,
    )


def _comprobar_recuperacion(client, result, mode, expected):
    with patch.object(
        servicios,
        "exportar_numerico",
        side_effect=ExportUnavailableError("fallo sintetico"),
    ):
        _rechazo(
            client,
            _payload(result, "numeric_csv", mode),
            "EXPORT_NOT_AVAILABLE",
        )

    assert _csv(client, result, mode) == expected


def _comprobar_png_distinto(first, second, mode):
    point = (34, 25) if mode == "2d" else (12, 23)

    with (
        Image.open(BytesIO(first)) as image_a,
        Image.open(BytesIO(second)) as image_f,
    ):
        assert image_a.getpixel(point) != image_f.getpixel(point)


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_comparacion_y_exportacion_real(mode):
    with (
        TestClient(app) as client,
        patch.object(
            metodos,
            "resolver_sor",
            wraps=metodos.resolver_sor,
        ) as spy,
    ):
        content, request = _entrada(client, mode)

        a = _segmentar(client, content, request)

        saved = deepcopy(snapshot(a))

        csv_a = _csv(client, a, mode)
        png_a = _png(client, a, mode, content)

        assert spy.call_count == 1

        results = {"A": a} | _variantes(client, mode, content, request)

        _comprobar_identidades(results)

        assert spy.call_count == 6

        assert _csv(client, a, mode) == csv_a
        assert _png(client, a, mode, content) == png_a

        _csv(client, results["B"], mode)

        png_f = _png(client, results["F"], mode, content)

        _comprobar_png_distinto(png_a, png_f, mode)

        _comprobar_original(client, a, mode)

        _comprobar_recuperacion(client, a, mode, csv_a)

        assert snapshot(a) == saved

        assert spy.call_count == 6
