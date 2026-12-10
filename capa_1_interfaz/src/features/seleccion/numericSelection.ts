import type { ROI3DSelection, ROISelection } from '../../shared/types/contracts'

// Cota del cliente; Control conserva la autoridad de admision.
export const MAX_ROI_ELEMENTS = 16384

function validAxis(min: number, max: number, size: number, minimumLength: number): boolean {
  return (
    Number.isSafeInteger(min) &&
    Number.isSafeInteger(max) &&
    min >= 0 &&
    max <= size &&
    max - min >= minimumLength
  )
}

export function validExactRoi2D(roi: ROISelection, width: number, height: number): boolean {
  return (
    validAxis(roi.x_min, roi.x_max, width, 2) &&
    validAxis(roi.y_min, roi.y_max, height, 2) &&
    (roi.x_max - roi.x_min) * (roi.y_max - roi.y_min) <= MAX_ROI_ELEMENTS
  )
}

export function validExactRoi3D(
  roi: ROI3DSelection,
  width: number,
  height: number,
  depth: number,
): boolean {
  return (
    validAxis(roi.i_min, roi.i_max, width, 2) &&
    validAxis(roi.j_min, roi.j_max, height, 2) &&
    validAxis(roi.k_min, roi.k_max, depth, 1) &&
    (roi.i_max - roi.i_min) * (roi.j_max - roi.j_min) * (roi.k_max - roi.k_min) <= MAX_ROI_ELEMENTS
  )
}
