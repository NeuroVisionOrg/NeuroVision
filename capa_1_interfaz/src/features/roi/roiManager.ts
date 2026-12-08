import type { ROI3DSelection, ROISelection } from '../../shared/types/contracts'

export interface GridPoint2D {
  readonly x: number
  readonly y: number
}

/**
 * Normaliza dos esquinas de arrastre en píxeles enteros a una caja semiabierta
 * [x_min, x_max) x [y_min, y_max) dentro de [0, width] x [0, height].
 */
export function normalizeRoi2D(
  start: GridPoint2D,
  end: GridPoint2D,
  width: number,
  height: number,
): ROISelection | null {
  if (width < 2 || height < 2) {
    return null
  }
  const xMin = Math.max(0, Math.min(width - 1, Math.min(start.x, end.x)))
  const yMin = Math.max(0, Math.min(height - 1, Math.min(start.y, end.y)))
  const xMax = Math.max(xMin + 1, Math.min(width, Math.max(start.x, end.x) + 1))
  const yMax = Math.max(yMin + 1, Math.min(height, Math.max(start.y, end.y) + 1))

  if (xMax - xMin < 2 || yMax - yMin < 2) {
    return null
  }
  return { x_min: xMin, y_min: yMin, x_max: xMax, y_max: yMax }
}

export function isPixelInsideRoi2D(x: number, y: number, roi: ROISelection): boolean {
  return x >= roi.x_min && x < roi.x_max && y >= roi.y_min && y < roi.y_max
}

export function isVoxelInsideRoi3D(i: number, j: number, k: number, roi: ROI3DSelection): boolean {
  return (
    i >= roi.i_min &&
    i < roi.i_max &&
    j >= roi.j_min &&
    j < roi.j_max &&
    k >= roi.k_min &&
    k < roi.k_max
  )
}

/**
 * Construye una ROI 3D cuboidal [i_min, i_max) x [j_min, j_max) x [k_min, k_max)
 * a partir de una caja 2D en el plano axial y un rango de cortes k.
 */
export function buildRoi3DFromAxialBox(
  axialBox: ROISelection,
  kMinInput: number,
  kMaxInput: number,
  depth: number,
): ROI3DSelection {
  if (depth < 1) {
    throw new RangeError('La profundidad del volumen 3D debe ser al menos 1')
  }
  const clampedMin = Math.max(0, Math.min(depth - 1, Math.min(kMinInput, kMaxInput)))
  const clampedMax = Math.max(clampedMin + 1, Math.min(depth, Math.max(kMinInput, kMaxInput)))

  return {
    i_min: axialBox.x_min,
    j_min: axialBox.y_min,
    k_min: clampedMin,
    i_max: axialBox.x_max,
    j_max: axialBox.y_max,
    k_max: clampedMax,
  }
}

/**
 * Proyecta la ROI 3D sobre el corte axial k para dibujarla en el visor 2D.
 * Devuelve null si el corte k está fuera de [k_min, k_max).
 */
export function projectRoi3DToAxialSlice(
  roi3D: ROI3DSelection,
  sliceIndex: number,
): ROISelection | null {
  if (sliceIndex < roi3D.k_min || sliceIndex >= roi3D.k_max) {
    return null
  }
  return {
    x_min: roi3D.i_min,
    y_min: roi3D.j_min,
    x_max: roi3D.i_max,
    y_max: roi3D.j_max,
  }
}

export class RoiStore {
  private roi2D: ROISelection | null = null
  private roi3D: ROI3DSelection | null = null
  private dragAnchor: GridPoint2D | null = null
  private draftRoi: ROISelection | null = null

  restore2D(roi: ROISelection): void {
    this.clear()
    this.roi2D = { ...roi }
  }

  restore3D(roi: ROI3DSelection): void {
    this.clear()
    this.roi3D = { ...roi }
  }

  getRoi2D(): ROISelection | null {
    return this.roi2D
  }

  getRoi3D(): ROI3DSelection | null {
    return this.roi3D
  }

  getDraftRoi(): ROISelection | null {
    return this.draftRoi
  }

  startDrag(anchor: GridPoint2D): void {
    this.dragAnchor = anchor
    this.draftRoi = null
  }

  updateDrag(current: GridPoint2D, width: number, height: number): ROISelection | null {
    if (this.dragAnchor === null) {
      return null
    }
    this.draftRoi = normalizeRoi2D(this.dragAnchor, current, width, height)
    return this.draftRoi
  }

  commitDrag2D(end: GridPoint2D, width: number, height: number): ROISelection | null {
    if (this.dragAnchor === null) {
      return this.roi2D
    }
    const committed = normalizeRoi2D(this.dragAnchor, end, width, height)
    this.dragAnchor = null
    this.draftRoi = null
    if (committed !== null) {
      this.roi2D = committed
    }
    return this.roi2D
  }

  commitDrag3D(
    end: GridPoint2D,
    width: number,
    height: number,
    kMin: number,
    kMax: number,
    depth: number,
  ): ROI3DSelection | null {
    if (this.dragAnchor === null) {
      return this.roi3D
    }
    const axial = normalizeRoi2D(this.dragAnchor, end, width, height)
    this.dragAnchor = null
    this.draftRoi = null
    if (axial !== null) {
      this.roi3D = buildRoi3DFromAxialBox(axial, kMin, kMax, depth)
    }
    return this.roi3D
  }

  updateRoi3DSliceRange(kMin: number, kMax: number, depth: number): ROI3DSelection | null {
    if (this.roi3D === null) {
      return null
    }
    const axial: ROISelection = {
      x_min: this.roi3D.i_min,
      y_min: this.roi3D.j_min,
      x_max: this.roi3D.i_max,
      y_max: this.roi3D.j_max,
    }
    this.roi3D = buildRoi3DFromAxialBox(axial, kMin, kMax, depth)
    return this.roi3D
  }

  cancelDrag(): void {
    this.dragAnchor = null
    this.draftRoi = null
  }

  clear(): void {
    this.roi2D = null
    this.roi3D = null
    this.dragAnchor = null
    this.draftRoi = null
  }
}
