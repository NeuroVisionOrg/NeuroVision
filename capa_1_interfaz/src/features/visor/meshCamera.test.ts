import { describe, expect, it } from 'vitest'

import {
  clampMeshCameraDistance,
  computeMeshCameraFrame,
  resizeMeshCameraDistance,
} from './meshCamera'

describe('Encuadre 3D (UI-AUD-02)', () => {
  it('encuadra una esfera pequena sin imponer una distancia minima absoluta', () => {
    const frame = computeMeshCameraFrame(0.5, 1.6, 45)
    expect(frame.fitDistance).toBeLessThan(2)
    expect(frame.axesLength).toBeCloseTo(0.575)
    expect(frame.minDistance).toBeGreaterThan(frame.radius + frame.near)
  })

  it('mantiene las proporciones del encuadre al cambiar el tamano fisico', () => {
    const small = computeMeshCameraFrame(0.5, 1.6, 45)
    const large = computeMeshCameraFrame(100, 1.6, 45)
    expect(large.fitDistance / small.fitDistance).toBeCloseTo(200)
    expect(large.axesLength / small.axesLength).toBeCloseTo(200)
    expect(large.maxDistance / small.maxDistance).toBeCloseTo(200)
  })

  it('la esfera completa cabe tanto en el eje horizontal como vertical', () => {
    for (const aspect of [0.4, 1, 1.6, 3]) {
      const frame = computeMeshCameraFrame(3, aspect, 45)
      const projected = Math.asin(frame.radius / frame.fitDistance)
      const vertical = Math.PI / 8
      const horizontal = Math.atan(Math.tan(vertical) * aspect)
      expect(projected).toBeLessThan(vertical)
      expect(projected).toBeLessThan(horizontal)
    }
    expect(computeMeshCameraFrame(3, 0.4, 45).fitDistance).toBeGreaterThan(
      computeMeshCameraFrame(3, 1.6, 45).fitDistance,
    )
  })

  it('limita el zoom y mantiene los planos de recorte fuera de la esfera', () => {
    const frame = computeMeshCameraFrame(3, 1.6, 45)
    expect(clampMeshCameraDistance(frame, 0)).toBe(frame.minDistance)
    expect(clampMeshCameraDistance(frame, 1e9)).toBe(frame.maxDistance)
    expect(clampMeshCameraDistance(frame, frame.fitDistance)).toBe(frame.fitDistance)
    expect(frame.minDistance - frame.radius).toBeGreaterThan(frame.near)
    expect(frame.maxDistance + frame.radius).toBeLessThan(frame.far)
  })

  it('recalcula el encuadre al redimensionar sin perder el zoom relativo', () => {
    const before = computeMeshCameraFrame(3, 1.6, 45)
    const after = computeMeshCameraFrame(3, 0.6, 45)
    expect(resizeMeshCameraDistance(before, after, before.fitDistance)).toBeCloseTo(
      after.fitDistance,
    )
    expect(resizeMeshCameraDistance(before, after, 2 * before.fitDistance)).toBeCloseTo(
      2 * after.fitDistance,
    )
  })

  it('maneja una esfera degenerada sin valores no finitos', () => {
    const frame = computeMeshCameraFrame(0, 1, 45)
    expect(frame.near).toBeGreaterThan(0)
    expect(frame.fitDistance).toBeGreaterThan(0)
    expect(Number.isFinite(frame.far)).toBe(true)
  })

  it('rechaza parametros geometricos no validos', () => {
    for (const radius of [-1, NaN, Infinity]) {
      expect(() => computeMeshCameraFrame(radius, 1, 45)).toThrow(RangeError)
    }
    for (const aspect of [0, -1, NaN, Infinity]) {
      expect(() => computeMeshCameraFrame(1, aspect, 45)).toThrow(RangeError)
    }
    for (const fov of [0, 180, NaN, Infinity]) {
      expect(() => computeMeshCameraFrame(1, 1, fov)).toThrow(RangeError)
    }
  })
})
