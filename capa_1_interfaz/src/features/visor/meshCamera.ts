export interface MeshCameraFrame {
  readonly radius: number
  readonly fitDistance: number
  readonly minDistance: number
  readonly maxDistance: number
  readonly near: number
  readonly far: number
  readonly axesLength: number
}

/** Ajusta la camara a una esfera centrada, sin modificar la escala de la malla. */
export function computeMeshCameraFrame(
  meshRadius: number,
  aspect: number,
  verticalFov: number,
): MeshCameraFrame {
  if (
    !Number.isFinite(meshRadius) ||
    meshRadius < 0 ||
    !Number.isFinite(aspect) ||
    aspect <= 0 ||
    !Number.isFinite(verticalFov) ||
    verticalFov <= 0 ||
    verticalFov >= 180
  ) {
    throw new RangeError('Parametros de encuadre invalidos')
  }

  // Piso numerico para esferas degeneradas, no una escala de los vertices.
  const radius = Math.max(meshRadius, 1e-6)
  const verticalHalf = (verticalFov * Math.PI) / 360
  const horizontalHalf = Math.atan(Math.tan(verticalHalf) * aspect)
  const halfAngle = Math.min(verticalHalf, horizontalHalf)
  // La esfera cabe en ambos campos visuales con un margen del 15 %.
  const fitDistance = (1.15 * radius) / Math.sin(halfAngle)
  const minDistance = 1.1 * radius
  const maxDistance = 8 * fitDistance
  const near = 0.01 * radius
  const far = maxDistance + 2 * radius
  if (!Number.isFinite(far)) throw new RangeError('Encuadre fuera de rango')

  return {
    radius,
    fitDistance,
    minDistance,
    maxDistance,
    near,
    far,
    axesLength: 1.15 * radius,
  }
}

export function clampMeshCameraDistance(frame: MeshCameraFrame, distance: number): number {
  return Math.max(frame.minDistance, Math.min(frame.maxDistance, distance))
}

/** Conserva el zoom relativo al encuadre al cambiar la proporcion del visor. */
export function resizeMeshCameraDistance(
  previous: MeshCameraFrame,
  next: MeshCameraFrame,
  distance: number,
): number {
  return clampMeshCameraDistance(next, (distance / previous.fitDistance) * next.fitDistance)
}
