import { describe, expect, it } from 'vitest'

import type { ArrayDTO } from '../types/contracts'

import { extractAxialSliceUint8 } from './arrayDecoder'
import { expandRoiMask2D, expandRoiMask3D } from './roiMaskProjection'

function dto(shape: readonly number[], values: readonly number[]): ArrayDTO<'uint8'> {
  return {
    dtype: 'uint8',
    shape,
    order: 'C',
    encoding: 'base64',
    data: btoa(String.fromCharCode(...values)),
  }
}

describe('proyeccion de mascaras locales', () => {
  it('coloca la mascara 2D en una ROI rectangular desplazada', () => {
    const mask = expandRoiMask2D(dto([2, 3], [0, 1, 0, 1, 0, 1]), [5, 7], {
      x_min: 2,
      y_min: 1,
      x_max: 5,
      y_max: 3,
    })

    const foreground = Array.from(mask.keys()).filter((i) => mask[i] === 1)

    expect(mask).toHaveLength(35)
    expect(foreground).toEqual([10, 16, 18])
  })

  it('conserva orden C, desplazamiento 3D y orientacion axial', () => {
    const mask = expandRoiMask3D(dto([2, 2, 2], [1, 0, 0, 0, 0, 0, 0, 1]), [5, 6, 7], {
      i_min: 1,
      i_max: 3,
      j_min: 2,
      j_max: 4,
      k_min: 3,
      k_max: 5,
    })

    const foreground = Array.from(mask.keys()).filter((i) => mask[i] === 1)

    expect(foreground).toEqual([59, 109])

    expect(extractAxialSliceUint8(mask, [5, 6, 7], 2).every((value) => value === 0)).toBe(true)

    expect(extractAxialSliceUint8(mask, [5, 6, 7], 3)[11]).toBe(1)
    expect(extractAxialSliceUint8(mask, [5, 6, 7], 4)[17]).toBe(1)
  })

  it('rechaza mascaras no binarias, formas y ROI incompatibles', () => {
    const roi = { x_min: 1, y_min: 1, x_max: 3, y_max: 3 }

    expect(() => expandRoiMask2D(dto([2, 2], [0, 1, 2, 0]), [4, 4], roi)).toThrow(RangeError)

    expect(() => expandRoiMask2D(dto([1, 4], [0, 1, 1, 0]), [4, 4], roi)).toThrow(RangeError)

    expect(() => expandRoiMask2D(dto([2, 2], [0, 1, 1, 0]), [2, 2], roi)).toThrow(RangeError)
  })
})
