import type { ArrayDTO, ROI3DSelection, ROISelection, Shape2D, Shape3D } from '../types/contracts'

import { decodeArrayDTO } from './arrayDecoder'

function requireBounds(min: number, max: number, size: number): void {
  if (![min, max, size].every(Number.isSafeInteger) || min < 0 || max <= min || max > size) {
    throw new RangeError('ROI fuera de la cuadricula de trabajo')
  }
}

function binaryMask(dto: ArrayDTO<'uint8'>, shape: readonly number[]): Uint8Array {
  if (
    dto.dtype !== 'uint8' ||
    dto.shape.length !== shape.length ||
    !shape.every((size, axis) => dto.shape[axis] === size)
  ) {
    throw new RangeError('Forma de mascara incompatible con ROI')
  }

  const decoded = decodeArrayDTO(dto)

  if (decoded.some((value) => value !== 0 && value !== 1)) {
    throw new RangeError('La mascara debe ser binaria')
  }

  return decoded
}

export function expandRoiMask2D(
  dto: ArrayDTO<'uint8'>,
  shape: Shape2D,
  roi: ROISelection,
): Uint8Array {
  const [height, width] = shape

  requireBounds(roi.x_min, roi.x_max, width)
  requireBounds(roi.y_min, roi.y_max, height)

  const rw = roi.x_max - roi.x_min
  const rh = roi.y_max - roi.y_min
  const mask = binaryMask(dto, [rh, rw])
  const output = new Uint8Array(height * width)

  for (let y = 0; y < rh; y += 1) {
    const offset = (y + roi.y_min) * width + roi.x_min
    output.set(mask.subarray(y * rw, (y + 1) * rw), offset)
  }

  return output
}

export function expandRoiMask3D(
  dto: ArrayDTO<'uint8'>,
  shape: Shape3D,
  roi: ROI3DSelection,
): Uint8Array {
  const [ni, nj, nk] = shape

  requireBounds(roi.i_min, roi.i_max, ni)
  requireBounds(roi.j_min, roi.j_max, nj)
  requireBounds(roi.k_min, roi.k_max, nk)

  const ri = roi.i_max - roi.i_min
  const rj = roi.j_max - roi.j_min
  const rk = roi.k_max - roi.k_min
  const mask = binaryMask(dto, [ri, rj, rk])
  const output = new Uint8Array(ni * nj * nk)

  for (let i = 0; i < ri; i += 1) {
    for (let j = 0; j < rj; j += 1) {
      const local = (i * rj + j) * rk
      const global = ((i + roi.i_min) * nj + j + roi.j_min) * nk + roi.k_min

      output.set(mask.subarray(local, local + rk), global)
    }
  }

  return output
}
