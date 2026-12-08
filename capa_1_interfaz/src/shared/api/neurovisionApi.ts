import type {
  ErrorDTO,
  EvaluationRequest,
  ExportRequest,
  InputMode,
  MetricsDTO,
  PreviewDTO,
  PreviewRequest,
  RunResultDTO,
  RunSnapshotDTO,
  Seed,
  Seed3D,
  SegmentRequest,
} from '../types/contracts'

import { parseMetrics, parsePreview, parseRun } from './responseValidation'

export interface HealthResponse {
  service: string
  status: string
}

export interface ExportFileResponse {
  blob: Blob
  filename: string
  mediaType: string
}

export class NeuroVisionApiError extends Error {
  readonly status: number
  readonly code: string
  readonly stage: string
  readonly requestId: string | null

  constructor(
    status: number,
    code: string,
    stage: string,
    message: string,
    requestId: string | null,
  ) {
    super(message)
    this.name = 'NeuroVisionApiError'
    this.status = status
    this.code = code
    this.stage = stage
    this.requestId = requestId
  }
}

function isErrorDTO(payload: unknown): payload is ErrorDTO {
  if (typeof payload !== 'object' || payload === null) {
    return false
  }
  const candidate = payload as Partial<ErrorDTO>
  return (
    candidate.contract_version === '2' &&
    typeof candidate.error === 'object' &&
    candidate.error !== null &&
    typeof candidate.error.code === 'string' &&
    typeof candidate.error.message === 'string' &&
    typeof candidate.error.stage === 'string' &&
    (candidate.error.request_id === null || typeof candidate.error.request_id === 'string')
  )
}

function parseFilename(disposition: string | null, fallback: string): string {
  if (disposition === null) {
    return fallback
  }
  const match = /filename="?([^";]+)"?/i.exec(disposition)
  return match?.[1]?.trim() || fallback
}

export type ReconstructedSnapshot2D = Extract<
  RunSnapshotDTO,
  { geometry: { mode: '2d' }; reconstruction: { status: 'OK' } }
>

export type ReconstructedSnapshot3D = Extract<
  RunSnapshotDTO,
  { geometry: { mode: '3d' }; reconstruction: { status: 'OK' } }
>

export function isReconstructed2D(snapshot: RunSnapshotDTO): snapshot is ReconstructedSnapshot2D {
  return snapshot.geometry.mode === '2d' && snapshot.reconstruction.status === 'OK'
}

export function isReconstructed3D(snapshot: RunSnapshotDTO): snapshot is ReconstructedSnapshot3D {
  return snapshot.geometry.mode === '3d' && snapshot.reconstruction.status === 'OK'
}

type Reconstruction2DOK = ReconstructedSnapshot2D['reconstruction']
type Reconstruction3DOK = ReconstructedSnapshot3D['reconstruction']

function isSeed2D(seed: Seed | Seed3D): seed is Seed {
  return 'x' in seed
}

function isSeed3D(seed: Seed | Seed3D): seed is Seed3D {
  return !('x' in seed)
}

function isReconstruction2DOK(
  reconstruction: RunResultDTO['reconstruction'],
): reconstruction is Reconstruction2DOK {
  return reconstruction.status === 'OK' && reconstruction.boundary_mask != null
}

function isReconstruction3DOK(
  reconstruction: RunResultDTO['reconstruction'],
): reconstruction is Reconstruction3DOK {
  return reconstruction.status === 'OK' && reconstruction.boundary_mask == null
}

/** Construye un RunSnapshotDTO limpio a partir de RunResultDTO para evaluar o exportar. */
export function toRunSnapshot(result: RunResultDTO): RunSnapshotDTO {
  const identity = {
    contract_version: result.contract_version,
    request_id: result.request_id,
    run_id: result.run_id,
    input_id: result.input_id,
    preparation_version: result.preparation_version,
    system_id: result.system_id,
    effective_solver: result.effective_solver,
    normalization_record: result.normalization_record,
  }

  if (
    result.geometry.mode === '2d' &&
    'x_min' in result.roi &&
    result.effective_model.connectivity === 4
  ) {
    const selection2D = {
      geometry: result.geometry,
      roi: result.roi,
      seeds: result.seeds.filter(isSeed2D),
      effective_model: {
        ...result.effective_model,
        connectivity: 4 as const,
      },
    }

    if (selection2D.seeds.length !== result.seeds.length)
      throw new Error('Semillas incompatibles con 2D')
    if (result.solver.status === 'CONVERGED' && isReconstruction2DOK(result.reconstruction)) {
      return {
        ...identity,
        ...selection2D,
        solver: result.solver,
        reconstruction: result.reconstruction,
      }
    }
    if (result.solver.status === 'CONVERGED' && result.reconstruction.status === 'FAILED') {
      return {
        ...identity,
        ...selection2D,
        solver: result.solver,
        reconstruction: result.reconstruction,
      }
    }
    if (result.solver.status !== 'CONVERGED' && result.reconstruction.status === 'NOT_RUN') {
      return {
        ...identity,
        ...selection2D,
        solver: result.solver,
        reconstruction: result.reconstruction,
      }
    }
    throw new Error('Combinación de estados 2D incompatible en RunResultDTO')
  }

  if (
    result.geometry.mode === '3d' &&
    'i_min' in result.roi &&
    result.effective_model.connectivity === 6
  ) {
    const selection3D = {
      geometry: result.geometry,
      roi: result.roi,
      seeds: result.seeds.filter(isSeed3D),
      effective_model: {
        ...result.effective_model,
        connectivity: 6 as const,
      },
    }

    if (selection3D.seeds.length !== result.seeds.length)
      throw new Error('Semillas incompatibles con 3D')
    if (result.solver.status === 'CONVERGED' && isReconstruction3DOK(result.reconstruction)) {
      return {
        ...identity,
        ...selection3D,
        solver: result.solver,
        reconstruction: result.reconstruction,
      }
    }
    if (result.solver.status === 'CONVERGED' && result.reconstruction.status === 'FAILED') {
      return {
        ...identity,
        ...selection3D,
        solver: result.solver,
        reconstruction: result.reconstruction,
      }
    }
    if (result.solver.status !== 'CONVERGED' && result.reconstruction.status === 'NOT_RUN') {
      return {
        ...identity,
        ...selection3D,
        solver: result.solver,
        reconstruction: result.reconstruction,
      }
    }
    throw new Error('Combinación de estados 3D incompatible en RunResultDTO')
  }

  throw new Error('Geometría y selección inconsistentes en RunResultDTO')
}

export class NeuroVisionClient {
  private readonly baseUrl: string
  private readonly fetchImpl: typeof fetch

  constructor(baseUrl = '/api/v1', fetchImpl: typeof fetch = globalThis.fetch.bind(globalThis)) {
    this.baseUrl = baseUrl.replace(/\/+$/, '')
    this.fetchImpl = fetchImpl
  }

  async checkHealth(signal?: AbortSignal): Promise<HealthResponse> {
    const response = await this.fetchImpl(`${this.baseUrl}/health`, {
      method: 'GET',
      signal,
    })
    const body: unknown = await this.parseJsonResponse(response)
    if (
      typeof body !== 'object' ||
      body === null ||
      !('service' in body) ||
      !('status' in body) ||
      body.service !== 'neurovision' ||
      body.status !== 'ok'
    ) {
      throw new Error('Respuesta de health incompatible')
    }
    return { service: body.service, status: body.status }
  }

  async previewInput(
    file: File | Blob,
    mode: InputMode,
    signal?: AbortSignal,
  ): Promise<PreviewDTO> {
    const payload: PreviewRequest = { contract_version: '2', mode }
    const form = new FormData()
    form.append('image', file)
    form.append('request', JSON.stringify(payload))

    const response = await this.fetchImpl(`${this.baseUrl}/previsualizar`, {
      method: 'POST',
      body: form,
      signal,
    })
    return parsePreview(await this.parseJsonResponse(response), mode)
  }

  async segment(
    file: File | Blob,
    request: SegmentRequest,
    signal?: AbortSignal,
  ): Promise<RunResultDTO> {
    const form = new FormData()
    form.append('image', file)
    form.append('request', JSON.stringify(request))

    const response = await this.fetchImpl(`${this.baseUrl}/segmentar`, {
      method: 'POST',
      body: form,
      signal,
    })
    return parseRun(await this.parseJsonResponse(response), request)
  }

  async evaluate(
    imageFile: File | Blob,
    referenceFile: File | Blob,
    request: EvaluationRequest,
    signal?: AbortSignal,
  ): Promise<MetricsDTO> {
    const form = new FormData()
    form.append('image', imageFile)
    form.append('reference', referenceFile)
    form.append('request', JSON.stringify(request))

    const response = await this.fetchImpl(`${this.baseUrl}/evaluar`, {
      method: 'POST',
      body: form,
      signal,
    })
    return parseMetrics(await this.parseJsonResponse(response), request)
  }

  async exportResult(
    request: ExportRequest,
    imageFile?: File | Blob,
    signal?: AbortSignal,
  ): Promise<ExportFileResponse> {
    const form = new FormData()
    form.append('request', JSON.stringify(request))
    if (request.export_kind === 'processed_png' && imageFile !== undefined) {
      form.append('image', imageFile)
    }

    const response = await this.fetchImpl(`${this.baseUrl}/exportar`, {
      method: 'POST',
      body: form,
      signal,
    })

    if (!response.ok) {
      await this.throwApiError(response)
    }

    const blob = await response.blob()
    const mediaType = response.headers.get('content-type') ?? 'application/octet-stream'
    const expectedType = request.export_kind === 'numeric_csv' ? 'text/csv' : 'image/png'

    if (blob.size === 0 || mediaType.split(';')[0]?.trim() !== expectedType) {
      throw new Error('La respuesta de exportacion no contiene un archivo valido')
    }

    const fallbackName =
      request.export_kind === 'numeric_csv'
        ? `diagnostic-${request.snapshot.run_id}.csv`
        : `segmentation-${request.snapshot.run_id}.png`
    const filename = parseFilename(response.headers.get('content-disposition'), fallbackName)
    return { blob, filename, mediaType }
  }

  private async parseJsonResponse(response: Response): Promise<unknown> {
    if (!response.ok) {
      await this.throwApiError(response)
    }
    return (await response.json()) as unknown
  }

  private async throwApiError(response: Response): Promise<never> {
    let body: unknown
    try {
      body = await response.json()
    } catch {
      throw new NeuroVisionApiError(
        response.status,
        'HTTP_ERROR',
        'network',
        `Error HTTP ${response.status} al comunicarse con NeuroVision`,
        null,
      )
    }

    if (isErrorDTO(body)) {
      throw new NeuroVisionApiError(
        response.status,
        body.error.code,
        body.error.stage,
        body.error.message,
        body.error.request_id,
      )
    }

    throw new NeuroVisionApiError(
      response.status,
      'UNEXPECTED_ERROR',
      'network',
      `Respuesta de error no estándar (${response.status})`,
      null,
    )
  }
}
