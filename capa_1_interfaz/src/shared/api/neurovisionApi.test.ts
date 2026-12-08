import { describe, expect, it, vi } from 'vitest'

import type { ErrorDTO, PreviewDTO, RunResultDTO } from '../types/contracts'

import {
  NeuroVisionApiError,
  NeuroVisionClient,
  isReconstructed2D,
  toRunSnapshot,
} from './neurovisionApi'

describe('NeuroVisionClient', () => {
  it('envía multipart/form-data en previewInput y parsea PreviewDTO v2', async () => {
    const mockPreview: PreviewDTO = {
      contract_version: '2',
      input_id: 'a'.repeat(64),
      preparation_version: 'v1',
      geometry: {
        mode: '2d',
        original_shape: [4, 4],
        work_shape: [4, 4],
        source_format: 'PNG',
      },
      view: {
        dtype: 'uint8',
        shape: [4, 4],
        order: 'C',
        encoding: 'base64',
        data: 'AAAAAAAAAAAAAAAAAAAAAA==',
      },
      display_min: 0,
      display_max: 255,
      warnings: [],
    }

    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      new Response(JSON.stringify(mockPreview), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      }),
    )

    const client = new NeuroVisionClient('/api/v1', fetchMock)
    const file = new Blob([new Uint8Array([1, 2, 3])], { type: 'image/png' })
    const result = await client.previewInput(file, '2d')

    expect(result.input_id).toBe('a'.repeat(64))
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe('/api/v1/previsualizar')
    expect(init?.method).toBe('POST')
    expect(init?.body).toBeInstanceOf(FormData)
  })

  it('traduce ErrorDTO v2 a NeuroVisionApiError con código y etapa', async () => {
    const errorPayload: ErrorDTO = {
      contract_version: '2',
      error: {
        stage: 'selection',
        code: 'MISSING_SEED_CLASS',
        message: 'Marque semillas de primer plano y fondo.',
        request_id: '11111111-1111-1111-1111-111111111111',
      },
    }

    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      new Response(JSON.stringify(errorPayload), {
        status: 422,
        headers: { 'content-type': 'application/json' },
      }),
    )

    const client = new NeuroVisionClient('/api/v1', fetchMock)
    await expect(client.checkHealth()).rejects.toMatchObject({
      name: 'NeuroVisionApiError',
      status: 422,
      code: 'MISSING_SEED_CLASS',
      stage: 'selection',
    } satisfies Partial<NeuroVisionApiError>)
  })

  it('extrae RunSnapshotDTO válido desde RunResultDTO 2D convergente', () => {
    const runResult: RunResultDTO = {
      contract_version: '2',
      request_id: '11111111-1111-1111-1111-111111111111',
      run_id: '22222222-2222-2222-2222-222222222222',
      input_id: 'b'.repeat(64),
      preparation_version: 'v1',
      system_id: 'c'.repeat(64),
      geometry: {
        mode: '2d',
        original_shape: [2, 2],
        work_shape: [2, 2],
        source_format: 'PNG',
      },
      roi: { x_min: 0, y_min: 0, x_max: 2, y_max: 2 },
      seeds: [
        { x: 0, y: 0, label: 'foreground' },
        { x: 1, y: 1, label: 'background' },
      ],
      effective_model: {
        beta: 90,
        threshold: 0.5,
        connectivity: 4,
        boundary_policy: 'roi_only_v1',
        weight_policy: 'intensity_exponential_v1',
        normalization_policy: 'roi_minmax_v1',
        probability_atol: 0,
      },
      effective_solver: {
        method: 'sor',
        omega: 1.4,
        rtol: 1e-6,
        atol: 1e-10,
        max_iterations: 500,
        stopping_threshold: 1e-6,
        initialization: 'zero',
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
        iterations: 3,
        sweeps: 3,
        initial_residual: 1,
        final_residual: 1e-11,
        residual_history: [1, 1e-4, 1e-8, 1e-11],
        elapsed_seconds: 0.002,
        omega_used: 1.4,
        rtol: 1e-6,
        atol: 1e-10,
        max_iterations: 500,
        stopping_threshold: 1e-6,
        initialization: 'zero',
        failure_code: null,
        failed_at_sweep: null,
      },
      reconstruction: {
        status: 'OK',
        mask: {
          dtype: 'uint8',
          shape: [2, 2],
          order: 'C',
          encoding: 'base64',
          data: 'AQAAAA==',
        },
        boundary_mask: {
          dtype: 'uint8',
          shape: [2, 2],
          order: 'C',
          encoding: 'base64',
          data: 'AQAAAA==',
        },
        touches_boundary: true,
        warnings: [],
      },
      mesh: { status: 'NOT_APPLICABLE' },
      graph: { status: 'UNAVAILABLE', reason: 'GRAPH_UNAVAILABLE' },
      errors: [],
      warnings: [],
    }

    const snapshot = toRunSnapshot(runResult)
    expect(isReconstructed2D(snapshot)).toBe(true)
    expect('mesh' in snapshot).toBe(false)
    expect('graph' in snapshot).toBe(false)
  })
})

describe('validación estructural de HTTP v2', () => {
  it('rechaza una previsualización 200 que no respeta el contrato', async () => {
    const mock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(new Response(JSON.stringify({ contract_version: '1' }), { status: 200 }))
    const client = new NeuroVisionClient('/api/v1', mock)
    await expect(client.previewInput(new Blob(['fixture']), '2d')).rejects.toThrow(
      'HTTP v2 incompatible',
    )
  })
  it('rechaza health exitoso de otro servicio', async () => {
    const mock = vi
      .fn<typeof fetch>()
      .mockResolvedValue(
        new Response(JSON.stringify({ service: 'otro', status: 'ok' }), { status: 200 }),
      )
    await expect(new NeuroVisionClient('/api/v1', mock).checkHealth()).rejects.toThrow(
      'health incompatible',
    )
  })
})
