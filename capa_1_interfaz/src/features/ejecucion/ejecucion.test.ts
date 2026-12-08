import { describe, expect, it } from 'vitest'

import type { RunResultDTO } from '../../shared/types/contracts'

import {
  DEFAULT_EXECUTION_PARAMETERS,
  ExecutionSequenceGuard,
  buildSegmentRequest2D,
  inputCompatibilityMessage,
  interpretRunOutcome,
  validateExecutionParameters,
} from './executionController'

const TEST_PARAMETERS = { ...DEFAULT_EXECUTION_PARAMETERS, beta: 0, omega: 1.2 }

function makeSampleResult(
  solverStatus: RunResultDTO['solver']['status'],
  reconstructionStatus: RunResultDTO['reconstruction']['status'],
): RunResultDTO {
  const base = {
    contract_version: '2' as const,
    request_id: '11111111-1111-1111-1111-111111111111',
    run_id: '22222222-2222-2222-2222-222222222222',
    input_id: 'a'.repeat(64),
    preparation_version: 'v1',
    system_id: 'b'.repeat(64),
    geometry: {
      mode: '2d' as const,
      original_shape: [4, 4] as [number, number],
      work_shape: [4, 4] as [number, number],
      source_format: 'PNG',
    },
    roi: { x_min: 0, y_min: 0, x_max: 4, y_max: 4 },
    seeds: [
      { x: 1, y: 1, label: 'foreground' as const },
      { x: 3, y: 3, label: 'background' as const },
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
      omega: 1.4,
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
    mesh: { status: 'NOT_APPLICABLE' as const },
    graph: { status: 'UNAVAILABLE' as const, reason: 'GRAPH_UNAVAILABLE' as const },
    errors: [],
    warnings: [],
  }

  if (solverStatus === 'CONVERGED' && reconstructionStatus === 'OK') {
    return {
      ...base,
      solver: {
        method: 'sor',
        status: 'CONVERGED',
        iterations: 12,
        sweeps: 12,
        initial_residual: 1,
        final_residual: 1e-8,
        residual_history: [1, 1e-4, 1e-8],
        elapsed_seconds: 0.004,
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
          shape: [4, 4],
          order: 'C',
          encoding: 'base64',
          data: 'AAAAAAAAAAAAAAAAAAAAAA==',
        },
        boundary_mask: {
          dtype: 'uint8',
          shape: [4, 4],
          order: 'C',
          encoding: 'base64',
          data: 'AAAAAAAAAAAAAAAAAAAAAA==',
        },
        touches_boundary: false,
        warnings: [],
      },
    }
  }

  return {
    ...base,
    solver: {
      method: 'sor',
      status: 'MAX_ITERATIONS',
      iterations: 500,
      sweeps: 500,
      initial_residual: 1,
      final_residual: 0.045,
      residual_history: [1, 0.2, 0.045],
      elapsed_seconds: 0.12,
      omega_used: 1.95,
      rtol: 1e-6,
      atol: 1e-10,
      max_iterations: 500,
      stopping_threshold: 1e-6,
      initialization: 'zero',
      failure_code: null,
      failed_at_sweep: null,
    },
    reconstruction: {
      status: 'NOT_RUN',
      warnings: [],
    },
  }
}

describe('validateExecutionParameters', () => {
  it('valida parámetros explícitos y rechaza ω fuera de (0, 2)', () => {
    expect(validateExecutionParameters(TEST_PARAMETERS).isValid).toBe(true)
    expect(validateExecutionParameters({ ...TEST_PARAMETERS, omega: 0 }).isValid).toBe(false)
    expect(validateExecutionParameters({ ...TEST_PARAMETERS, omega: 2 }).isValid).toBe(false)
    expect(validateExecutionParameters({ ...TEST_PARAMETERS, beta: -5 }).isValid).toBe(false)
  })
})

describe('interpretRunOutcome (UI-05)', () => {
  it('impide renderizar máscaras cuando SOR no converge', () => {
    const nonConverged = makeSampleResult('MAX_ITERATIONS', 'NOT_RUN')
    const outcome = interpretRunOutcome(nonConverged)
    expect(outcome.canRenderSegmentation).toBe(false)
    expect(outcome.severity).toBe('error')
    expect(outcome.headline).toContain('MAX_ITERATIONS')
  })

  it('habilita visualización cuando SOR converge y la reconstrucción es OK', () => {
    const converged = makeSampleResult('CONVERGED', 'OK')
    const outcome = interpretRunOutcome(converged)
    expect(outcome.canRenderSegmentation).toBe(true)
    expect(outcome.severity).toBe('success')
  })
})

describe('buildSegmentRequest2D y ExecutionSequenceGuard', () => {
  it('construye SegmentRequest v2 con método sor y descarta tokens obsoletos', () => {
    const req = buildSegmentRequest2D(
      'a'.repeat(64),
      'v1',
      [8, 8],
      { x_min: 1, y_min: 1, x_max: 8, y_max: 8 },
      [
        { x: 2, y: 2, label: 'foreground' },
        { x: 6, y: 6, label: 'background' },
      ],
      TEST_PARAMETERS,
    )
    expect(req.contract_version).toBe('2')
    expect(req.work_shape).toEqual([8, 8])
    expect(req.solver.omega).toBe(TEST_PARAMETERS.omega)

    const guard = new ExecutionSequenceGuard()
    const first = guard.begin()
    const second = guard.begin()
    expect(first.signal.aborted).toBe(true)
    expect(guard.isLatest(first.token)).toBe(false)
    expect(guard.isLatest(second.token)).toBe(true)
  })
})

describe('regresiones R2.1', () => {
  it('admite beta cero y una sola tolerancia positiva', () => {
    const base = TEST_PARAMETERS

    expect(
      validateExecutionParameters({
        ...base,
        beta: 0,
        rtol: 0,
      }).isValid,
    ).toBe(true)

    expect(
      validateExecutionParameters({
        ...base,
        atol: 0,
      }).isValid,
    ).toBe(true)

    expect(
      validateExecutionParameters({
        ...base,
        rtol: 0,
        atol: 0,
      }).isValid,
    ).toBe(false)
  })

  it('invalida un token cancelado incluso sin nueva ejecucion', () => {
    const guard = new ExecutionSequenceGuard()
    const request = guard.begin()

    guard.cancelCurrent()

    expect(request.signal.aborted).toBe(true)
    expect(guard.isLatest(request.token)).toBe(false)
  })
})

describe('regresiones R2.4 de admisión y parámetros', () => {
  it('no define beta ni omega automáticamente y mantiene el máximo provisional', () => {
    expect(DEFAULT_EXECUTION_PARAMETERS).not.toHaveProperty('beta')
    expect(DEFAULT_EXECUTION_PARAMETERS).not.toHaveProperty('omega')
    expect(DEFAULT_EXECUTION_PARAMETERS.maxIterations).toBe(2000)
    expect(validateExecutionParameters({ ...TEST_PARAMETERS, beta: NaN }).isValid).toBe(false)
    expect(validateExecutionParameters({ ...TEST_PARAMETERS, omega: NaN }).isValid).toBe(false)
  })
  it('respeta 3D y explica cómo cargar un corte JPG en 2D', () => {
    expect(inputCompatibilityMessage('3d', 'corte.JPG')).toContain('Seleccione 2D')
    expect(inputCompatibilityMessage('3d', 'volumen.NII.GZ')).toBeNull()
    expect(inputCompatibilityMessage('3d', 'volumen.nii')).toBeNull()
  })
  it('respeta 2D y rechaza volúmenes y extensiones no admitidas', () => {
    expect(inputCompatibilityMessage('2d', 'volumen.nii')).toContain('Seleccione 3D')
    expect(inputCompatibilityMessage('2d', 'corte.PNG')).toBeNull()
    expect(inputCompatibilityMessage('2d', 'corte.jpeg')).toBeNull()
    expect(inputCompatibilityMessage('2d', 'corte.png.exe')).not.toBeNull()
  })
})
