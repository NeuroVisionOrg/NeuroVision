import * as THREE from 'three'

import { decodeArrayDTO } from '../../shared/geometry/arrayDecoder'
import type { ArrayDTO } from '../../shared/types/contracts'

import {
  clampMeshCameraDistance,
  computeMeshCameraFrame,
  resizeMeshCameraDistance,
  type MeshCameraFrame,
} from './meshCamera'

export interface MeshPayload {
  vertices: ArrayDTO<'float32_le'>
  faces: ArrayDTO<'uint32_le'>
}

export function buildMeshBufferGeometry(payload: MeshPayload): THREE.BufferGeometry {
  const vertices = decodeArrayDTO(payload.vertices)
  const faces = decodeArrayDTO(payload.faces)

  if (vertices.length === 0 || vertices.length % 3 !== 0) {
    throw new RangeError('El arreglo de vértices debe contener tripletas (x, y, z)')
  }
  if (faces.length === 0 || faces.length % 3 !== 0) {
    throw new RangeError('El arreglo de caras debe contener índices triangulares')
  }

  const vertexCount = vertices.length / 3
  for (const idx of faces) {
    if (idx >= vertexCount) {
      throw new RangeError(`Índice de cara ${idx} fuera de rango [0, ${vertexCount - 1}]`)
    }
  }

  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(vertices, 3))
  geometry.setIndex(new THREE.BufferAttribute(faces, 1))
  geometry.computeVertexNormals()
  geometry.computeBoundingBox()
  geometry.computeBoundingSphere()
  return geometry
}

export class ThreeMeshViewer {
  private readonly container: HTMLElement
  private readonly scene: THREE.Scene
  private readonly camera: THREE.PerspectiveCamera
  private readonly renderer: THREE.WebGLRenderer
  private readonly meshGroup: THREE.Group
  private readonly axes: THREE.AxesHelper

  private readonly listeners = new AbortController()
  private destroyed = false
  private currentMesh: THREE.Mesh | null = null
  private animationFrameId: number | null = null
  private isDragging = false
  private lastPointer = { x: 0, y: 0 }
  private cameraRadius = 120
  private meshFrame: MeshCameraFrame | null = null
  private spherical = { theta: 0.7, phi: 1.1 }

  constructor(
    container: HTMLElement,
    private readonly onRenderFailure: () => void = () => {},
  ) {
    this.container = container
    const width = Math.max(320, container.clientWidth || 480)
    const height = Math.max(240, container.clientHeight || 360)

    this.scene = new THREE.Scene()
    this.scene.background = new THREE.Color(0x0b1120)

    this.camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 10000)
    this.renderer = new THREE.WebGLRenderer({ antialias: true })
    this.renderer.setSize(width, height)
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    container.innerHTML = ''
    container.appendChild(this.renderer.domElement)

    const ambient = new THREE.AmbientLight(0xffffff, 0.75)
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.1)
    keyLight.position.set(120, 180, 150)
    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.5)
    rimLight.position.set(-120, -90, -140)
    this.scene.add(ambient, keyLight, rimLight)

    this.axes = new THREE.AxesHelper(1)
    this.axes.visible = false
    this.scene.add(this.axes)

    this.meshGroup = new THREE.Group()
    this.scene.add(this.meshGroup)

    this.bindInteraction()
    this.renderer.domElement.addEventListener(
      'webglcontextlost',
      () => {
        if (!this.destroyed) this.onRenderFailure()
      },
      { signal: this.listeners.signal },
    )
    this.updateCameraPosition()
    this.startLoop()
  }

  setMesh(payload: MeshPayload | null): void {
    this.clearMesh()
    if (payload === null) {
      return
    }

    const geometry = buildMeshBufferGeometry(payload)
    try {
      const sphere = geometry.boundingSphere
      if (sphere === null) throw new RangeError('No se pudo calcular el limite de la malla')
      const frame = computeMeshCameraFrame(sphere.radius, this.camera.aspect, this.camera.fov)
      // Solo se centra una copia de visualizacion; no se escala ni se modifica el DTO.
      const center = sphere.center
      geometry.translate(-center.x, -center.y, -center.z)
      this.cameraRadius = frame.fitDistance
      this.applyCameraFrame(frame)
    } catch (error) {
      geometry.dispose()
      throw error
    }

    const material = new THREE.MeshStandardMaterial({
      color: 0x38bdf8,
      roughness: 0.35,
      metalness: 0.1,
      side: THREE.DoubleSide,
    })

    this.currentMesh = new THREE.Mesh(geometry, material)
    this.meshGroup.add(this.currentMesh)
    this.updateCameraPosition()
  }

  clearMesh(): void {
    this.meshFrame = null
    this.axes.visible = false
    if (this.currentMesh !== null) {
      this.meshGroup.remove(this.currentMesh)
      this.currentMesh.geometry.dispose()
      if (Array.isArray(this.currentMesh.material)) {
        for (const mat of this.currentMesh.material) {
          mat.dispose()
        }
      } else {
        this.currentMesh.material.dispose()
      }
      this.currentMesh = null
    }
  }

  resize(): void {
    const width = Math.max(320, this.container.clientWidth || 480)
    const height = Math.max(240, this.container.clientHeight || 360)
    this.camera.aspect = width / height
    if (this.meshFrame !== null) {
      const previous = this.meshFrame
      const next = computeMeshCameraFrame(previous.radius, this.camera.aspect, this.camera.fov)
      this.cameraRadius = resizeMeshCameraDistance(previous, next, this.cameraRadius)
      this.applyCameraFrame(next)
      this.updateCameraPosition()
    } else {
      this.camera.updateProjectionMatrix()
    }
    this.renderer.setSize(width, height)
  }

  destroy(): void {
    if (this.destroyed) return
    this.destroyed = true
    this.listeners.abort()
    if (this.animationFrameId !== null) {
      cancelAnimationFrame(this.animationFrameId)
      this.animationFrameId = null
    }
    try {
      this.clearMesh()
    } finally {
      try {
        this.axes.dispose()
      } finally {
        try {
          this.renderer.dispose()
        } finally {
          this.renderer.domElement.remove()
        }
      }
    }
  }

  private applyCameraFrame(frame: MeshCameraFrame): void {
    this.meshFrame = frame
    this.camera.near = frame.near
    this.camera.far = frame.far
    this.camera.updateProjectionMatrix()
    this.axes.scale.setScalar(frame.axesLength)
    this.axes.visible = true
  }

  private updateCameraPosition(): void {
    const sinPhi = Math.sin(this.spherical.phi)
    this.camera.position.set(
      this.cameraRadius * sinPhi * Math.sin(this.spherical.theta),
      this.cameraRadius * Math.cos(this.spherical.phi),
      this.cameraRadius * sinPhi * Math.cos(this.spherical.theta),
    )
    this.camera.lookAt(0, 0, 0)
  }

  private bindInteraction(): void {
    const dom = this.renderer.domElement
    const signal = this.listeners.signal
    dom.addEventListener(
      'mousedown',
      (evt) => {
        this.isDragging = true
        this.lastPointer = { x: evt.clientX, y: evt.clientY }
      },
      { signal },
    )
    window.addEventListener(
      'mousemove',
      (evt) => {
        if (!this.isDragging) return
        const dx = evt.clientX - this.lastPointer.x
        const dy = evt.clientY - this.lastPointer.y
        this.lastPointer = { x: evt.clientX, y: evt.clientY }
        this.spherical.theta -= dx * 0.01
        this.spherical.phi = Math.max(
          0.15,
          Math.min(Math.PI - 0.15, this.spherical.phi - dy * 0.01),
        )
        this.updateCameraPosition()
      },
      { signal },
    )
    window.addEventListener(
      'mouseup',
      () => {
        this.isDragging = false
      },
      { signal },
    )
    dom.addEventListener(
      'wheel',
      (evt) => {
        if (this.meshFrame === null || evt.deltaY === 0) return
        evt.preventDefault()
        const factor = evt.deltaY < 0 ? 0.9 : 1.12
        this.cameraRadius = clampMeshCameraDistance(this.meshFrame, this.cameraRadius * factor)
        this.updateCameraPosition()
      },
      { passive: false, signal },
    )
  }

  private startLoop(): void {
    const renderFrame = (): void => {
      this.animationFrameId = null
      if (this.destroyed) return
      try {
        this.renderer.render(this.scene, this.camera)
        if (!this.destroyed) this.animationFrameId = requestAnimationFrame(renderFrame)
      } catch {
        this.onRenderFailure()
      }
    }
    this.animationFrameId = requestAnimationFrame(renderFrame)
  }
}
