import type {
  ROI3DSelection,
  ROISelection,
  Seed,
  Seed3D,
  SeedLabel,
} from '../../shared/types/contracts'

export interface SeedValidationStatus {
  readonly isValid: boolean
  readonly foregroundCount: number
  readonly backgroundCount: number
  readonly message: string
}

export interface AddSeedResult {
  readonly accepted: boolean
  readonly reason: 'OK' | 'NO_ROI' | 'OUTSIDE_ROI'
}

function inside2D(x: number, y: number, roi: ROISelection): boolean {
  return x >= roi.x_min && x < roi.x_max && y >= roi.y_min && y < roi.y_max
}

function inside3D(i: number, j: number, k: number, roi: ROI3DSelection): boolean {
  return (
    i >= roi.i_min &&
    i < roi.i_max &&
    j >= roi.j_min &&
    j < roi.j_max &&
    k >= roi.k_min &&
    k < roi.k_max
  )
}

export function validateSeedSet(
  seeds: readonly { readonly label: SeedLabel }[],
): SeedValidationStatus {
  let foregroundCount = 0
  let backgroundCount = 0
  for (const seed of seeds) {
    if (seed.label === 'foreground') {
      foregroundCount += 1
    } else {
      backgroundCount += 1
    }
  }

  if (foregroundCount === 0 && backgroundCount === 0) {
    return {
      isValid: false,
      foregroundCount,
      backgroundCount,
      message: 'Marque al menos una semilla de primer plano y una de fondo dentro de la ROI.',
    }
  }
  if (foregroundCount === 0) {
    return {
      isValid: false,
      foregroundCount,
      backgroundCount,
      message: 'Falta al menos una semilla de primer plano (foreground).',
    }
  }
  if (backgroundCount === 0) {
    return {
      isValid: false,
      foregroundCount,
      backgroundCount,
      message: 'Falta al menos una semilla de fondo (background).',
    }
  }
  return {
    isValid: true,
    foregroundCount,
    backgroundCount,
    message: `Semillas listas (${foregroundCount} primer plano, ${backgroundCount} fondo).`,
  }
}

/**
 * Proyecta las semillas 3D pertenecientes al corte axial k al formato 2D
 * para visualizarlas sobre el corte activo.
 */
export function projectSeeds3DToSlice(seeds3D: readonly Seed3D[], sliceIndex: number): Seed[] {
  const visible: Seed[] = []
  for (const seed of seeds3D) {
    if (seed.k === sliceIndex) {
      visible.push({ x: seed.i, y: seed.j, label: seed.label })
    }
  }
  return visible
}

interface SeedEdit<T> {
  readonly next: T
  readonly previous: T | null
}

function undoEdit<T>(seeds: T[], history: SeedEdit<T>[]): void {
  const edit = history.pop()
  if (edit === undefined) return
  const index = seeds.indexOf(edit.next)
  if (index < 0) return
  if (edit.previous === null) seeds.splice(index, 1)
  else seeds[index] = edit.previous
}

export class SeedStore {
  private seeds2D: Seed[] = []
  private seeds3D: Seed3D[] = []
  private history2D: SeedEdit<Seed>[] = []
  private history3D: SeedEdit<Seed3D>[] = []

  getSeeds2D(): readonly Seed[] {
    return this.seeds2D
  }

  getSeeds3D(): readonly Seed3D[] {
    return this.seeds3D
  }

  addSeed2D(x: number, y: number, label: SeedLabel, roi: ROISelection | null): AddSeedResult {
    if (roi === null) {
      return { accepted: false, reason: 'NO_ROI' }
    }
    if (!inside2D(x, y, roi)) {
      return { accepted: false, reason: 'OUTSIDE_ROI' }
    }
    const existingIndex = this.seeds2D.findIndex((item) => item.x === x && item.y === y)
    const nextSeed: Seed = { x, y, label }
    const previous = this.seeds2D[existingIndex] ?? null
    if (previous?.label === label) return { accepted: true, reason: 'OK' }
    this.history2D.push({ next: nextSeed, previous })
    if (existingIndex >= 0) this.seeds2D[existingIndex] = nextSeed
    else this.seeds2D.push(nextSeed)
    return { accepted: true, reason: 'OK' }
  }

  addSeed3D(
    i: number,
    j: number,
    k: number,
    label: SeedLabel,
    roi: ROI3DSelection | null,
  ): AddSeedResult {
    if (roi === null) {
      return { accepted: false, reason: 'NO_ROI' }
    }
    if (!inside3D(i, j, k, roi)) {
      return { accepted: false, reason: 'OUTSIDE_ROI' }
    }
    const existingIndex = this.seeds3D.findIndex(
      (item) => item.i === i && item.j === j && item.k === k,
    )
    const nextSeed: Seed3D = { i, j, k, label }
    const previous = this.seeds3D[existingIndex] ?? null
    if (previous?.label === label) return { accepted: true, reason: 'OK' }
    this.history3D.push({ next: nextSeed, previous })
    if (existingIndex >= 0) this.seeds3D[existingIndex] = nextSeed
    else this.seeds3D.push(nextSeed)
    return { accepted: true, reason: 'OK' }
  }

  pruneToRoi2D(roi: ROISelection | null): number {
    if (roi === null) {
      const removed = this.seeds2D.length
      this.seeds2D = []
      this.history2D = []
      return removed
    }
    const before = this.seeds2D.length
    this.seeds2D = this.seeds2D.filter((seed) => inside2D(seed.x, seed.y, roi))
    this.history2D = this.history2D.filter(({ next }) => inside2D(next.x, next.y, roi))
    return before - this.seeds2D.length
  }

  pruneToRoi3D(roi: ROI3DSelection | null): number {
    if (roi === null) {
      const removed = this.seeds3D.length
      this.seeds3D = []
      this.history3D = []
      return removed
    }
    const before = this.seeds3D.length
    this.seeds3D = this.seeds3D.filter((seed) => inside3D(seed.i, seed.j, seed.k, roi))
    this.history3D = this.history3D.filter(({ next }) => inside3D(next.i, next.j, next.k, roi))
    return before - this.seeds3D.length
  }

  undoLast2D(): void {
    undoEdit(this.seeds2D, this.history2D)
  }

  undoLast3D(): void {
    undoEdit(this.seeds3D, this.history3D)
  }

  clearAll(): void {
    this.seeds2D = []
    this.seeds3D = []
    this.history2D = []
    this.history3D = []
  }
}
