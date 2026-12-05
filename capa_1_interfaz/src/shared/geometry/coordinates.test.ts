import { describe, expect, it } from 'vitest'

import type { ArrayDTO } from '../types/contracts'

import { decodeArrayDTO, extractAxialSliceUint8 } from './arrayDecoder'

function encodeBytes(bytes: Uint8Array): string {
  let binary = ''
  for (const byte of bytes) {
    binary += String.fromCharCode(byte)
  }
  return btoa(binary)
}

describe('decodeArrayDTO', () => {
  it('decodifica arreglos uint8, float32_le y uint32_le en orden C little-endian', () => {
    const u8Dto: ArrayDTO<'uint8'> = {
      dtype: 'uint8',
      shape: [2, 2],
      order: 'C',
      encoding: 'base64',
      data: encodeBytes(new Uint8Array([0, 64, 128, 255])),
    }
    expect(Array.from(decodeArrayDTO(u8Dto))).toEqual([0, 64, 128, 255])

    const f32Buffer = new ArrayBuffer(12)
    const f32View = new DataView(f32Buffer)
    f32View.setFloat32(0, 1.5, true)
    f32View.setFloat32(4, -2.25, true)
    f32View.setFloat32(8, 3.75, true)
    const f32Dto: ArrayDTO<'float32_le'> = {
      dtype: 'float32_le',
      shape: [1, 3],
      order: 'C',
      encoding: 'base64',
      data: encodeBytes(new Uint8Array(f32Buffer)),
    }
    expect(Array.from(decodeArrayDTO(f32Dto))).toEqual([1.5, -2.25, 3.75])

    const u32Buffer = new ArrayBuffer(12)
    const u32View = new DataView(u32Buffer)
    u32View.setUint32(0, 0, true)
    u32View.setUint32(4, 1, true)
    u32View.setUint32(8, 2, true)
    const u32Dto: ArrayDTO<'uint32_le'> = {
      dtype: 'uint32_le',
      shape: [1, 3],
      order: 'C',
      encoding: 'base64',
      data: encodeBytes(new Uint8Array(u32Buffer)),
    }
    expect(Array.from(decodeArrayDTO(u32Dto))).toEqual([0, 1, 2])
  })

  it('rechaza longitudes incompatibles con shape y dtype', () => {
    const invalidDto: ArrayDTO<'uint8'> = {
      dtype: 'uint8',
      shape: [2, 3],
      order: 'C',
      encoding: 'base64',
      data: encodeBytes(new Uint8Array([1, 2, 3])),
    }
    expect(() => decodeArrayDTO(invalidDto)).toThrow(RangeError)
  })
})

describe('extractAxialSliceUint8', () => {
  it('proyecta un volumen [i, j, k] al plano axial [j, i]', () => {
    // Volumen 2x3x2: valor = i * 100 + j * 10 + k
    const volume = new Uint8Array(2 * 3 * 2)
    for (let i = 0; i < 2; i += 1) {
      for (let j = 0; j < 3; j += 1) {
        for (let k = 0; k < 2; k += 1) {
          volume[(i * 3 + j) * 2 + k] = i * 100 + j * 10 + k
        }
      }
    }

    const sliceK1 = extractAxialSliceUint8(volume, [2, 3, 2], 1)
    // Filas j = 0..2, columnas i = 0..1
    expect(Array.from(sliceK1)).toEqual([1, 101, 11, 111, 21, 121])
  })
})
