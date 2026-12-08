import Konva from 'konva'

import { toImagePixel, type ViewportTransform } from '../../shared/geometry/coordinates'

import { composeSliceRGBA, computeFitTransform } from './sliceRenderer'
import type {
  PointerPixelEvent,
  Slice2DFrame,
  SliceAnnotations,
  SliceOverlayOptions,
  ViewerPointerMode,
} from './types'

export interface KonvaSliceViewerCallbacks {
  onPixelDown?: (event: PointerPixelEvent) => void
  onPixelMove?: (event: PointerPixelEvent) => void
  onPixelUp?: (event: PointerPixelEvent) => void
  onZoomChange?: (scale: number) => void
}

const MIN_SCALE = 0.25
const MAX_SCALE = 20

export class KonvaSliceViewer {
  private readonly container: HTMLElement
  private readonly stage: Konva.Stage
  private readonly sceneGroup: Konva.Group
  private readonly imageLayer: Konva.Layer
  private readonly annotationLayer: Konva.Layer
  private readonly konvaImage: Konva.Image
  private readonly offscreenCanvas: HTMLCanvasElement
  private readonly callbacks: KonvaSliceViewerCallbacks

  private currentFrame: Slice2DFrame | null = null
  private overlayOptions: SliceOverlayOptions = {
    showMask: true,
    maskOpacity: 0.42,
    showBoundary: true,
  }
  private annotations: SliceAnnotations = {
    roi: null,
    draftRoi: null,
    seeds: [],
  }
  private pointerMode: ViewerPointerMode = 'pan'
  private transform: ViewportTransform = { scale: 1, offsetX: 0, offsetY: 0 }
  private isPanning = false
  private lastPanClient: { x: number; y: number } | null = null

  constructor(container: HTMLElement, callbacks: KonvaSliceViewerCallbacks = {}) {
    this.container = container
    this.callbacks = callbacks

    const width = Math.max(320, container.clientWidth || 640)
    const height = Math.max(240, container.clientHeight || 480)

    this.stage = new Konva.Stage({
      container: container as HTMLDivElement,
      width,
      height,
    })

    this.imageLayer = new Konva.Layer()
    this.annotationLayer = new Konva.Layer()
    this.sceneGroup = new Konva.Group()

    this.offscreenCanvas = document.createElement('canvas')
    this.konvaImage = new Konva.Image({
      image: this.offscreenCanvas,
      x: 0,
      y: 0,
    })

    this.sceneGroup.add(this.konvaImage)
    this.imageLayer.add(this.sceneGroup)
    this.stage.add(this.imageLayer)
    this.stage.add(this.annotationLayer)

    this.bindStageEvents()
  }

  setPointerMode(mode: ViewerPointerMode): void {
    this.pointerMode = mode
    this.container.style.cursor = mode === 'pan' ? 'grab' : 'crosshair'
  }

  setFrame(frame: Slice2DFrame | null, resetView = false): void {
    const previousSize =
      this.currentFrame === null ? null : `${this.currentFrame.width}x${this.currentFrame.height}`
    this.currentFrame = frame

    if (frame === null) {
      this.offscreenCanvas.width = 1
      this.offscreenCanvas.height = 1
      this.imageLayer.batchDraw()
      this.renderAnnotations()
      return
    }

    this.renderRaster()
    const nextSize = `${frame.width}x${frame.height}`
    if (resetView || previousSize !== nextSize) {
      this.fitToViewport()
    } else {
      this.applyTransform()
      this.renderAnnotations()
    }
  }

  setOverlayOptions(options: Partial<SliceOverlayOptions>): void {
    this.overlayOptions = { ...this.overlayOptions, ...options }
    if (this.currentFrame !== null) {
      this.renderRaster()
      this.imageLayer.batchDraw()
    }
  }

  setAnnotations(annotations: SliceAnnotations): void {
    this.annotations = annotations
    this.renderAnnotations()
  }

  fitToViewport(): void {
    if (this.currentFrame === null) {
      return
    }
    this.transform = computeFitTransform(
      this.stage.width(),
      this.stage.height(),
      this.currentFrame.width,
      this.currentFrame.height,
    )
    this.applyTransform()
    this.renderAnnotations()
    this.callbacks.onZoomChange?.(this.transform.scale)
  }

  zoomByFactor(factor: number): void {
    const center = { x: this.stage.width() / 2, y: this.stage.height() / 2 }
    this.zoomAtPoint(center.x, center.y, factor)
  }

  resize(): void {
    const width = Math.max(320, this.container.clientWidth || 640)
    const height = Math.max(240, this.container.clientHeight || 480)
    this.stage.size({ width, height })
    this.applyTransform()
    this.renderAnnotations()
  }

  destroy(): void {
    this.stage.destroy()
  }

  private renderRaster(): void {
    const frame = this.currentFrame
    if (frame === null) {
      return
    }
    this.offscreenCanvas.width = frame.width
    this.offscreenCanvas.height = frame.height
    const ctx = this.offscreenCanvas.getContext('2d')
    if (ctx === null) {
      return
    }
    ctx.imageSmoothingEnabled = false
    const rgba = composeSliceRGBA(frame, this.overlayOptions)
    const clampedCopy = new Uint8ClampedArray(rgba.length)
    clampedCopy.set(rgba)
    const imageData = new ImageData(clampedCopy, frame.width, frame.height)
    ctx.putImageData(imageData, 0, 0)
    this.konvaImage.image(this.offscreenCanvas)
    this.imageLayer.batchDraw()
  }

  private applyTransform(): void {
    this.sceneGroup.position({ x: this.transform.offsetX, y: this.transform.offsetY })
    this.sceneGroup.scale({ x: this.transform.scale, y: this.transform.scale })
    this.imageLayer.batchDraw()
  }

  private renderAnnotations(): void {
    this.annotationLayer.destroyChildren()
    if (this.currentFrame === null) {
      this.annotationLayer.batchDraw()
      return
    }

    const group = new Konva.Group({
      x: this.transform.offsetX,
      y: this.transform.offsetY,
      scaleX: this.transform.scale,
      scaleY: this.transform.scale,
    })

    const strokeWidth = Math.max(1 / this.transform.scale, 0.35)

    if (this.annotations.roi !== null) {
      const r = this.annotations.roi
      group.add(
        new Konva.Rect({
          x: r.x_min,
          y: r.y_min,
          width: r.x_max - r.x_min,
          height: r.y_max - r.y_min,
          stroke: '#38bdf8',
          strokeWidth,
          fill: 'rgba(56, 189, 248, 0.08)',
        }),
      )
    }

    if (this.annotations.draftRoi !== null) {
      const d = this.annotations.draftRoi
      group.add(
        new Konva.Rect({
          x: d.x_min,
          y: d.y_min,
          width: d.x_max - d.x_min,
          height: d.y_max - d.y_min,
          stroke: '#fbbf24',
          strokeWidth,
          dash: [4 / this.transform.scale, 3 / this.transform.scale],
          fill: 'rgba(251, 191, 36, 0.12)',
        }),
      )
    }

    const radius = Math.max(3 / this.transform.scale, 0.65)
    for (const seed of this.annotations.seeds) {
      const isFg = seed.label === 'foreground'
      group.add(
        new Konva.Circle({
          x: seed.x + 0.5,
          y: seed.y + 0.5,
          radius,
          fill: isFg ? '#22c55e' : '#ef4444',
          stroke: '#0f172a',
          strokeWidth: strokeWidth * 0.8,
        }),
      )
    }

    this.annotationLayer.add(group)
    this.annotationLayer.batchDraw()
  }

  private zoomAtPoint(stageX: number, stageY: number, factor: number): void {
    const nextScale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, this.transform.scale * factor))
    if (nextScale === this.transform.scale) {
      return
    }
    const worldX = (stageX - this.transform.offsetX) / this.transform.scale
    const worldY = (stageY - this.transform.offsetY) / this.transform.scale
    this.transform = {
      scale: nextScale,
      offsetX: stageX - worldX * nextScale,
      offsetY: stageY - worldY * nextScale,
    }
    this.applyTransform()
    this.renderAnnotations()
    this.callbacks.onZoomChange?.(this.transform.scale)
  }

  private resolvePointerPixel(): { x: number; y: number } | null {
    if (this.currentFrame === null) {
      return null
    }
    const pointer = this.stage.getPointerPosition()
    if (pointer === null) {
      return null
    }
    const pixel = toImagePixel(pointer, this.transform)
    if (
      pixel.x < 0 ||
      pixel.y < 0 ||
      pixel.x >= this.currentFrame.width ||
      pixel.y >= this.currentFrame.height
    ) {
      return null
    }
    return pixel
  }

  private bindStageEvents(): void {
    this.stage.on('wheel', (evt) => {
      evt.evt.preventDefault()
      if (this.currentFrame === null) {
        return
      }
      const pointer = this.stage.getPointerPosition()
      if (pointer === null) {
        return
      }
      const factor = evt.evt.deltaY < 0 ? 1.15 : 1 / 1.15
      this.zoomAtPoint(pointer.x, pointer.y, factor)
    })

    this.stage.on('mousedown', (evt) => {
      if (this.currentFrame === null) {
        return
      }
      const isMiddleClick = evt.evt.button === 1
      if (this.pointerMode === 'pan' || isMiddleClick) {
        this.isPanning = true
        this.lastPanClient = { x: evt.evt.clientX, y: evt.evt.clientY }
        this.container.style.cursor = 'grabbing'
        return
      }
      const pixel = this.resolvePointerPixel()
      if (pixel !== null) {
        this.callbacks.onPixelDown?.({ pixel, button: evt.evt.button })
      }
    })

    this.stage.on('mousemove', (evt) => {
      if (this.isPanning && this.lastPanClient !== null) {
        const dx = evt.evt.clientX - this.lastPanClient.x
        const dy = evt.evt.clientY - this.lastPanClient.y
        this.lastPanClient = { x: evt.evt.clientX, y: evt.evt.clientY }
        this.transform = {
          ...this.transform,
          offsetX: this.transform.offsetX + dx,
          offsetY: this.transform.offsetY + dy,
        }
        this.applyTransform()
        this.renderAnnotations()
        return
      }
      const pixel = this.resolvePointerPixel()
      if (pixel !== null) {
        this.callbacks.onPixelMove?.({ pixel, button: evt.evt.buttons })
      }
    })

    this.stage.on('mouseup', (evt) => {
      if (this.isPanning) {
        this.isPanning = false
        this.lastPanClient = null
        this.container.style.cursor = this.pointerMode === 'pan' ? 'grab' : 'crosshair'
        return
      }
      const pixel = this.resolvePointerPixel()
      if (pixel !== null) {
        this.callbacks.onPixelUp?.({ pixel, button: evt.evt.button })
      }
    })
  }
}
