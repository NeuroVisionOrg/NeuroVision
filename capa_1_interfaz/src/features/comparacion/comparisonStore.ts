import { sameJson } from '../../shared/api/responseValidation'
import type {
  InputMode,
  MetricsDTO,
  RunResultDTO,
  RunSnapshotDTO,
} from '../../shared/types/contracts'

export interface ComparisonRunEntry {
  readonly runId: string
  readonly index: number
  readonly createdAt: string
  readonly mode: InputMode
  readonly inputId: string
  readonly systemId: string
  readonly omega: number
  readonly beta: number
  readonly threshold: number
  readonly status: RunResultDTO['solver']['status']
  readonly reconstructionStatus: RunResultDTO['reconstruction']['status']
  readonly iterations: number
  readonly sweeps: number
  readonly initialResidual: number | null
  readonly finalResidual: number | null
  readonly elapsedSeconds: number
  readonly graphPngBase64: string | null
  readonly snapshot: RunSnapshotDTO
  readonly result: RunResultDTO
  metrics: MetricsDTO | null
}

export class ComparisonStore {
  private entries: ComparisonRunEntry[] = []
  private selectedRunId: string | null = null

  getEntries(): readonly ComparisonRunEntry[] {
    return this.entries
  }

  getSelectedEntry(): ComparisonRunEntry | null {
    if (this.selectedRunId === null) {
      return this.entries[0] ?? null
    }
    return this.entries.find((item) => item.runId === this.selectedRunId) ?? null
  }

  selectRun(runId: string): ComparisonRunEntry | null {
    const found = this.entries.find((item) => item.runId === runId) ?? null
    if (found !== null) {
      this.selectedRunId = found.runId
    }
    return found
  }

  recordRun(result: RunResultDTO, snapshot: RunSnapshotDTO): ComparisonRunEntry {
    const graphPngBase64 = result.graph.status === 'OK' ? result.graph.png_base64 : null

    const entry: ComparisonRunEntry = {
      runId: result.run_id,
      index: this.entries.length + 1,
      createdAt: new Date().toLocaleTimeString(),
      mode: result.geometry.mode,
      inputId: result.input_id,
      systemId: result.system_id,
      omega: result.solver.omega_used,
      beta: result.effective_model.beta,
      threshold: result.effective_model.threshold,
      status: result.solver.status,
      reconstructionStatus: result.reconstruction.status,
      iterations: result.solver.iterations,
      sweeps: result.solver.sweeps,
      initialResidual: result.solver.initial_residual,
      finalResidual: result.solver.final_residual,
      elapsedSeconds: result.solver.elapsed_seconds,
      graphPngBase64,
      snapshot,
      result,
      metrics: null,
    }

    this.entries = [entry, ...this.entries]
    this.selectedRunId = entry.runId
    return entry
  }

  attachMetrics(runId: string, metrics: MetricsDTO): void {
    const target = this.entries.find((item) => item.runId === runId)
    if (target === undefined || metrics.run_id !== runId || metrics.mode !== target.mode) {
      throw new Error('Metricas de otra ejecucion')
    }
    target.metrics = metrics
  }

  /**
   * Identidad algebraica de A y b; por si sola no prueba una comparacion aislada de omega.
   */
  hasConsistentSystemId(): boolean {
    if (this.entries.length <= 1) {
      return true
    }
    const baseline = this.entries[0]?.systemId
    return this.entries.every((item) => item.systemId === baseline)
  }

  hasOnlyOmegaChanges(): boolean {
    const first = this.entries[0]?.snapshot
    if (first === undefined || this.entries.length < 2 || !this.hasConsistentSystemId())
      return false
    const { omega: baselineOmega, ...baselineSolver } = first.effective_solver
    return (
      this.entries.some((entry) => entry.omega !== baselineOmega) &&
      this.entries.every(({ snapshot }) => {
        const { omega, ...solver } = snapshot.effective_solver
        return (
          Number.isFinite(omega) &&
          snapshot.input_id === first.input_id &&
          snapshot.preparation_version === first.preparation_version &&
          sameJson(snapshot.geometry, first.geometry) &&
          sameJson(snapshot.roi, first.roi) &&
          sameJson(snapshot.seeds, first.seeds) &&
          sameJson(snapshot.effective_model, first.effective_model) &&
          sameJson(snapshot.normalization_record, first.normalization_record) &&
          sameJson(solver, baselineSolver)
        )
      })
    )
  }

  clear(): void {
    this.entries = []
    this.selectedRunId = null
  }
}
