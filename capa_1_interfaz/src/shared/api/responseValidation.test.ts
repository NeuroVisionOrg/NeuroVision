import { describe, expect, it, vi } from 'vitest'

import type { EvaluationRequest, InputMode, MetricsDTO, SegmentRequest } from '../types/contracts'

import {
  NeuroVisionClient,
  isReconstructed2D,
  isReconstructed3D,
  toRunSnapshot,
} from './neurovisionApi'
import { parseMetrics, parsePreview, parseRun } from './responseValidation'

function fixture(mode: InputMode) {
  const common = {
    contract_version: '2' as const,
    request_id: '11111111-1111-1111-1111-111111111111',
    input_id: 'a'.repeat(64),
    preparation_version: 'v1',
    model: { beta: 0, threshold: 0.5 },
    solver: { omega: 1.2, rtol: 1e-6, atol: 1e-10, max_iterations: 2000 },
  }
  const request: SegmentRequest =
    mode === '2d'
      ? {
          ...common,
          mode: '2d',
          work_shape: [2, 2],
          roi: { x_min: 0, y_min: 0, x_max: 2, y_max: 2 },
          seeds: [
            { x: 0, y: 0, label: 'foreground' },
            { x: 1, y: 1, label: 'background' },
          ],
        }
      : {
          ...common,
          mode: '3d',
          work_shape: [2, 2, 2],
          roi: { i_min: 0, j_min: 0, k_min: 0, i_max: 2, j_max: 2, k_max: 2 },
          seeds: [
            { i: 0, j: 0, k: 0, label: 'foreground' },
            { i: 1, j: 1, k: 1, label: 'background' },
          ],
        }
  const identity = [
    [1, 0, 0, 0],
    [0, 1, 0, 0],
    [0, 0, 1, 0],
    [0, 0, 0, 1],
  ]
  const geometry =
    mode === '2d'
      ? {
          mode,
          original_shape: [2, 2],
          work_shape: [2, 2],
          source_format: 'PNG',
        }
      : {
          mode,
          original_shape: [2, 2, 2],
          work_shape: [2, 2, 2],
          source_format: 'NIFTI',
          H_original: identity,
          H_work: identity,
          T_work_to_original: identity,
          spacing_mm: [1, 1, 1],
          units: 'mm',
          axis_codes: ['R', 'A', 'S'],
          affine_source: 'sform',
        }
  const mask = {
    dtype: 'uint8',
    shape: request.work_shape,
    order: 'C',
    encoding: 'base64',
    data: mode === '2d' ? 'AQAAAA==' : 'AQAAAAAAAAA=',
  }
  const mesh =
    mode === '2d'
      ? {
          status: 'NOT_APPLICABLE',
          reason: null,
          vertices: null,
          faces: null,
          frame: null,
          units: null,
          warnings: [],
        }
      : {
          status: 'PARTIAL',
          reason: null,
          frame: 'RAS+',
          units: 'mm',
          warnings: [],
          vertices: {
            dtype: 'float32_le',
            shape: [3, 3],
            order: 'C',
            encoding: 'base64',
            data: 'AAAAAAAAAAAAAAAAAACAPwAAAAAAAAAAAAAAAAAAgD8AAAAA',
          },
          faces: {
            dtype: 'uint32_le',
            shape: [1, 3],
            order: 'C',
            encoding: 'base64',
            data: 'AAAAAAEAAAACAAAA',
          },
        }
  const result = {
    contract_version: '2',
    request_id: request.request_id,
    input_id: request.input_id,
    preparation_version: request.preparation_version,
    run_id: '22222222-2222-2222-2222-222222222222',
    system_id: 'b'.repeat(64),
    geometry,
    roi: request.roi,
    seeds: request.seeds,
    effective_model: {
      ...request.model,
      connectivity: mode === '2d' ? 4 : 6,
      boundary_policy: 'roi_only_v1',
      weight_policy: 'intensity_exponential_v1',
      normalization_policy: 'roi_minmax_v1',
      probability_atol: 0,
    },
    effective_solver: {
      ...request.solver,
      method: 'sor',
      initialization: 'zero',
      stopping_threshold: 1e-6,
    },
    normalization_record: {
      minimum: 0,
      maximum: 1,
      policy: 'roi_minmax_v1',
      constant_intensity: false,
    },
    solver: {
      method: 'sor',
      status: 'CONVERGED',
      iterations: 1,
      sweeps: 1,
      initial_residual: 1,
      final_residual: 1e-8,
      residual_history: [1, 1e-8],
      elapsed_seconds: 0.01,
      omega_used: request.solver.omega,
      rtol: request.solver.rtol,
      atol: request.solver.atol,
      max_iterations: request.solver.max_iterations,
      stopping_threshold: 1e-6,
      initialization: 'zero',
      failure_code: null,
      failed_at_sweep: null,
    },
    reconstruction: {
      status: 'OK',
      mask,
      boundary_mask: mode === '2d' ? mask : null,
      touches_boundary: true,
      warnings: [],
    },
    mesh,
    graph: { status: 'UNAVAILABLE', reason: 'GRAPH_UNAVAILABLE', png_base64: null },
    errors: [],
    warnings: [],
  }
  return { request, result }
}

describe('regresiones del contrato de ejecución HTTP v2', () => {
  for (const mode of ['2d', '3d'] as const) {
    it(`acepta un resultado coherente ${mode} y rechaza identidad o configuración ajena`, () => {
      const { request, result } = fixture(mode)
      expect(parseRun(result, request).solver.status).toBe('CONVERGED')
      expect(() => parseRun({ ...result, request_id: 'otro' }, request)).toThrow('identidad')
      expect(() =>
        parseRun(
          { ...result, effective_solver: { ...result.effective_solver, omega: 1.9 } },
          request,
        ),
      ).toThrow('omega')
    })
    it(`rechaza historial inconsistente y máscara no binaria ${mode}`, () => {
      const { request, result } = fixture(mode)
      expect(() =>
        parseRun({ ...result, solver: { ...result.solver, residual_history: [1] } }, request),
      ).toThrow('historial')
      const mask = {
        ...result.reconstruction.mask,
        data: mode === '2d' ? 'AgAAAA==' : 'AgAAAAAAAAA=',
      }
      expect(() =>
        parseRun({ ...result, reconstruction: { ...result.reconstruction, mask } }, request),
      ).toThrow('mascara binaria')
    })
  }
  it('acepta un fallo de malla 3D sin invalidar la reconstrucción', () => {
    const { request, result } = fixture('3d')
    const mesh = {
      status: 'FAILED',
      reason: 'MESH_GENERATION_FAILED',
      vertices: null,
      faces: null,
      frame: null,
      units: null,
      warnings: [],
    }
    const parsed = parseRun({ ...result, mesh }, request)
    expect(parsed.reconstruction.status).toBe('OK')
    expect(parsed.mesh.status).toBe('FAILED')
    expect(toRunSnapshot(parsed).reconstruction.status).toBe('OK')
  })
  it('rechaza una superficie completa cuando la región toca el límite de ROI', () => {
    const { request, result } = fixture('3d')
    expect(() => parseRun({ ...result, mesh: { ...result.mesh, status: 'OK' } }, request)).toThrow(
      'mesh marco',
    )
  })
  it('no admite máscara válida de una ejecución no convergente', () => {
    const { request, result } = fixture('2d')
    const short: SegmentRequest = { ...request, solver: { ...request.solver, max_iterations: 1 } }
    const failed = {
      ...result,
      effective_solver: { ...result.effective_solver, max_iterations: 1 },
      solver: {
        ...result.solver,
        status: 'MAX_ITERATIONS',
        max_iterations: 1,
        final_residual: 0.1,
        residual_history: [1, 0.1],
      },
    }
    expect(() => parseRun(failed, short)).toThrow('reconstruction OK')
    expect(
      parseRun(
        {
          ...failed,
          reconstruction: {
            status: 'NOT_RUN',
            mask: null,
            boundary_mask: null,
            touches_boundary: null,
            warnings: [],
          },
        },
        short,
      ).solver.status,
    ).toBe('MAX_ITERATIONS')
  })
})

describe('regresiones del contrato de métricas HTTP v2', () => {
  it('acepta métricas vinculadas a la ejecución y rechaza identidad o valores inválidos', () => {
    const { request, result } = fixture('2d')
    const snapshot = toRunSnapshot(parseRun(result, request))
    if (!isReconstructed2D(snapshot)) throw new Error('Fixture 2D inválido')
    const association = {
      input_id: snapshot.input_id,
      reference_id: 'c'.repeat(64),
      evidence: 'documented_pair' as const,
      confirmed: true as const,
      authorized_use: true as const,
    }
    const evaluation: EvaluationRequest = {
      contract_version: '2',
      snapshot,
      reference_policy: 'BRISC_BIN_128',
      association,
    }
    const metrics = {
      contract_version: '2',
      run_id: snapshot.run_id,
      mode: '2d',
      domain: 'roi',
      reference_id: association.reference_id,
      reference_policy: evaluation.reference_policy,
      foreground_count: 1,
      reference_count: 1,
      true_positives: 1,
      false_positives: 0,
      false_negatives: 0,
      dice: 1,
      iou: 1,
      volume_mm3: null,
    }
    expect(parseMetrics(metrics, evaluation).dice).toBe(1)
    expect(() => parseMetrics({ ...metrics, run_id: 'otro' }, evaluation)).toThrow(
      'identidad de metricas',
    )
    expect(() => parseMetrics({ ...metrics, reference_id: 'd'.repeat(64) }, evaluation)).toThrow(
      'identidad de metricas',
    )
    expect(() => parseMetrics({ ...metrics, dice: 1.1 }, evaluation)).toThrow('dice')
    expect(() => parseMetrics({ ...metrics, volume_mm3: 1 }, evaluation)).toThrow('volume_mm3')
  })
})

describe('transporte de evaluación y exportación HTTP v2', () => {
  for (const mode of ['2d', '3d'] as const) {
    it(`evalúa y exporta ${mode} sin solicitar otra segmentación`, async () => {
      const { request, result } = fixture(mode)
      const snapshot = toRunSnapshot(parseRun(result, request))

      const association = {
        input_id: snapshot.input_id,
        reference_id: 'c'.repeat(64),
        evidence: 'documented_pair' as const,
        confirmed: true as const,
        authorized_use: true as const,
      }

      let evaluation: EvaluationRequest

      if (isReconstructed2D(snapshot)) {
        evaluation = {
          contract_version: '2',
          snapshot,
          association,
          reference_policy: 'BRISC_BIN_128',
        }
      } else if (isReconstructed3D(snapshot)) {
        evaluation = {
          contract_version: '2',
          snapshot,
          association,
          reference_policy: 'ITKSNAP_LABEL_2',
        }
      } else {
        throw new Error('Fixture sin reconstrucción')
      }

      const metrics: MetricsDTO = {
        contract_version: '2',
        run_id: snapshot.run_id,
        mode,
        domain: 'roi',
        reference_id: association.reference_id,
        reference_policy: evaluation.reference_policy,
        foreground_count: 1,
        reference_count: 1,
        true_positives: 1,
        false_positives: 0,
        false_negatives: 0,
        dice: 1,
        iou: 1,
        volume_mm3: mode === '3d' ? 1 : null,
      }

      const fetchMock = vi
        .fn<typeof fetch>()
        .mockResolvedValueOnce(
          new Response(JSON.stringify(metrics), {
            status: 200,
            headers: { 'content-type': 'application/json' },
          }),
        )
        .mockResolvedValueOnce(
          new Response('dice,iou\\n1,1\\n', {
            status: 200,
            headers: { 'content-type': 'text/csv' },
          }),
        )

      const client = new NeuroVisionClient('/api/v1', fetchMock)

      const image = new Blob(['original-sintético'])
      const reference = new Blob(['referencia-sintética'])
      const signal = new AbortController().signal
      const saved = structuredClone(snapshot)

      const evaluated = await client.evaluate(image, reference, evaluation, signal)

      expect(evaluated).toEqual(metrics)

      const [url, init] = fetchMock.mock.calls[0] ?? []

      expect(url).toBe('/api/v1/evaluar')
      expect(init?.method).toBe('POST')
      expect(init?.signal).toBe(signal)

      const form = init?.body

      if (!(form instanceof FormData)) {
        throw new Error('Evaluación sin multipart')
      }

      const sentImage = form.get('image')
      const sentReference = form.get('reference')

      if (!(sentImage instanceof Blob) || !(sentReference instanceof Blob)) {
        throw new Error('Archivos ausentes del multipart')
      }

      expect(await sentImage.text()).toBe(await image.text())
      expect(await sentReference.text()).toBe(await reference.text())
      expect(form.get('request')).toBe(JSON.stringify(evaluation))

      const exportRequest = {
        contract_version: '2' as const,
        export_kind: 'numeric_csv' as const,
        snapshot,
        metrics: evaluated,
      }

      const exported = await client.exportResult(exportRequest)

      expect(exported.mediaType).toBe('text/csv')
      expect(exported.blob.size).toBeGreaterThan(0)

      const exportForm = fetchMock.mock.calls[1]?.[1]?.body

      if (!(exportForm instanceof FormData)) {
        throw new Error('Exportación sin multipart')
      }

      expect(exportForm.get('request')).toBe(JSON.stringify(exportRequest))
      expect(exportForm.has('image')).toBe(false)

      expect(fetchMock.mock.calls.map(([endpoint]) => endpoint)).toEqual([
        '/api/v1/evaluar',
        '/api/v1/exportar',
      ])

      expect(snapshot).toEqual(saved)
    })
  }
})

function previewFixture(mode: InputMode, dims: readonly number[]) {
  const { result } = fixture(mode)
  const elements = dims.reduce((a, b) => a * b, 1)

  return {
    contract_version: '2',
    input_id: result.input_id,
    preparation_version: result.preparation_version,
    geometry: {
      ...result.geometry,
      original_shape: [...dims],
      work_shape: [...dims],
    },
    view: {
      dtype: 'uint8',
      shape: [...dims],
      order: 'C',
      encoding: 'base64',
      data: btoa('\x00'.repeat(elements)),
    },
    display_min: 0,
    display_max: 255,
    warnings: [],
  }
}

describe('compatibilidad con el perfil real 2D', () => {
  it.each([
    [128, 128],
    [256, 256],
    [512, 512],
    [512, 256],
  ])('admite previsualizacion 2D de %i por %i', (height, width) => {
    const dims = [height, width]
    const preview = previewFixture('2d', dims)

    expect(parsePreview(preview, '2d').geometry.work_shape).toEqual(dims)
  })

  it.each([
    [513, 1],
    [1, 513],
  ])('rechaza dominio 2D fuera del limite: %i por %i', (height, width) => {
    const preview = previewFixture('2d', [height, width])

    expect(() => parsePreview(preview, '2d')).toThrow('work_shape')
  })

  it.each([
    [128, 2, 2],
    [32, 32, 32],
  ])('conserva dominio 3D permitido: %i por %i por %i', (i, j, k) => {
    const dims = [i, j, k]
    const preview = previewFixture('3d', dims)

    expect(parsePreview(preview, '3d').geometry.work_shape).toEqual(dims)
  })

  it.each([
    [129, 2, 2],
    [33, 32, 32],
  ])('rechaza dominio 3D excesivo: %i por %i por %i', (i, j, k) => {
    const dims = [i, j, k]
    const preview = previewFixture('3d', dims)

    expect(() => parsePreview(preview, '3d')).toThrow('work_shape')
  })

  it('rechaza geometria original 3D fuera del presupuesto', () => {
    const preview = previewFixture('3d', [2, 2, 2])

    preview.geometry.original_shape = [129, 2, 2]

    expect(() => parsePreview(preview, '3d')).toThrow('original_shape')
  })

  it('acepta un resultado 2D sobre 512 por 512 con ROI acotada', () => {
    const { request, result } = fixture('2d')

    if (request.mode !== '2d') throw new Error('Fixture incompatible')

    const expanded: SegmentRequest = {
      ...request,
      work_shape: [512, 512],
    }

    const response = {
      ...result,
      geometry: {
        ...result.geometry,
        original_shape: [512, 512],
        work_shape: [512, 512],
      },
    }

    const parsed = parseRun(response, expanded)

    expect(parsed.solver.status).toBe('CONVERGED')
    expect(parsed.geometry.work_shape).toEqual([512, 512])
    expect(parsed.reconstruction.mask?.shape).toEqual([2, 2])
    expect(toRunSnapshot(parsed).geometry.work_shape).toEqual([512, 512])
  })
})
