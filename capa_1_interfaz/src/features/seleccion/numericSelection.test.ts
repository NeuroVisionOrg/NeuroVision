import { describe, expect, it } from 'vitest'

import { validExactRoi2D, validExactRoi3D } from './numericSelection'

const roi2d = { x_min: 20, x_max: 60, y_min: 10, y_max: 50 }
const roi3d = { i_min: 10, i_max: 14, j_min: 20, j_max: 25, k_min: 30, k_max: 36 }

describe('ROI exacta (UI-AUD-01)', () => {
  it('conserva los limites exclusivos de FX-03 y FX-04', () => {
    expect(validExactRoi2D(roi2d, 120, 80)).toBe(true)
    expect(validExactRoi3D(roi3d, 18, 26, 38)).toBe(true)
  })
  it('rechaza coordenadas fraccionarias, vacias y limites invertidos o fuera del dominio', () => {
    for (const x_min of [NaN, -1, 20.5, 60]) {
      expect(validExactRoi2D({ ...roi2d, x_min }, 120, 80)).toBe(false)
    }
    expect(validExactRoi2D({ ...roi2d, x_max: 121 }, 120, 80)).toBe(false)
    expect(validExactRoi3D({ ...roi3d, k_max: 39 }, 18, 26, 38)).toBe(false)
    expect(validExactRoi3D({ ...roi3d, k_min: 36 }, 18, 26, 38)).toBe(false)
  })
  it('respeta dimensiones minimas del visor y el presupuesto de 16384 elementos', () => {
    expect(validExactRoi2D({ x_min: 0, x_max: 64, y_min: 0, y_max: 64 }, 128, 128)).toBe(true)
    expect(validExactRoi2D({ x_min: 0, x_max: 65, y_min: 0, y_max: 64 }, 128, 128)).toBe(true)
    expect(validExactRoi2D({ ...roi2d, x_max: 21 }, 120, 80)).toBe(false)
    expect(
      validExactRoi3D(
        { i_min: 0, i_max: 16, j_min: 0, j_max: 16, k_min: 0, k_max: 16 },
        32,
        32,
        32,
      ),
    ).toBe(true)
    expect(
      validExactRoi3D(
        { i_min: 0, i_max: 16, j_min: 0, j_max: 16, k_min: 0, k_max: 17 },
        32,
        32,
        32,
      ),
    ).toBe(true)
  })
})

it('admite la frontera ampliada y rechaza su exceso', () => {
  expect(validExactRoi2D({ x_min: 0, x_max: 128, y_min: 0, y_max: 128 }, 512, 512)).toBe(true)
  expect(validExactRoi2D({ x_min: 0, x_max: 129, y_min: 0, y_max: 128 }, 512, 512)).toBe(false)

  const roi = { i_min: 0, i_max: 32, j_min: 0, j_max: 32, k_min: 0, k_max: 16 }
  expect(validExactRoi3D(roi, 32, 32, 32)).toBe(true)
  expect(validExactRoi3D({ ...roi, k_max: 17 }, 32, 32, 32)).toBe(false)
})
