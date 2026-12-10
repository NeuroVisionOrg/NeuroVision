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

type SeedEdit<T> =
  | { readonly next: T; readonly previous: T | null }
  | { readonly next: null; readonly previous: T; readonly index: number }

type PositionMatch<T> = (a: T, b: T) => boolean
const same2D: PositionMatch<Seed> = (a, b) => a.x === b.x && a.y === b.y
const same3D: PositionMatch<Seed3D> = (a, b) => a.i === b.i && a.j === b.j && a.k === b.k

function undoEdit<T>(seeds: T[], history: SeedEdit<T>[], samePosition: PositionMatch<T>): void {
  while (history.length > 0) {
    const edit = history.pop()
    if (edit === undefined) return
    if ('index' in edit) {
      if (seeds.some((seed) => samePosition(seed, edit.previous))) continue
      seeds.splice(Math.min(edit.index, seeds.length), 0, edit.previous)
      return
    }
    const index = seeds.indexOf(edit.next)
    if (index < 0) continue
    const previous = edit.previous
    if (previous === null) seeds.splice(index, 1)
    else {
      if (seeds.some((seed, i) => i !== index && samePosition(seed, previous))) continue
      seeds[index] = previous
    }
    return
  }
}

function saveExact<T extends { label: SeedLabel }>(
  seeds: T[],
  history: SeedEdit<T>[],
  index: number | null,
  next: T,
  samePosition: PositionMatch<T>,
  maxSeeds: number,
): boolean {
  if (index === null) {
    if (seeds.length >= maxSeeds || seeds.some((seed) => samePosition(seed, next))) return false
    seeds.push(next)
    history.push({ next, previous: null })
    return true
  }
  if (!Number.isSafeInteger(index) || index < 0 || index >= seeds.length) return false
  const previous = seeds[index]
  if (previous === undefined || seeds.some((seed, i) => i !== index && samePosition(seed, next)))
    return false
  if (samePosition(previous, next) && previous.label === next.label) return true
  seeds[index] = next
  history.push({ next, previous })
  return true
}

function removeExact<T>(seeds: T[], history: SeedEdit<T>[], index: number): boolean {
  if (!Number.isSafeInteger(index) || index < 0 || index >= seeds.length) return false
  const previous = seeds[index]
  if (previous === undefined) return false
  seeds.splice(index, 1)
  history.push({ next: null, previous, index })
  return true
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

  saveExact2D(index: number | null, seed: Seed, roi: ROISelection | null): boolean {
    if (
      roi === null ||
      !Number.isSafeInteger(seed.x) ||
      !Number.isSafeInteger(seed.y) ||
      !inside2D(seed.x, seed.y, roi)
    )
      return false
    const area = (roi.x_max - roi.x_min) * (roi.y_max - roi.y_min)
    return saveExact(
      this.seeds2D,
      this.history2D,
      index,
      { ...seed },
      same2D,
      Math.min(2048, area - 1),
    )
  }

  saveExact3D(index: number | null, seed: Seed3D, roi: ROI3DSelection | null): boolean {
    if (
      roi === null ||
      ![seed.i, seed.j, seed.k].every(Number.isSafeInteger) ||
      !inside3D(seed.i, seed.j, seed.k, roi)
    )
      return false
    const volume = (roi.i_max - roi.i_min) * (roi.j_max - roi.j_min) * (roi.k_max - roi.k_min)
    return saveExact(
      this.seeds3D,
      this.history3D,
      index,
      { ...seed },
      same3D,
      Math.min(2048, volume - 1),
    )
  }

  removeExact2D(index: number): boolean {
    return removeExact(this.seeds2D, this.history2D, index)
  }

  removeExact3D(index: number): boolean {
    return removeExact(this.seeds3D, this.history3D, index)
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
    this.history2D = this.history2D.filter(
      ({ next, previous }) =>
        (next === null || inside2D(next.x, next.y, roi)) &&
        (previous === null || inside2D(previous.x, previous.y, roi)),
    )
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
    this.history3D = this.history3D.filter(
      ({ next, previous }) =>
        (next === null || inside3D(next.i, next.j, next.k, roi)) &&
        (previous === null || inside3D(previous.i, previous.j, previous.k, roi)),
    )
    return before - this.seeds3D.length
  }

  undoLast2D(): void {
    undoEdit(this.seeds2D, this.history2D, same2D)
  }

  undoLast3D(): void {
    undoEdit(this.seeds3D, this.history3D, same3D)
  }

  clearAll(): void {
    this.seeds2D = []
    this.seeds3D = []
    this.history2D = []
    this.history3D = []
  }
}
