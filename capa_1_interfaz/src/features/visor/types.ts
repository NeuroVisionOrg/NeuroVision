import type { ROISelection, Seed } from '../../shared/types/contracts'

export type ViewerPointerMode = 'pan' | 'roi' | 'seed_fg' | 'seed_bg'

export interface ImagePixel {
  readonly x: number
  readonly y: number
}

export interface Slice2DFrame {
  width: number
  height: number
  grayscale: Uint8Array
  mask?: Uint8Array | null
  boundaryMask?: Uint8Array | null
}

export interface SliceOverlayOptions {
  showMask: boolean
  maskOpacity: number
  showBoundary: boolean
}

export interface SliceAnnotations {
  roi: ROISelection | null
  draftRoi: ROISelection | null
  seeds: readonly Seed[]
}

export interface PointerPixelEvent {
  pixel: ImagePixel
  button: number
}
