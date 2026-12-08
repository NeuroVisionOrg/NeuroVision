import type { MeshDTO } from '../../shared/types/contracts'

import type { MeshPayload } from './ThreeMeshViewer'

export interface MeshViewerPort {
  setMesh(payload: MeshPayload | null): void
  resize(): void
  destroy(): void
}

export interface MeshPresentationStatus {
  readonly backend: string
  readonly client: string
  readonly clientFailed: boolean
}

function backendStatus(mesh: MeshDTO | null): string {
  if (mesh === null) return 'Malla del backend: sin ejecución seleccionada.'
  const messages = {
    OK: 'superficie disponible',
    PARTIAL: 'superficie parcial; la región toca el límite de la ROI',
    UNAVAILABLE: 'superficie no disponible',
    FAILED: 'falló la generación de la superficie',
    NOT_RUN: 'extracción no ejecutada',
    NOT_APPLICABLE: 'no aplica en 2D',
  }
  const reason = typeof mesh.reason === 'string' ? ` · ${mesh.reason}` : ''
  return `Malla del backend: ${mesh.status} · ${messages[mesh.status]}${reason}.`
}

/** El visor no modifica ni invalida la máscara, el snapshot o el diagnóstico. */
export class MeshPresentation {
  private viewer: MeshViewerPort | null = null
  private generation = 0
  private status: MeshPresentationStatus = {
    backend: backendStatus(null),
    client: 'Visor 3D: sin superficie seleccionada.',
    clientFailed: false,
  }

  constructor(
    private readonly factory: (onFailure: () => void) => MeshViewerPort,
    private readonly onStatus: (status: MeshPresentationStatus) => void,
  ) {}

  getStatus(): MeshPresentationStatus {
    return this.status
  }

  private publish(status: MeshPresentationStatus): void {
    this.status = status
    this.onStatus(status)
  }

  private releaseViewer(): void {
    const viewer = this.viewer
    this.viewer = null
    this.generation += 1
    try {
      viewer?.destroy()
    } catch {
      // Incluso un fallo de limpieza queda confinado al visor opcional.
    }
  }

  private fail(): void {
    this.releaseViewer()
    this.publish({
      ...this.status,
      client:
        'Visor 3D: WebGL/renderizado no disponible. Se conservan los resultados válidos y su diagnóstico.',
      clientFailed: true,
    })
  }

  show(mesh: MeshDTO | null): void {
    this.publish({
      backend: backendStatus(mesh),
      client: 'Visor 3D: sin superficie para mostrar.',
      clientFailed: false,
    })
    try {
      if (mesh === null || (mesh.status !== 'OK' && mesh.status !== 'PARTIAL')) {
        this.viewer?.setMesh(null)
        return
      }
      if (this.viewer === null) {
        const generation = ++this.generation
        const viewer = this.factory(() => {
          if (generation === this.generation) this.fail()
        })
        // Una fábrica también puede notificar un fallo durante la construcción.
        if (generation !== this.generation) {
          try {
            viewer.destroy()
          } catch {
            /* visor ya fallido */
          }
          return
        }
        this.viewer = viewer
      }
      const generation = this.generation
      this.viewer.setMesh({ vertices: mesh.vertices, faces: mesh.faces })
      if (generation !== this.generation) return
      this.viewer.resize()
      if (generation !== this.generation) return
      this.publish({ ...this.status, client: 'Visor 3D: superficie cargada.' })
    } catch {
      this.fail()
    }
  }

  resize(): void {
    try {
      this.viewer?.resize()
    } catch {
      this.fail()
    }
  }
}
