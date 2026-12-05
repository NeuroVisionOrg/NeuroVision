import type { ArrayDType, ArrayDTO, Shape3D } from '../types/contracts'

export type DecodedTypedArray = Uint8Array | Float32Array | Uint32Array

const BYTES_PER_ELEMENT: Record<ArrayDType, number> = {
  uint8: 1,
  float32_le: 4,
  uint32_le: 4,
}

function validateShape(shape: readonly number[]): number {
  if (shape.length === 0) {
    throw new RangeError('La forma del arreglo no puede estar vacía')
  }
  let total = 1
  for (const dim of shape) {
    if (!Number.isInteger(dim) || dim <= 0) {
      throw new RangeError('Todas las dimensiones del arreglo deben ser enteros positivos')
    }
    total *= dim
  }
  return total
}

function decodeBase64ToBytes(encoded: string): Uint8Array {
  const normalized = encoded.replace(/\s+/g, '')
  if (normalized.length % 4 !== 0 || !/^[A-Za-z0-9+/]*={0,2}$/.test(normalized)) {
    throw new Error('Cadena Base64 inválida en ArrayDTO')
  }
  const binary = atob(normalized)
  const bytes = new Uint8Array(binary.length)
  for (let idx = 0; idx < binary.length; idx += 1) {
    bytes[idx] = binary.charCodeAt(idx)
  }
  return bytes
}

export function decodeArrayDTO(dto: ArrayDTO<'uint8'>): Uint8Array
export function decodeArrayDTO(dto: ArrayDTO<'float32_le'>): Float32Array
export function decodeArrayDTO(dto: ArrayDTO<'uint32_le'>): Uint32Array
export function decodeArrayDTO(dto: ArrayDTO): DecodedTypedArray
export function decodeArrayDTO(dto: ArrayDTO): DecodedTypedArray {
  if (dto.order !== 'C' || dto.encoding !== 'base64') {
    throw new Error('ArrayDTO requiere orden C y codificación base64')
  }
  const elementCount = validateShape(dto.shape)
  const bytes = decodeBase64ToBytes(dto.data)
  const expectedBytes = elementCount * BYTES_PER_ELEMENT[dto.dtype]
  if (bytes.byteLength !== expectedBytes) {
    throw new RangeError(
      `Longitud de bytes (${bytes.byteLength}) incompatible con forma y dtype (${expectedBytes})`,
    )
  }

  if (dto.dtype === 'uint8') {
    return bytes
  }

  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  if (dto.dtype === 'uint32_le') {
    const out = new Uint32Array(elementCount)
    for (let i = 0; i < elementCount; i += 1) {
      out[i] = view.getUint32(i * 4, true)
    }
    return out
  }

  const out = new Float32Array(elementCount)
  for (let i = 0; i < elementCount; i += 1) {
    const value = view.getFloat32(i * 4, true)
    if (!Number.isFinite(value)) {
      throw new RangeError('El arreglo float32_le contiene valores no finitos')
    }
    out[i] = value
  }
  return out
}

/**
 * Extrae el corte axial k de un volumen 3D [i, j, k] en orden C y lo proyecta
 * al plano 2D [fila = j, columna = i] para visualización en Konva.
 */
export function extractAxialSliceUint8(
  volume: Uint8Array,
  shape: Shape3D,
  sliceIndex: number,
): Uint8Array {
  const [ni, nj, nk] = shape
  if (!Number.isInteger(sliceIndex) || sliceIndex < 0 || sliceIndex >= nk) {
    throw new RangeError(`Índice axial k=${sliceIndex} fuera de rango [0, ${nk - 1}]`)
  }
  if (volume.length !== ni * nj * nk) {
    throw new RangeError('La longitud del volumen no coincide con work_shape 3D')
  }

  const slice = new Uint8Array(nj * ni)
  for (let j = 0; j < nj; j += 1) {
    for (let i = 0; i < ni; i += 1) {
      const volumeOffset = (i * nj + j) * nk + sliceIndex
      slice[j * ni + i] = volume[volumeOffset] ?? 0
    }
  }
  return slice
}
