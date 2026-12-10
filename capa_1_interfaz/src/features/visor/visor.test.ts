import { describe, expect, it } from 'vitest'

import type { ArrayDTO } from '../../shared/types/contracts'

import { composeSliceRGBA, computeAnnotationStyle, computeFitTransform } from './sliceRenderer'
import { buildMeshBufferGeometry } from './ThreeMeshViewer'

function encodeFloat32(values: number[]): ArrayDTO<'float32_le'> {
  const buffer = new ArrayBuffer(values.length * 4)
  const view = new DataView(buffer)
  values.forEach((v, idx) => view.setFloat32(idx * 4, v, true))
  let binary = ''
  for (const b of new Uint8Array(buffer)) {
    binary += String.fromCharCode(b)
  }
  return {
    dtype: 'float32_le',
    shape: [values.length / 3, 3],
    order: 'C',
    encoding: 'base64',
    data: btoa(binary),
  }
}

function encodeUint32(values: number[]): ArrayDTO<'uint32_le'> {
  const buffer = new ArrayBuffer(values.length * 4)
  const view = new DataView(buffer)
  values.forEach((v, idx) => view.setUint32(idx * 4, v, true))
  let binary = ''
  for (const b of new Uint8Array(buffer)) {
    binary += String.fromCharCode(b)
  }
  return {
    dtype: 'uint32_le',
    shape: [values.length / 3, 3],
    order: 'C',
    encoding: 'base64',
    data: btoa(binary),
  }
}

describe('sliceRenderer', () => {
  it('compone píxeles RGBA con máscara y contorno visibles u ocultos', () => {
    const frame = {
      width: 2,
      height: 1,
      grayscale: new Uint8Array([100, 100]),
      mask: new Uint8Array([1, 0]),
      boundaryMask: new Uint8Array([0, 1]),
    }

    const visible = composeSliceRGBA(frame, {
      showMask: true,
      maskOpacity: 0.5,
      showBoundary: true,
    })
    // Píxel 0 tiene máscara cian mezclada; píxel 1 tiene contorno ámbar (250, 204, 21)
    expect(visible[2]).toBeGreaterThan(visible[0] ?? 0)
    expect([visible[4], visible[5], visible[6]]).toEqual([250, 204, 21])

    const hidden = composeSliceRGBA(frame, {
      showMask: false,
      maskOpacity: 0.5,
      showBoundary: false,
    })
    expect([hidden[0], hidden[1], hidden[2]]).toEqual([100, 100, 100])
    expect([hidden[4], hidden[5], hidden[6]]).toEqual([100, 100, 100])
  })

  it('calcula escala y centrado proporcional para ajustar la imagen al viewport', () => {
    const transform = computeFitTransform(800, 600, 200, 100, 0)
    expect(transform.scale).toBe(4)
    expect(transform.offsetX).toBe(0)
    expect(transform.offsetY).toBe(100)
  })
})

describe('buildMeshBufferGeometry', () => {
  it('construye BufferGeometry 3D válida a partir de vértices float32_le y caras uint32_le', () => {
    const geometry = buildMeshBufferGeometry({
      vertices: encodeFloat32([0, 0, 0, 10, 0, 0, 0, 10, 0]),
      faces: encodeUint32([0, 1, 2]),
    })

    const position = geometry.getAttribute('position')
    expect(position.count).toBe(3)
    expect(geometry.getIndex()?.count).toBe(3)
    geometry.dispose()
  })
})

describe('tamaño visual de las anotaciones', () => {
  it.each([0.25, 1, 4, 20, 140])('conserva el tamaño en pantalla con escala %s', (scale) => {
    const style = computeAnnotationStyle(scale)

    expect(style.strokeWidth * scale).toBeCloseTo(1.5)
    expect(style.radius * scale).toBeCloseTo(4)
  })
})
