import { describe, expect, it } from 'vitest'

import type { RunResultDTO, RunSnapshotDTO } from '../../shared/types/contracts'

import { ComparisonStore } from './comparisonStore'

function createMockRun(
  runId: string,
  systemId: string,
  omega: number,
  sweeps: number,
): {
  result: RunResultDTO
  snapshot: RunSnapshotDTO
} {
  const common = {
    contract_version: '2' as const,
    request_id: '11111111-1111-1111-1111-111111111111',
    run_id: runId,
    input_id: 'a'.repeat(64),
    preparation_version: 'v1',
    system_id: systemId,
    geometry: {
      mode: '2d' as const,
      original_shape: [4, 4] as [number, number],
      work_shape: [4, 4] as [number, number],
      source_format: 'PNG',
    },
    roi: { x_min: 0, y_min: 0, x_max: 4, y_max: 4 },
    seeds: [
      { x: 1, y: 1, label: 'foreground' as const },
      { x: 2, y: 2, label: 'background' as const },
    ],
    effective_model: {
      beta: 90,
      threshold: 0.5,
      connectivity: 4 as const,
      boundary_policy: 'roi_only_v1' as const,
      weight_policy: 'intensity_exponential_v1' as const,
      normalization_policy: 'roi_minmax_v1' as const,
      probability_atol: 0,
    },
    effective_solver: {
      method: 'sor' as const,
      omega,
      rtol: 1e-6,
      atol: 1e-10,
      max_iterations: 500,
      stopping_threshold: 1e-6,
      initialization: 'zero' as const,
    },
    normalization_record: {
      minimum: 0,
      maximum: 1,
      policy: 'roi_minmax_v1' as const,
      constant_intensity: false,
    },
    solver: {
      method: 'sor' as const,
      status: 'CONVERGED' as const,
      iterations: sweeps,
      sweeps,
      initial_residual: 1,
      final_residual: 1e-8,
      residual_history: [1, 1e-4, 1e-8],
      elapsed_seconds: 0.005,
      omega_used: omega,
      rtol: 1e-6,
      atol: 1e-10,
      max_iterations: 500,
      stopping_threshold: 1e-6,
      initialization: 'zero' as const,
      failure_code: null,
      failed_at_sweep: null,
    },
    reconstruction: {
      status: 'OK' as const,
      mask: {
        dtype: 'uint8' as const,
        shape: [4, 4] as [number, number],
        order: 'C' as const,
        encoding: 'base64' as const,
        data: 'AAAAAAAAAAAAAAAAAAAAAA==',
      },
      boundary_mask: {
        dtype: 'uint8' as const,
        shape: [4, 4] as [number, number],
        order: 'C' as const,
        encoding: 'base64' as const,
        data: 'AAAAAAAAAAAAAAAAAAAAAA==',
      },
      touches_boundary: false,
      warnings: [],
    },
  }

  return {
    snapshot: common,
    result: {
      ...common,
      mesh: { status: 'NOT_APPLICABLE' },
      graph: { status: 'UNAVAILABLE', reason: 'GRAPH_UNAVAILABLE' },
      errors: [],
      warnings: [],
    },
  }
}

describe('ComparisonStore', () => {
  it('registra múltiples ejecuciones de SOR y verifica paridad de system_id', () => {
    const store = new ComparisonStore()
    const run1 = createMockRun('run-1', 'sys-same', 1.0, 48)
    const run2 = createMockRun('run-2', 'sys-same', 1.5, 19)

    store.recordRun(run1.result, run1.snapshot)
    store.recordRun(run2.result, run2.snapshot)

    expect(store.getEntries()).toHaveLength(2)
    expect(store.hasConsistentSystemId()).toBe(true)
    expect(store.getSelectedEntry()?.runId).toBe('run-2')

    const run3 = createMockRun('run-3', 'sys-different', 1.5, 22)
    store.recordRun(run3.result, run3.snapshot)
    expect(store.hasConsistentSystemId()).toBe(false)
  })
})

describe('comparación aislada de omega', () => {
  it('distingue tolerancias, modelo y sistemas aunque coincida system_id', () => {
    const store = new ComparisonStore()
    const a = createMockRun('a', 'sys', 1.2, 10)
    const b = createMockRun('b', 'sys', 1.8, 8)
    store.recordRun(a.result, a.snapshot)
    expect(store.hasOnlyOmegaChanges()).toBe(false)
    store.recordRun(b.result, b.snapshot)
    expect(store.hasOnlyOmegaChanges()).toBe(true)
    const c = createMockRun('c', 'sys', 1.9, 7)
    c.snapshot.effective_solver.rtol = 1e-5
    store.recordRun(c.result, c.snapshot)
    expect(store.hasConsistentSystemId()).toBe(true)
    expect(store.hasOnlyOmegaChanges()).toBe(false)
  })
})
