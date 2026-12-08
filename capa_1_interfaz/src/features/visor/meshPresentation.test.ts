import { describe, expect, it, vi } from 'vitest'

import type { MeshDTO } from '../../shared/types/contracts'

import { MeshPresentation } from './meshPresentation'

const partial: MeshDTO = {
  status: 'PARTIAL',
  vertices: {
    dtype: 'float32_le',
    shape: [3, 3],
    order: 'C',
    encoding: 'base64',
    data: 'AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA',
  },
  faces: {
    dtype: 'uint32_le',
    shape: [1, 3],
    order: 'C',
    encoding: 'base64',
    data: 'AAAAAAEAAAACAAAA',
  },
  frame: 'RAS+',
  units: 'mm',
  reason: null,
  warnings: [],
}

function mockViewer() {
  return { setMesh: vi.fn(), resize: vi.fn(), destroy: vi.fn() }
}

function fail(): never {
  throw new Error('Fallo simulado del visor')
}

describe('presentación aislada de malla', () => {
  it('conserva PARTIAL y comunica el fallo de creación de WebGL por separado', () => {
    const presenter = new MeshPresentation(fail, vi.fn())
    expect(() => presenter.show(partial)).not.toThrow()
    expect(presenter.getStatus().backend).toContain('PARTIAL')
    expect(presenter.getStatus().clientFailed).toBe(true)
    expect(presenter.getStatus().client).toContain('Se conservan')
  })
  it('aísla una excepción de setMesh y permite una nueva presentación', () => {
    const broken = mockViewer()
    broken.setMesh.mockImplementation(fail)
    const recovered = mockViewer()
    const factory = vi.fn().mockReturnValueOnce(broken).mockReturnValueOnce(recovered)
    const presenter = new MeshPresentation(factory, vi.fn())
    expect(() => presenter.show(partial)).not.toThrow()
    expect(broken.destroy).toHaveBeenCalledOnce()
    expect(presenter.getStatus().clientFailed).toBe(true)
    presenter.show({ ...partial, status: 'OK' })
    expect(recovered.setMesh).toHaveBeenCalledOnce()
    expect(presenter.getStatus().backend).toContain('OK')
    expect(presenter.getStatus().clientFailed).toBe(false)
  })
  it('distingue indisponibilidad del backend de un fallo de renderizado', () => {
    const factory = vi.fn(mockViewer)
    const presenter = new MeshPresentation(factory, vi.fn())
    presenter.show({ status: 'UNAVAILABLE', reason: 'NO_SURFACE' })
    expect(presenter.getStatus().backend).toContain('UNAVAILABLE')
    expect(presenter.getStatus().backend).toContain('NO_SURFACE')
    expect(presenter.getStatus().clientFailed).toBe(false)
    presenter.show({ status: 'FAILED', reason: 'MESH_GENERATION_FAILED' })
    expect(presenter.getStatus().backend).toContain('FAILED')
    presenter.show({ status: 'NOT_RUN' })
    expect(presenter.getStatus().backend).toContain('NOT_RUN')
    expect(factory).not.toHaveBeenCalled()
  })
  it('limpia una superficie antigua cuando la nueva ejecución no tiene malla', () => {
    const viewer = mockViewer()
    const presenter = new MeshPresentation(() => viewer, vi.fn())
    presenter.show(partial)
    presenter.show({ status: 'NOT_RUN' })
    expect(viewer.setMesh).toHaveBeenLastCalledWith(null)
    expect(presenter.getStatus().backend).toContain('NOT_RUN')
  })
  it('aísla resize y excepciones al liberar recursos', () => {
    const viewer = mockViewer()
    const presenter = new MeshPresentation(() => viewer, vi.fn())
    presenter.show(partial)
    viewer.resize.mockImplementation(fail)
    viewer.destroy.mockImplementation(fail)
    expect(() => presenter.resize()).not.toThrow()
    expect(presenter.getStatus().clientFailed).toBe(true)
    expect(presenter.getStatus().backend).toContain('PARTIAL')
  })
  it('aísla fallos asíncronos e ignora avisos de visores descartados', () => {
    const callbacks: (() => void)[] = []
    const presenter = new MeshPresentation((onFailure) => {
      callbacks.push(onFailure)
      return mockViewer()
    }, vi.fn())
    presenter.show(partial)
    callbacks[0]?.()
    expect(presenter.getStatus().clientFailed).toBe(true)
    presenter.show(partial)
    expect(presenter.getStatus().clientFailed).toBe(false)
    callbacks[0]?.()
    expect(presenter.getStatus().clientFailed).toBe(false)
    callbacks[1]?.()
    expect(presenter.getStatus().clientFailed).toBe(true)
  })
})
