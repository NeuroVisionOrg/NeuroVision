import { decodeArrayDTO } from '../geometry/arrayDecoder'
import type {
  ArrayDType,
  ArrayDTO,
  EvaluationRequest,
  InputMode,
  MetricsDTO,
  PreviewDTO,
  RunResultDTO,
  SegmentRequest,
} from '../types/contracts'

// Structural transport checks. The backend remains the authority for the model,
// numerical solution, physical geometry, reference admission and metrics.
function requireValue(condition: unknown, field: string): asserts condition {
  if (!condition) throw new Error(`Respuesta HTTP v2 incompatible: ${field}`)
}

function record(value: unknown, field: string): Record<string, unknown> {
  requireValue(typeof value === 'object' && value !== null && !Array.isArray(value), field)
  return value as Record<string, unknown>
}

function number(value: unknown, field: string): number {
  requireValue(typeof value === 'number' && Number.isFinite(value), field)
  return value
}

function nonnegative(value: unknown, field: string): number {
  const n = number(value, field)
  requireValue(n >= 0, field)
  return n
}

function integer(value: unknown, field: string): number {
  const n = nonnegative(value, field)
  requireValue(Number.isSafeInteger(n), field)
  return n
}

function text(value: unknown, field: string): string {
  requireValue(typeof value === 'string' && value.trim().length > 0, field)
  return value
}

function digest(value: unknown, field: string): string {
  const s = text(value, field)
  requireValue(/^[a-f0-9]{64}$/.test(s), field)
  return s
}

function uuid(value: unknown, field: string): string {
  const s = text(value, field)
  requireValue(/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(s), field)
  return s
}

function list(value: unknown, field: string): readonly unknown[] {
  requireValue(Array.isArray(value), field)
  return value
}

function strings(value: unknown, field: string): void {
  for (const item of list(value, field)) text(item, field)
}

export function sameJson(a: unknown, b: unknown): boolean {
  if (a === b) return true
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((x, i) => sameJson(x, b[i]))
  }
  if (
    typeof a === 'object' &&
    a !== null &&
    typeof b === 'object' &&
    b !== null &&
    !Array.isArray(a) &&
    !Array.isArray(b)
  ) {
    const x = a as Record<string, unknown>
    const y = b as Record<string, unknown>
    const keys = Object.keys(x)
    return (
      keys.length === Object.keys(y).length &&
      keys.every((k) => Object.hasOwn(y, k) && sameJson(x[k], y[k]))
    )
  }
  return false
}

function shape(value: unknown, rank: number): number[] {
  const dims = list(value, 'shape').map((n) => integer(n, 'shape'))
  requireValue(dims.length === rank && dims.every((n) => n > 0), 'shape')
  requireValue(Number.isSafeInteger(dims.reduce((a, b) => a * b, 1)), 'shape')
  return dims
}

function geometry(value: unknown, mode: InputMode): number[] {
  const g = record(value, 'geometry')
  requireValue(g.mode === mode, 'geometry.mode')
  const rank = mode === '2d' ? 2 : 3
  const work = shape(g.work_shape, rank)
  const original = shape(g.original_shape, rank)
  text(g.source_format, 'geometry.source_format')
  // Upper transport bounds for the supported profiles.
  // The backend remains the authority for actual admission.
  const maxAxis = mode === '2d' ? 512 : 128
  const maxElements = mode === '2d' ? 262144 : 32768

  const withinBudget = (dims: readonly number[]): boolean =>
    dims.every((n) => n <= maxAxis) && dims.reduce((a, b) => a * b, 1) <= maxElements

  requireValue(withinBudget(work), 'work_shape fuera del perfil admitido')
  requireValue(withinBudget(original), 'original_shape fuera del perfil admitido')
  if (mode === '2d') requireValue(sameJson(work, original), 'geometry 2D')
  else {
    requireValue(g.units === 'mm' && sameJson(g.axis_codes, ['R', 'A', 'S']), 'geometry RAS+')
    const spacing = list(g.spacing_mm, 'spacing_mm')
    requireValue(
      spacing.length === 3 && spacing.every((x) => number(x, 'spacing_mm') > 0),
      'spacing_mm',
    )
    text(g.affine_source, 'affine_source')
    for (const key of ['H_original', 'H_work', 'T_work_to_original']) {
      const rows = list(g[key], key)
      requireValue(rows.length === 4, key)
      for (const row of rows) {
        const cells = list(row, key)
        requireValue(cells.length === 4, key)
        for (const x of cells) number(x, key)
      }
    }
  }
  return work
}

function array(
  value: unknown,
  dtype: ArrayDType,
  expected: readonly number[],
  binary = false,
): Uint8Array | Float32Array | Uint32Array {
  const dto = record(value, 'ArrayDTO')
  requireValue(
    dto.dtype === dtype &&
      dto.order === 'C' &&
      dto.encoding === 'base64' &&
      typeof dto.data === 'string',
    'ArrayDTO formato',
  )
  requireValue(sameJson(dto.shape, expected), 'ArrayDTO forma')
  const bytes = expected.reduce((a, b) => a * b, 1) * (dtype === 'uint8' ? 1 : 4)
  requireValue(
    bytes <= 2 * 1024 ** 2 && dto.data.length === 4 * Math.ceil(bytes / 3),
    'ArrayDTO presupuesto',
  )
  const decoded = decodeArrayDTO(dto as unknown as ArrayDTO)
  if (binary)
    requireValue(
      decoded.every((x) => x === 0 || x === 1),
      'mascara binaria',
    )
  return decoded
}

function identity(r: Record<string, unknown>): void {
  requireValue(r.contract_version === '2', 'contract_version')
  digest(r.input_id, 'input_id')
  text(r.preparation_version, 'preparation_version')
}

export function parsePreview(value: unknown, mode: InputMode): PreviewDTO {
  const r = record(value, 'PreviewDTO')
  identity(r)
  const work = geometry(r.geometry, mode)
  array(r.view, 'uint8', work)
  requireValue(
    number(r.display_min, 'display_min') <= number(r.display_max, 'display_max'),
    'rango de vista',
  )
  strings(r.warnings, 'warnings')
  return r as unknown as PreviewDTO
}

function selectionShape(request: SegmentRequest): number[] {
  if (request.mode === '2d')
    return [request.roi.y_max - request.roi.y_min, request.roi.x_max - request.roi.x_min]
  return [
    request.roi.i_max - request.roi.i_min,
    request.roi.j_max - request.roi.j_min,
    request.roi.k_max - request.roi.k_min,
  ]
}

function validateSelection(r: Record<string, unknown>, request: SegmentRequest): void {
  requireValue(sameJson(r.roi, request.roi), 'roi')
  const seeds = list(r.seeds, 'seeds')
  const unmatched = [...request.seeds]
  requireValue(seeds.length === unmatched.length, 'seeds')
  for (const seed of seeds) {
    const idx = unmatched.findIndex((expected) => sameJson(seed, expected))
    requireValue(idx >= 0, 'seeds')
    unmatched.splice(idx, 1)
  }
}

function validateDiagnostic(r: Record<string, unknown>, request: SegmentRequest): string {
  const model = record(r.effective_model, 'effective_model')
  requireValue(
    model.beta === request.model.beta && model.threshold === request.model.threshold,
    'modelo efectivo',
  )
  requireValue(
    model.connectivity === (request.mode === '2d' ? 4 : 6) &&
      model.boundary_policy === 'roi_only_v1' &&
      model.weight_policy === 'intensity_exponential_v1' &&
      model.normalization_policy === 'roi_minmax_v1',
    'politicas efectivas',
  )
  nonnegative(model.probability_atol, 'probability_atol')
  const norm = record(r.normalization_record, 'normalization_record')
  const min = number(norm.minimum, 'minimum'),
    max = number(norm.maximum, 'maximum')
  requireValue(
    min <= max && norm.policy === 'roi_minmax_v1' && norm.constant_intensity === (min === max),
    'normalizacion',
  )
  const config = record(r.effective_solver, 'effective_solver')
  const solver = record(r.solver, 'solver')
  for (const key of ['omega', 'rtol', 'atol', 'max_iterations'] as const) {
    requireValue(
      config[key] === request.solver[key] &&
        solver[key === 'omega' ? 'omega_used' : key] === config[key],
      key,
    )
  }
  const tau = number(config.stopping_threshold, 'stopping_threshold')
  requireValue(
    tau > 0 &&
      solver.stopping_threshold === tau &&
      config.method === 'sor' &&
      solver.method === 'sor' &&
      config.initialization === 'zero' &&
      solver.initialization === 'zero',
    'configuracion SOR',
  )
  const n = integer(solver.sweeps, 'sweeps')
  requireValue(solver.iterations === n && n <= request.solver.max_iterations, 'barridos')
  nonnegative(solver.elapsed_seconds, 'elapsed_seconds')
  const history = list(solver.residual_history, 'residual_history')
  for (const value of history) nonnegative(value, 'residual_history')
  const status = text(solver.status, 'solver.status')
  if (history.length === 0) {
    requireValue(
      status === 'NUMERICAL_FAILURE' &&
        n === 0 &&
        solver.initial_residual === null &&
        solver.final_residual === null &&
        solver.failed_at_sweep === null,
      'historial vacio',
    )
  } else
    requireValue(
      history.length === n + 1 &&
        solver.initial_residual === history[0] &&
        solver.final_residual === history[history.length - 1],
      'historial',
    )
  if (status === 'NUMERICAL_FAILURE') {
    text(solver.failure_code, 'failure_code')
    if (history.length > 0)
      requireValue(
        solver.failed_at_sweep === n + 1 &&
          n < request.solver.max_iterations &&
          number(solver.final_residual, 'final_residual') > tau,
        'fallo numerico',
      )
  } else {
    requireValue(
      solver.failure_code === null && solver.failed_at_sweep === null,
      'diagnostico de fallo',
    )
    const final = nonnegative(solver.final_residual, 'final_residual')
    requireValue(
      status === 'CONVERGED'
        ? final <= tau
        : status === 'MAX_ITERATIONS' && n === request.solver.max_iterations && final > tau,
      'criterio de parada',
    )
  }
  return status
}

function validateVisuals(
  r: Record<string, unknown>,
  request: SegmentRequest,
  status: string,
): void {
  const recon = record(r.reconstruction, 'reconstruction')
  strings(recon.warnings, 'reconstruction.warnings')
  if (recon.status === 'OK') {
    requireValue(
      status === 'CONVERGED' && typeof recon.touches_boundary === 'boolean',
      'reconstruction OK',
    )
    const local = selectionShape(request)
    array(recon.mask, 'uint8', local, true)
    if (request.mode === '2d') array(recon.boundary_mask, 'uint8', local, true)
    else requireValue(recon.boundary_mask === null, 'boundary_mask 3D')
  } else {
    requireValue(
      (status === 'CONVERGED' ? recon.status === 'FAILED' : recon.status === 'NOT_RUN') &&
        recon.mask === null &&
        recon.boundary_mask === null &&
        recon.touches_boundary === null,
      'reconstruction sin mascara',
    )
  }
  const mesh = record(r.mesh, 'mesh')
  if (request.mode === '2d') requireValue(mesh.status === 'NOT_APPLICABLE', 'mesh 2D')
  else if (recon.status !== 'OK') requireValue(mesh.status === 'NOT_RUN', 'mesh no ejecutada')
  else
    requireValue(
      ['OK', 'PARTIAL', 'UNAVAILABLE', 'FAILED'].includes(String(mesh.status)),
      'mesh.status',
    )
  if (mesh.status === 'OK' || mesh.status === 'PARTIAL') {
    requireValue(
      mesh.frame === 'RAS+' &&
        mesh.units === 'mm' &&
        mesh.reason === null &&
        recon.touches_boundary === (mesh.status === 'PARTIAL'),
      'mesh marco',
    )
    const vertices = shape(record(mesh.vertices, 'vertices').shape, 2)
    const faces = shape(record(mesh.faces, 'faces').shape, 2)
    requireValue((vertices[0] ?? 0) >= 3 && vertices[1] === 3 && faces[1] === 3, 'mesh forma')
    array(mesh.vertices, 'float32_le', vertices)
    const indices = array(mesh.faces, 'uint32_le', faces)
    requireValue(
      indices.every((i) => i < (vertices[0] ?? 0)),
      'mesh indices',
    )
    strings(mesh.warnings, 'mesh.warnings')
  } else
    requireValue(
      mesh.vertices === null && mesh.faces === null && mesh.frame === null && mesh.units === null,
      'mesh sin datos',
    )
  const graph = record(r.graph, 'graph')
  if (graph.status === 'OK')
    requireValue(
      typeof graph.png_base64 === 'string' &&
        graph.png_base64.startsWith('iVBORw0KGg') &&
        graph.reason === null,
      'graph PNG',
    )
  else {
    requireValue(
      (graph.status === 'UNAVAILABLE' || graph.status === 'FAILED') && graph.png_base64 === null,
      'graph ausente',
    )
    text(graph.reason, 'graph.reason')
  }
  for (const key of ['errors', 'warnings'])
    for (const value of list(r[key], key)) {
      const message = record(value, key)
      requireValue(message.request_id === request.request_id, 'diagnostico request_id')
      for (const f of ['stage', 'code', 'message']) text(message[f], f)
    }
}

export function parseRun(value: unknown, request: SegmentRequest): RunResultDTO {
  const r = record(value, 'RunResultDTO')
  identity(r)
  requireValue(
    r.request_id === request.request_id &&
      r.input_id === request.input_id &&
      r.preparation_version === request.preparation_version,
    'identidad de ejecucion',
  )
  uuid(r.run_id, 'run_id')
  digest(r.system_id, 'system_id')
  requireValue(sameJson(geometry(r.geometry, request.mode), request.work_shape), 'work_shape')
  validateSelection(r, request)
  const status = validateDiagnostic(r, request)
  validateVisuals(r, request, status)
  return r as unknown as RunResultDTO
}

export function parseMetrics(value: unknown, request: EvaluationRequest): MetricsDTO {
  const r = record(value, 'MetricsDTO')
  requireValue(
    r.contract_version === '2' &&
      r.run_id === request.snapshot.run_id &&
      r.mode === request.snapshot.geometry.mode &&
      r.reference_id === request.association.reference_id &&
      r.reference_policy === request.reference_policy &&
      r.domain === 'roi',
    'identidad de metricas',
  )
  for (const key of [
    'foreground_count',
    'reference_count',
    'true_positives',
    'false_positives',
    'false_negatives',
  ])
    integer(r[key], key)
  for (const key of ['dice', 'iou'])
    if (r[key] !== null) requireValue(nonnegative(r[key], key) <= 1, key)
  if (r.volume_mm3 !== null) nonnegative(r.volume_mm3, 'volume_mm3')
  requireValue(request.snapshot.geometry.mode === '3d' || r.volume_mm3 === null, 'volume_mm3')
  return r as unknown as MetricsDTO
}
