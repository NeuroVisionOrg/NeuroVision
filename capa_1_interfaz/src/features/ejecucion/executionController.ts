import type {
  ROI3DSelection,
  ROISelection,
  RunResultDTO,
  Seed,
  Seed3D,
  SegmentRequest,
  Shape2D,
  Shape3D,
} from '../../shared/types/contracts'

export interface ExecutionParameters {
  beta: number
  threshold: number
  omega: number
  rtol: number
  atol: number
  maxIterations: number
}

export interface ParameterValidationResult {
  readonly isValid: boolean
  readonly errors: readonly string[]
}

export interface RunOutcomeSummary {
  readonly canRenderSegmentation: boolean
  readonly severity: 'success' | 'warning' | 'error'
  readonly headline: string
  readonly details: string
  readonly solverStatus: RunResultDTO['solver']['status']
  readonly reconstructionStatus: RunResultDTO['reconstruction']['status']
}

// Beta y omega son elecciones explícitas; no se fijan defaults de producción.
export const DEFAULT_EXECUTION_PARAMETERS: Omit<ExecutionParameters, 'beta' | 'omega'> = {
  threshold: 0.5,
  rtol: 1e-6,
  atol: 1e-10,
  maxIterations: 2000,
}

export function inputCompatibilityMessage(mode: '2d' | '3d', filename: string): string | null {
  const name = filename.toLowerCase()
  const nifti = name.endsWith('.nii') || name.endsWith('.nii.gz')
  const image = /\.(png|jpe?g)$/.test(name)
  if (mode === '3d' && !nifti) {
    return image
      ? 'Archivo incompatible con 3D. Seleccione 2D y vuelva a cargar el corte; no es un volumen anatómico.'
      : 'Para 3D seleccione un volumen NIfTI (.nii o .nii.gz).'
  }
  if (mode === '2d' && !image) {
    return nifti
      ? 'Archivo incompatible con 2D. Seleccione 3D y vuelva a cargar el volumen NIfTI.'
      : 'Para 2D seleccione un archivo PNG o JPEG.'
  }
  return null
}

export function validateExecutionParameters(
  params: ExecutionParameters,
): ParameterValidationResult {
  const errors: string[] = []

  if (!Number.isFinite(params.beta) || params.beta < 0) {
    errors.push('El parámetro de contraste β debe ser no negativo.')
  }
  if (!Number.isFinite(params.threshold) || params.threshold <= 0 || params.threshold >= 1) {
    errors.push('El umbral de probabilidad debe estar estrictamente entre 0 y 1.')
  }
  if (!Number.isFinite(params.omega) || params.omega <= 0 || params.omega >= 2) {
    errors.push('El factor de relajación SOR (ω) debe estar en el intervalo abierto (0, 2).')
  }
  if (!Number.isFinite(params.rtol) || params.rtol < 0) {
    errors.push('La tolerancia relativa (rtol) debe ser no negativa.')
  }
  if (!Number.isFinite(params.atol) || params.atol < 0) {
    errors.push('La tolerancia absoluta (atol) debe ser no negativa.')
  }
  if (params.rtol === 0 && params.atol === 0) {
    errors.push('Al menos una tolerancia debe ser positiva.')
  }
  if (
    !Number.isInteger(params.maxIterations) ||
    params.maxIterations < 1 ||
    params.maxIterations > 2000
  ) {
    errors.push('El máximo de iteraciones debe ser un entero entre 1 y 2000 para el perfil piloto.')
  }

  return {
    isValid: errors.length === 0,
    errors,
  }
}

export function buildSegmentRequest2D(
  inputId: string,
  preparationVersion: string,
  workShape: Shape2D,
  roi: ROISelection,
  seeds: readonly Seed[],
  params: ExecutionParameters,
  requestId: string = crypto.randomUUID(),
): SegmentRequest {
  return {
    contract_version: '2',
    request_id: requestId,
    input_id: inputId,
    preparation_version: preparationVersion,
    mode: '2d',
    work_shape: workShape,
    roi,
    seeds: [...seeds],
    model: {
      beta: params.beta,
      threshold: params.threshold,
    },
    solver: {
      omega: params.omega,
      rtol: params.rtol,
      atol: params.atol,
      max_iterations: params.maxIterations,
    },
  }
}

export function buildSegmentRequest3D(
  inputId: string,
  preparationVersion: string,
  workShape: Shape3D,
  roi: ROI3DSelection,
  seeds: readonly Seed3D[],
  params: ExecutionParameters,
  requestId: string = crypto.randomUUID(),
): SegmentRequest {
  return {
    contract_version: '2',
    request_id: requestId,
    input_id: inputId,
    preparation_version: preparationVersion,
    mode: '3d',
    work_shape: workShape,
    roi,
    seeds: [...seeds],
    model: {
      beta: params.beta,
      threshold: params.threshold,
    },
    solver: {
      omega: params.omega,
      rtol: params.rtol,
      atol: params.atol,
      max_iterations: params.maxIterations,
    },
  }
}

/**
 * Evalúa el resultado del solver SOR y de reconstrucción conforme a UI-05:
 * si SOR no converge o la reconstrucción falla, impide renderizar máscaras inválidas.
 */
export function interpretRunOutcome(result: RunResultDTO): RunOutcomeSummary {
  const { solver, reconstruction } = result
  const finalResidualText =
    solver.final_residual !== null ? solver.final_residual.toExponential(3) : 'N/A'

  if (solver.status !== 'CONVERGED') {
    const failureTag = solver.failure_code !== null ? ` [${solver.failure_code}]` : ''
    const sweepNote =
      solver.failed_at_sweep !== null ? ` en el barrido ${solver.failed_at_sweep}` : ''
    return {
      canRenderSegmentation: false,
      severity: 'error',
      headline: `El método SOR no convergió (${solver.status}${failureTag})`,
      details:
        `No se muestra máscara de segmentación porque el sistema no alcanzó tolerancia${sweepNote}. ` +
        `Barridos: ${solver.sweeps}/${solver.max_iterations}, residual final: ${finalResidualText} ` +
        `(umbral: ${solver.stopping_threshold.toExponential(3)}). Pruebe ajustar ω en (0, 2) o aumentar max_iterations.`,
      solverStatus: solver.status,
      reconstructionStatus: reconstruction.status,
    }
  }

  if (reconstruction.status !== 'OK') {
    return {
      canRenderSegmentation: false,
      severity: 'warning',
      headline: `SOR convergió, pero la reconstrucción falló (${reconstruction.status})`,
      details:
        'El sistema lineal convergió, pero no fue posible reconstruir una máscara válida sobre la geometría solicitada.',
      solverStatus: solver.status,
      reconstructionStatus: reconstruction.status,
    }
  }

  const boundaryNote = reconstruction.touches_boundary
    ? ' Advertencia: la región segmentada toca el borde de la ROI.'
    : ''

  return {
    canRenderSegmentation: true,
    severity: reconstruction.touches_boundary ? 'warning' : 'success',
    headline: `Convergencia SOR alcanzada en ${solver.iterations} iteraciones (${solver.sweeps} barridos)`,
    details:
      `Residual final: ${finalResidualText} | ` +
      `Tiempo: ${(solver.elapsed_seconds * 1000).toFixed(1)} ms | ` +
      `ω usado: ${solver.omega_used}.${boundaryNote}`,
    solverStatus: solver.status,
    reconstructionStatus: reconstruction.status,
  }
}

/**
 * Controla la concurrencia de solicitudes: cancela peticiones anteriores en curso
 * y descarta respuestas tardías que ya no correspondan al token activo.
 */
export class ExecutionSequenceGuard {
  private activeToken = 0
  private activeController: AbortController | null = null

  begin(): { token: number; signal: AbortSignal } {
    this.cancelCurrent()
    const controller = new AbortController()
    this.activeController = controller
    return { token: this.activeToken, signal: controller.signal }
  }

  isLatest(token: number): boolean {
    return token === this.activeToken
  }

  cancelCurrent(): void {
    this.activeToken += 1
    if (this.activeController !== null) {
      this.activeController.abort()
      this.activeController = null
    }
  }

  finish(token: number): void {
    if (token === this.activeToken) {
      this.activeController = null
    }
  }
}
