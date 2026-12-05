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
