import * as THREE from 'three'

import { decodeArrayDTO } from '../../shared/geometry/arrayDecoder'
import type { ArrayDTO } from '../../shared/types/contracts'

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

  private currentMesh: THREE.Mesh | null = null
  private animationFrameId: number | null = null
  private isDragging = false
  private lastPointer = { x: 0, y: 0 }
  private cameraRadius = 120
  private spherical = { theta: 0.7, phi: 1.1 }

  constructor(container: HTMLElement) {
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

    const axes = new THREE.AxesHelper(25)
    this.scene.add(axes)

    this.meshGroup = new THREE.Group()
    this.scene.add(this.meshGroup)

    this.bindInteraction()
    this.updateCameraPosition()
    this.startLoop()
  }

  setMesh(payload: MeshPayload | null): void {
    this.clearMesh()
    if (payload === null) {
      return
    }

    const geometry = buildMeshBufferGeometry(payload)
    if (geometry.boundingSphere !== null) {
      const center = geometry.boundingSphere.center
      geometry.translate(-center.x, -center.y, -center.z)
      this.cameraRadius = Math.max(25, geometry.boundingSphere.radius * 2.8)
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
    this.camera.updateProjectionMatrix()
    this.renderer.setSize(width, height)
  }

  destroy(): void {
    if (this.animationFrameId !== null) {
      cancelAnimationFrame(this.animationFrameId)
    }
    this.clearMesh()
    this.renderer.dispose()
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
    dom.addEventListener('mousedown', (evt) => {
      this.isDragging = true
      this.lastPointer = { x: evt.clientX, y: evt.clientY }
    })

    window.addEventListener('mousemove', (evt) => {
      if (!this.isDragging) {
        return
      }
      const dx = evt.clientX - this.lastPointer.x
      const dy = evt.clientY - this.lastPointer.y
      this.lastPointer = { x: evt.clientX, y: evt.clientY }
      this.spherical.theta -= dx * 0.01
      this.spherical.phi = Math.max(0.15, Math.min(Math.PI - 0.15, this.spherical.phi - dy * 0.01))
      this.updateCameraPosition()
    })

    window.addEventListener('mouseup', () => {
      this.isDragging = false
    })

    dom.addEventListener(
      'wheel',
      (evt) => {
        evt.preventDefault()
        const factor = evt.deltaY < 0 ? 0.9 : 1.12
        this.cameraRadius = Math.max(10, Math.min(2000, this.cameraRadius * factor))
        this.updateCameraPosition()
      },
      { passive: false },
    )
  }

  private startLoop(): void {
    const renderFrame = (): void => {
      this.renderer.render(this.scene, this.camera)
      this.animationFrameId = requestAnimationFrame(renderFrame)
    }
    renderFrame()
  }
}
