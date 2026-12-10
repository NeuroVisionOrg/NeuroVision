import { describe, expect, it } from 'vitest'

import {
  RoiStore,
  buildRoi3DFromAxialBox,
  isPixelInsideRoi2D,
  normalizeRoi2D,
  projectRoi3DToAxialSlice,
} from './roiManager'

describe('normalizeRoi2D', () => {
  it('normaliza arrastres invertidos a coordenadas semiabiertas [min, max)', () => {
    const roi = normalizeRoi2D({ x: 30, y: 40 }, { x: 10, y: 15 }, 100, 100)
    expect(roi).toEqual({
      x_min: 10,
      y_min: 15,
      x_max: 31,
      y_max: 41,
    })
    expect(roi !== null && isPixelInsideRoi2D(10, 15, roi)).toBe(true)
    expect(roi !== null && isPixelInsideRoi2D(30, 40, roi)).toBe(true)
    expect(roi !== null && isPixelInsideRoi2D(31, 41, roi)).toBe(false)
  })

  it('descarta cajas degeneradas menores a 2x2 píxeles', () => {
    expect(normalizeRoi2D({ x: 5, y: 5 }, { x: 5, y: 5 }, 50, 50)).toBeNull()
  })
})

describe('ROI 3D y proyección axial', () => {
  it('construye ROI3DSelection y la proyecta únicamente en cortes dentro de [k_min, k_max)', () => {
    const roi3d = buildRoi3DFromAxialBox({ x_min: 4, y_min: 6, x_max: 20, y_max: 25 }, 2, 7, 12)
    expect(roi3d).toEqual({
      i_min: 4,
      j_min: 6,
      k_min: 2,
      i_max: 20,
      j_max: 25,
      k_max: 7,
    })

    expect(projectRoi3DToAxialSlice(roi3d, 1)).toBeNull()
    expect(projectRoi3DToAxialSlice(roi3d, 4)).toEqual({
      x_min: 4,
      y_min: 6,
      x_max: 20,
      y_max: 25,
    })
    expect(projectRoi3DToAxialSlice(roi3d, 7)).toBeNull()
  })
})

describe('RoiStore', () => {
  it('gestiona el flujo startDrag -> updateDrag -> commitDrag2D -> clear', () => {
    const store = new RoiStore()
    store.startDrag({ x: 2, y: 3 })
    expect(store.updateDrag({ x: 12, y: 14 }, 64, 64)).toEqual({
      x_min: 2,
      y_min: 3,
      x_max: 13,
      y_max: 15,
    })
    const committed = store.commitDrag2D({ x: 12, y: 14 }, 64, 64)
    expect(committed).toEqual({
      x_min: 2,
      y_min: 3,
      x_max: 13,
      y_max: 15,
    })
    expect(store.getDraftRoi()).toBeNull()
    store.clear()
    expect(store.getRoi2D()).toBeNull()
  })
})
