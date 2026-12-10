import type { ViewportTransform } from '../../shared/geometry/coordinates'

import type { Slice2DFrame, SliceOverlayOptions } from './types'
export function composeSliceRGBA(
  frame: Slice2DFrame,
  options: SliceOverlayOptions,
): Uint8ClampedArray {
  const pixelCount = frame.width * frame.height
  if (frame.grayscale.length !== pixelCount) {
    throw new RangeError('La longitud de grayscale no coincide con width * height')
  }

  const rgba = new Uint8ClampedArray(pixelCount * 4)
  const alpha = Math.max(0, Math.min(1, options.maskOpacity))
  const hasMask = options.showMask && frame.mask != null && frame.mask.length === pixelCount
  const hasBoundary =
    options.showBoundary && frame.boundaryMask != null && frame.boundaryMask.length === pixelCount

  for (let idx = 0; idx < pixelCount; idx += 1) {
    const base = frame.grayscale[idx] ?? 0
    let r = base
    let g = base
    let b = base

    if (hasMask && (frame.mask?.[idx] ?? 0) > 0) {
      // Superposición cian translúcida para la región segmentada
      r = Math.round(base * (1 - alpha) + 14 * alpha)
      g = Math.round(base * (1 - alpha) + 165 * alpha)
      b = Math.round(base * (1 - alpha) + 233 * alpha)
    }

    if (hasBoundary && (frame.boundaryMask?.[idx] ?? 0) > 0) {
      // Contorno nítido en amarillo/ámbar
      r = 250
      g = 204
      b = 21
    }

    const offset = idx * 4
    rgba[offset] = r
    rgba[offset + 1] = g
    rgba[offset + 2] = b
    rgba[offset + 3] = 255
  }

  return rgba
}

export function computeFitTransform(
  viewportWidth: number,
  viewportHeight: number,
  imageWidth: number,
  imageHeight: number,
  padding = 24,
): ViewportTransform {
  if (viewportWidth <= 0 || viewportHeight <= 0 || imageWidth <= 0 || imageHeight <= 0) {
    return { scale: 1, offsetX: 0, offsetY: 0 }
  }
  const usableWidth = Math.max(32, viewportWidth - padding * 2)
  const usableHeight = Math.max(32, viewportHeight - padding * 2)
  const scale = Math.min(usableWidth / imageWidth, usableHeight / imageHeight)
  const offsetX = (viewportWidth - imageWidth * scale) / 2
  const offsetY = (viewportHeight - imageHeight * scale) / 2
  return { scale, offsetX, offsetY }
}

/** Conserva el tamaño visual de las anotaciones al cambiar el zoom. */
export function computeAnnotationStyle(scale: number) {
  return {
    strokeWidth: 1.5 / scale,
    radius: 4 / scale,
  }
}
