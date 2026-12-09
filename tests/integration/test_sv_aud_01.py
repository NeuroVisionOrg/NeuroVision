"""Prueba de regresion HTTP para el hallazgo SV-AUD-01."""

import csv
import json
from dataclasses import asdict
from io import StringIO
from uuid import uuid4

from fastapi.testclient import TestClient

from main import app
from tests.apoyo.fixtures_aceptacion_3d import codificar_nifti
from tests.apoyo.oraculos_aceptacion_resultados import crear_fx05
from tests.integration.test_composicion_piloto import post, snapshot


def test_csv_fx05_16_sv_aud_01():
    """Exporta FX-05-16 con todas sus semillas e historial residual."""
    fantoma = crear_fx05(16)
    caso = fantoma.entrada
    contenido = codificar_nifti(caso)
    semillas = [asdict(seed) for seed in caso.seeds.seeds]
    limite = 4 * 1024 * 1024

    assert len(semillas) == 1353

    with TestClient(app) as client:
        # 1. Previsualizar el volumen mediante el backend real.
        preview = post(
            client,
            "previsualizar",
            {"contract_version": "2", "mode": "3d"},
            contenido,
        ).json()

        # 2. Reproducir la configuracion de la auditoria.
        request = {
            "contract_version": "2",
            "request_id": str(uuid4()),
            "input_id": preview["input_id"],
            "preparation_version": preview["preparation_version"],
            "mode": "3d",
            "work_shape": preview["geometry"]["work_shape"],
            "roi": asdict(caso.roi),
            "seeds": semillas,
            "model": {
                "beta": fantoma.model.beta,
                "threshold": fantoma.model.threshold,
            },
            "solver": {
                "omega": 1.9,
                "rtol": fantoma.solver.rtol,
                "atol": fantoma.solver.atol,
                "max_iterations": fantoma.solver.max_iterations,
            },
        }

        # 3. Ejecutar la segmentacion real.
        resultado = post(client, "segmentar", request, contenido).json()

        solver = resultado["solver"]
        historial = solver["residual_history"]

        assert solver["status"] == "CONVERGED"
        assert solver["sweeps"] == 135
        assert len(historial) == 136
        assert solver["omega_used"] == 1.9
        assert resultado["reconstruction"]["status"] == "OK"

        # 4. Exportar el resultado por HTTP.
        respuesta = post(
            client,
            "exportar",
            {
                "contract_version": "2",
                "export_kind": "numeric_csv",
                "snapshot": snapshot(resultado),
            },
        )

        assert respuesta.status_code == 200
        assert respuesta.headers["content-type"].startswith("text/csv")
        assert 0 < len(respuesta.content) <= limite
        assert int(respuesta.headers["content-length"]) == len(respuesta.content)

        filas = list(csv.DictReader(StringIO(respuesta.content.decode("utf-8"))))

        # 5. Verificar que el historial se conserva completo.
        assert len(filas) == len(historial)
        assert [int(fila["iteration"]) for fila in filas] == list(range(len(historial)))
        assert [float(fila["residual"]) for fila in filas] == historial

        # 6. Verificar las semillas completas y sin repeticiones.
        esperadas = json.loads(json.dumps({"seeds": semillas}))

        assert json.loads(filas[0]["seeds"]) == esperadas
        assert all(fila["seeds"] == "" for fila in filas[1:])

        # 7. Comprobar que las demas columnas no cambian.
        for fila in filas:
            assert fila["run_id"] == resultado["run_id"]
            assert fila["system_id"] == resultado["system_id"]

            for columna in filas[0]:
                if columna not in {"seeds", "iteration", "residual"}:
                    assert fila[columna] == filas[0][columna]

        print("\nFX-05-16: exportacion correcta")
        print(f"Semillas: {len(semillas)}")
        print(f"Barridos: {solver['sweeps']}")
        print(f"Entradas del historial: {len(historial)}")
        print(f"CSV: {len(respuesta.content):,} bytes")
        print(f"HTTP: {respuesta.status_code}")
