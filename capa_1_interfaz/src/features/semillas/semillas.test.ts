import { describe, expect, it } from 'vitest'

import { SeedStore, projectSeeds3DToSlice, validateSeedSet } from './seedManager'

describe('SeedStore', () => {
  const roi2d = { x_min: 10, y_min: 10, x_max: 40, y_max: 40 }
  const roi3d = { i_min: 5, j_min: 5, k_min: 2, i_max: 25, j_max: 25, k_max: 8 }

  it('acepta semillas dentro de la ROI 2D, reemplaza duplicados y rechaza fuera de ROI', () => {
    const store = new SeedStore()
    expect(store.addSeed2D(5, 5, 'foreground', roi2d)).toEqual({
      accepted: false,
      reason: 'OUTSIDE_ROI',
    })
    expect(store.addSeed2D(15, 15, 'foreground', roi2d)).toEqual({
      accepted: true,
      reason: 'OK',
    })
    // Misma coordenada actualiza la etiqueta sin duplicar
    expect(store.addSeed2D(15, 15, 'background', roi2d)).toEqual({
      accepted: true,
      reason: 'OK',
    })
    expect(store.getSeeds2D()).toEqual([{ x: 15, y: 15, label: 'background' }])
  })

  it('depura semillas que quedan fuera tras redefinir la ROI', () => {
    const store = new SeedStore()
    store.addSeed2D(12, 12, 'foreground', roi2d)
    store.addSeed2D(35, 35, 'background', roi2d)
    const removed = store.pruneToRoi2D({ x_min: 10, y_min: 10, x_max: 20, y_max: 20 })
    expect(removed).toBe(1)
    expect(store.getSeeds2D()).toEqual([{ x: 12, y: 12, label: 'foreground' }])
  })

  it('proyecta semillas 3D únicamente al corte axial k correspondiente', () => {
    const store = new SeedStore()
    store.addSeed3D(10, 12, 3, 'foreground', roi3d)
    store.addSeed3D(18, 20, 5, 'background', roi3d)

    expect(projectSeeds3DToSlice(store.getSeeds3D(), 3)).toEqual([
      { x: 10, y: 12, label: 'foreground' },
    ])
    expect(projectSeeds3DToSlice(store.getSeeds3D(), 4)).toEqual([])
  })
})

describe('validateSeedSet', () => {
  it('exige presencia simultánea de semillas foreground y background', () => {
    expect(validateSeedSet([]).isValid).toBe(false)
    expect(validateSeedSet([{ label: 'foreground' }]).isValid).toBe(false)
    expect(validateSeedSet([{ label: 'background' }]).isValid).toBe(false)
    expect(validateSeedSet([{ label: 'foreground' }, { label: 'background' }]).isValid).toBe(true)
  })
})

describe('regresiones R2.4 del historial de semillas', () => {
  const roi2d = { x_min: 0, y_min: 0, x_max: 8, y_max: 8 }
  const roi3d = { i_min: 0, j_min: 0, k_min: 0, i_max: 8, j_max: 8, k_max: 8 }
  it('deshacer una edición 2D recupera la etiqueta sin eliminar otra semilla', () => {
    const store = new SeedStore()
    store.addSeed2D(1, 1, 'foreground', roi2d)
    store.addSeed2D(2, 2, 'background', roi2d)
    store.addSeed2D(1, 1, 'background', roi2d)
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([
      { x: 1, y: 1, label: 'foreground' },
      { x: 2, y: 2, label: 'background' },
    ])
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([{ x: 1, y: 1, label: 'foreground' }])
  })
  it('deshacer una edición 3D conserva las semillas de otros cortes', () => {
    const store = new SeedStore()
    store.addSeed3D(1, 1, 1, 'foreground', roi3d)
    store.addSeed3D(1, 1, 4, 'background', roi3d)
    store.addSeed3D(1, 1, 1, 'background', roi3d)
    store.undoLast3D()
    expect(store.getSeeds3D()).toEqual([
      { i: 1, j: 1, k: 1, label: 'foreground' },
      { i: 1, j: 1, k: 4, label: 'background' },
    ])
  })
  it('un clic idéntico o rechazado no crea una edición falsa', () => {
    const store = new SeedStore()
    store.addSeed2D(1, 1, 'foreground', roi2d)
    store.addSeed2D(1, 1, 'foreground', roi2d)
    store.addSeed2D(9, 1, 'background', roi2d)
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([])
  })
  it('deshacer después de recortar la ROI nunca recupera semillas externas', () => {
    const store = new SeedStore()
    store.addSeed2D(1, 1, 'foreground', roi2d)
    store.addSeed2D(7, 7, 'background', roi2d)
    store.addSeed2D(7, 7, 'foreground', roi2d)
    store.pruneToRoi2D({ ...roi2d, x_max: 4, y_max: 4 })
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([])
    store.addSeed3D(1, 1, 1, 'foreground', roi3d)
    store.addSeed3D(1, 1, 7, 'background', roi3d)
    store.pruneToRoi3D({ ...roi3d, k_max: 4 })
    store.undoLast3D()
    expect(store.getSeeds3D()).toEqual([])
  })
  it('limpiar elimina las semillas y su historial de ambos modos', () => {
    const store = new SeedStore()
    store.addSeed2D(1, 1, 'foreground', roi2d)
    store.addSeed3D(1, 1, 1, 'background', roi3d)
    store.clearAll()
    store.undoLast2D()
    store.undoLast3D()
    expect(store.getSeeds2D()).toEqual([])
    expect(store.getSeeds3D()).toEqual([])
  })
})

const exactRoi2D = { x_min: 20, x_max: 60, y_min: 10, y_max: 50 }
const exactRoi3D = { i_min: 10, i_max: 14, j_min: 20, j_max: 25, k_min: 30, k_max: 36 }

describe('edicion exacta de semillas', () => {
  it('agrega, mueve, cambia clase, elimina y deshace en 2D', () => {
    const store = new SeedStore()
    const a = { x: 20, y: 10, label: 'background' } as const
    const b = { x: 34, y: 25, label: 'foreground' } as const
    const moved = { x: 35, y: 25, label: 'background' } as const
    expect(store.saveExact2D(null, a, exactRoi2D)).toBe(true)
    expect(store.saveExact2D(null, b, exactRoi2D)).toBe(true)
    expect(store.saveExact2D(1, moved, exactRoi2D)).toBe(true)
    expect(store.getSeeds2D()).toEqual([a, moved])
    expect(store.removeExact2D(0)).toBe(true)
    expect(store.getSeeds2D()).toEqual([moved])
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([a, moved])
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([a, b])
  })
  it('conserva k y deshace la edicion y eliminacion 3D', () => {
    const store = new SeedStore()
    const a = { i: 10, j: 20, k: 30, label: 'background' } as const
    const b = { i: 12, j: 23, k: 34, label: 'foreground' } as const
    const moved = { ...b, k: 35 }
    expect(store.saveExact3D(null, a, exactRoi3D)).toBe(true)
    expect(store.saveExact3D(null, b, exactRoi3D)).toBe(true)
    expect(store.saveExact3D(1, moved, exactRoi3D)).toBe(true)
    expect(store.removeExact3D(1)).toBe(true)
    store.undoLast3D()
    expect(store.getSeeds3D()).toEqual([a, moved])
    store.undoLast3D()
    expect(store.getSeeds3D()).toEqual([a, b])
  })
  it('rechaza entradas invalidas o duplicadas sin modificar datos ni historial', () => {
    const store = new SeedStore()
    const a = { x: 20, y: 10, label: 'background' } as const
    const b = { x: 34, y: 25, label: 'foreground' } as const
    store.saveExact2D(null, a, exactRoi2D)
    store.saveExact2D(null, b, exactRoi2D)
    expect(store.saveExact2D(null, a, exactRoi2D)).toBe(false)
    expect(store.saveExact2D(1, a, exactRoi2D)).toBe(false)
    expect(store.saveExact2D(1, { ...b, x: 60 }, exactRoi2D)).toBe(false)
    expect(store.saveExact2D(1, { ...b, y: 25.5 }, exactRoi2D)).toBe(false)
    expect(store.saveExact2D(1, { ...b, y: NaN }, exactRoi2D)).toBe(false)
    expect(store.saveExact2D(20, b, exactRoi2D)).toBe(false)
    expect(store.removeExact2D(-1)).toBe(false)
    expect(store.saveExact2D(1, b, null)).toBe(false)
    expect(store.getSeeds2D()).toEqual([a, b])
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([a])
  })
  it('no admite una semilla en el limite exclusivo k', () => {
    const store = new SeedStore()
    expect(store.saveExact3D(null, { i: 12, j: 23, k: 36, label: 'foreground' }, exactRoi3D)).toBe(
      false,
    )
    expect(store.getSeeds3D()).toEqual([])
  })
  it('reserva al menos una incognita y no registra ediciones identicas', () => {
    const store = new SeedStore()
    const roi = { x_min: 0, x_max: 2, y_min: 0, y_max: 2 }
    const a = { x: 0, y: 0, label: 'foreground' } as const
    expect(store.saveExact2D(null, a, roi)).toBe(true)
    expect(store.saveExact2D(null, { ...a, x: 1 }, roi)).toBe(true)
    const b = { ...a, y: 1, label: 'background' } as const
    expect(store.saveExact2D(null, b, roi)).toBe(true)
    expect(store.saveExact2D(null, { ...b, x: 1 }, roi)).toBe(false)
    expect(store.saveExact2D(2, b, roi)).toBe(true)
    store.undoLast2D()
    expect(store.getSeeds2D()).toHaveLength(2)
  })
  it('no resucita semillas externas ni crea duplicados al deshacer tras recortar', () => {
    const store = new SeedStore()
    const a = { x: 20, y: 10, label: 'background' } as const
    const b = { x: 50, y: 40, label: 'foreground' } as const
    store.saveExact2D(null, a, exactRoi2D)
    store.saveExact2D(null, b, exactRoi2D)
    store.removeExact2D(0)
    store.saveExact2D(0, { ...a, label: 'foreground' }, exactRoi2D)
    store.pruneToRoi2D({ ...exactRoi2D, x_max: 40, y_max: 30 })
    store.undoLast2D()
    expect(store.getSeeds2D()).toEqual([{ ...a, label: 'foreground' }])
  })
})
