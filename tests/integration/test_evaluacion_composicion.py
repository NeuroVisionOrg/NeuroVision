"""EV-C01: composicion real salvo la preparacion de referencias.

El doble devuelve oraculos locales prefijados, nunca la mascara producida
por SOR. No lee archivos de referencia, no acredita su admision y no se
incorpora a main.py. El proveedor de Traduccion se verifica por separado.
"""

import csv
import json
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from io import StringIO
from unittest.mock import Mock
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient

from capa_2_control.api.app import create_app
from capa_2_control.api.evaluacion import ConfiguracionEvaluacionHTTP
from capa_2_control.api.exportacion import ConfiguracionExportacionHTTP
from capa_2_control.api.segmentacion import ConfiguracionSegmentacionHTTP
from capa_2_control.casos_uso.ejecucion_segmentacion import OperacionesSegmentacion
from capa_2_control.casos_uso.evaluacion import EvaluationOperations
from capa_2_control.casos_uso.exportacion import ProcessedExportOperations
from capa_2_control.configuracion import limites_piloto_sintetico
from capa_3_traduccion import api_publica as traduccion
from capa_4_metodos import api_publica as metodos
from capa_5_servicios import api_publica as servicios
from contratos.datos import AlignedReference, ReferencePolicy
from contratos.fallos_segmentacion import InvalidReferenceError
from tests.integration.test_composicion_piloto import fixture, post, snapshot

_REF_A = b"EV-C01 synthetic reference A"
_REF_B = b"EV-C01 synthetic reference B"
_REF_INVALID = b"EV-C01 incompatible synthetic reference"


def _app_prueba():
    """Solo la instancia de prueba publica evaluacion; puertos compartidos."""
    return create_app(
        limites_piloto_sintetico(),
        segmentation=ConfiguracionSegmentacionHTTP(
            operaciones=OperacionesSegmentacion(
                translation=traduccion, numerical=metodos, services=servicios
            ),
            probability_atol=0.0,
            mesh_atol_mm=1e-5,
        ),
        evaluation=ConfiguracionEvaluacionHTTP(
            operaciones=EvaluationOperations(translation=traduccion, services=servicios),
            geometry_atol_mm=1e-5,
        ),
        exportation=ConfiguracionExportacionHTTP(
            numeric=servicios,
            processed=ProcessedExportOperations(translation=traduccion, services=servicios),
            geometry_atol_mm=1e-5,
        ),
    )


def _referencia_doble(mode, roi_expected, oracle):
    """Oraculos independientes de la ejecucion, con una variante conocida."""
    policy = ReferencePolicy.BRISC_BIN_128 if mode == "2d" else ReferencePolicy.ITKSNAP_LABEL_2

    def preparar(reference_content, data_geometry, roi, reference_policy, *, limits):
        assert data_geometry.mode.value == mode
        assert asdict(roi) == roi_expected
        assert reference_policy == policy
        assert limits.max_domain_elements == limites_piloto_sintetico().max_domain_elements
        if reference_content not in {_REF_A, _REF_B}:
            raise InvalidReferenceError("referencia incompatible de ensayo")
        mask = oracle.astype(np.bool_, copy=True)
        if reference_content == _REF_B:
            if mode == "2d":
                mask[0, 0] = True
                mask[0, 1] = False
            else:
                mask[1, 1, 1] = True
        return AlignedReference(
            data_geometry, roi, mask, sha256(reference_content).hexdigest(), reference_policy
        )

    return preparar


def _segmentar(client, mode, case):
    content, roi, seeds, beta, _oracle = case
    preview = post(client, "previsualizar", {"contract_version": "2", "mode": mode}, content).json()
    payload = {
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
    result = post(client, "segmentar", payload, content).json()
    assert result["solver"]["status"] == "CONVERGED"
    assert result["reconstruction"]["status"] == "OK"
    return result


def _payload(result, mode, reference):
    return {
        "contract_version": "2",
        "snapshot": deepcopy(snapshot(result)),
        "reference_policy": "BRISC_BIN_128" if mode == "2d" else "ITKSNAP_LABEL_2",
        "association": {
            "input_id": result["input_id"],
            "reference_id": sha256(reference).hexdigest(),
            "evidence": "manifest",
            "confirmed": True,
            "authorized_use": True,
        },
    }


def _evaluar(client, content, reference, payload):
    response = client.post(
        "/api/v1/evaluar",
        files={
            "image": ("synthetic-original", content, "application/octet-stream"),
            "reference": ("synthetic-reference", reference, "application/octet-stream"),
            "request": (None, json.dumps(payload), "application/json"),
        },
    )
    assert response.headers["cache-control"] == "no-store"
    return response


def _metricas(client, content, reference, payload):
    response = _evaluar(client, content, reference, payload)
    assert response.status_code == 200, response.text
    metrics = response.json()
    assert metrics["run_id"] == payload["snapshot"]["run_id"]
    assert metrics["reference_id"] == sha256(reference).hexdigest()
    assert metrics["reference_policy"] == payload["reference_policy"]
    assert metrics["domain"] == "roi"
    assert metrics["mode"] == payload["snapshot"]["geometry"]["mode"]
    return metrics


def _conteos(metrics):
    return tuple(
        metrics[key]
        for key in (
            "foreground_count",
            "reference_count",
            "true_positives",
            "false_positives",
            "false_negatives",
        )
    )


def _rechazos(client, content, result, mode):
    valid = _payload(result, mode, _REF_A)
    unconfirmed = deepcopy(valid)
    unconfirmed["association"]["confirmed"] = False
    invalid = _payload(result, mode, _REF_INVALID)
    cases = (
        (content, _REF_A + b"!", valid, "INVALID_REFERENCE"),
        (content + b"!", _REF_A, valid, "INPUT_MISMATCH"),
        (content, _REF_A, unconfirmed, "INVALID_REFERENCE"),
        (content, _REF_INVALID, invalid, "INVALID_REFERENCE"),
    )
    for original, reference, payload, code in cases:
        response = _evaluar(client, original, reference, payload)
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == code


def _png(client, content, result, mode):
    payload = {
        "contract_version": "2",
        "export_kind": "processed_png",
        "snapshot": snapshot(result),
    }
    if mode == "3d":
        payload["slice_index"] = 3
    return post(client, "exportar", payload, content).content


def _comprobar_csv(client, result, metrics):
    payload = {
        "contract_version": "2",
        "export_kind": "numeric_csv",
        "snapshot": snapshot(result),
        "metrics": metrics,
    }
    response = post(client, "exportar", payload)
    rows = list(csv.DictReader(StringIO(response.content.decode("utf-8"))))
    history = result["solver"]["residual_history"]
    assert len(rows) == len(history)
    for index, row in enumerate(rows):
        assert row["run_id"] == result["run_id"]
        assert row["system_id"] == result["system_id"]
        assert row["reference_id"] == metrics["reference_id"]
        assert row["domain"] == "roi"
        assert float(row["dice"]) == pytest.approx(metrics["dice"])
        assert float(row["iou"]) == pytest.approx(metrics["iou"])
        assert int(row["iteration"]) == index
        assert float(row["residual"]) == history[index]

    wrong = deepcopy(payload)
    wrong["metrics"]["run_id"] = str(uuid4())
    rejected = client.post(
        "/api/v1/exportar", files={"request": (None, json.dumps(wrong), "application/json")}
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["error"]["code"] == "INVALID_RESULT"
    assert rejected.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_evaluacion_composicion_con_referencia_doble(mode, monkeypatch):
    case = fixture(mode)
    content, roi, _seeds, _beta, oracle = case
    reference_spy = Mock(side_effect=_referencia_doble(mode, roi, oracle))
    solver_spy = Mock(wraps=metodos.resolver_sor)
    metrics_spy = Mock(wraps=servicios.calcular_metricas)
    # El unico puerto sustituido existe solo durante esta prueba.
    monkeypatch.setattr(traduccion, "preparar_referencia", reference_spy, raising=False)
    monkeypatch.setattr(metodos, "resolver_sor", solver_spy)
    monkeypatch.setattr(servicios, "calcular_metricas", metrics_spy)

    with TestClient(_app_prueba()) as client:
        result = _segmentar(client, mode, case)
        saved = deepcopy(snapshot(result))
        png = _png(client, content, result, mode)
        assert solver_spy.call_count == 1
        assert reference_spy.call_count == metrics_spy.call_count == 0

        a = _metricas(client, content, _REF_A, _payload(result, mode, _REF_A))
        b = _metricas(client, content, _REF_B, _payload(result, mode, _REF_B))
        expected_a = (2, 2, 2, 0, 0) if mode == "2d" else (1, 1, 1, 0, 0)
        expected_b = (2, 2, 1, 1, 1) if mode == "2d" else (1, 2, 1, 0, 1)
        assert _conteos(a) == expected_a
        assert _conteos(b) == expected_b
        assert a["dice"] == a["iou"] == 1.0
        assert b["dice"] == pytest.approx(0.5 if mode == "2d" else 2 / 3)
        assert b["iou"] == pytest.approx(1 / 3 if mode == "2d" else 0.5)
        assert a["reference_id"] != b["reference_id"]
        assert a["run_id"] == b["run_id"] == result["run_id"]
        assert reference_spy.call_count == metrics_spy.call_count == 2

        _rechazos(client, content, result, mode)
        assert reference_spy.call_count == 3
        assert metrics_spy.call_count == 2
        assert _metricas(client, content, _REF_A, _payload(result, mode, _REF_A)) == a
        _comprobar_csv(client, result, a)
        assert _png(client, content, result, mode) == png
        assert snapshot(result) == saved
        assert solver_spy.call_count == 1
        assert reference_spy.call_count == 4
        assert metrics_spy.call_count == 3
