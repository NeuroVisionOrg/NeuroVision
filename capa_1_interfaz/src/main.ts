import { ComparisonStore } from './features/comparacion/comparisonStore'
import {
  DEFAULT_EXECUTION_PARAMETERS,
  ExecutionSequenceGuard,
  buildSegmentRequest2D,
  buildSegmentRequest3D,
  interpretRunOutcome,
  validateExecutionParameters,
  type ExecutionParameters,
} from './features/ejecucion/executionController'
import { RoiStore, projectRoi3DToAxialSlice } from './features/roi/roiManager'
import { SeedStore, projectSeeds3DToSlice, validateSeedSet } from './features/semillas/seedManager'
import { KonvaSliceViewer } from './features/visor/KonvaSliceViewer'
import { ThreeMeshViewer } from './features/visor/ThreeMeshViewer'
import type { ViewerPointerMode } from './features/visor/types'
import {
  NeuroVisionApiError,
  NeuroVisionClient,
  isReconstructed2D,
  isReconstructed3D,
  toRunSnapshot,
} from './shared/api/neurovisionApi'
import { decodeArrayDTO, extractAxialSliceUint8 } from './shared/geometry/arrayDecoder'
import { expandRoiMask2D, expandRoiMask3D } from './shared/geometry/roiMaskProjection'
import type { InputMode, PreviewDTO, RunResultDTO, Shape3D } from './shared/types/contracts'
import './styles/base.css'

interface LoadedStudy {
  file: File
  mode: InputMode
  preview: PreviewDTO
  width: number
  height: number
  depth: number
  viewVolumeOrPlane: Uint8Array
  activeSliceK: number
  maskVolumeOrPlane: Uint8Array | null
  boundaryPlane2D: Uint8Array | null
}

function mustGetElement<T extends HTMLElement>(root: ParentNode, selector: string): T {
  const el = root.querySelector<T>(selector)
  if (el === null) {
    throw new Error(`Elemento requerido no encontrado: ${selector}`)
  }
  return el
}

function bootstrapApp(): void {
  const appRoot = mustGetElement<HTMLDivElement>(document, '#app')
  appRoot.innerHTML = `
    <div class="nv-shell">
      <header class="nv-topbar">
        <div class="nv-brand">
          <h1>NeuroVision · Caminata Aleatoria con SOR</h1>
          <span id="nv-health-badge" class="nv-badge">Verificando API...</span>
        </div>
        <div class="nv-toolbar-controls">
          <label class="nv-field">
            <span>Modalidad</span>
            <select id="nv-mode-select">
              <option value="2d">2D (PNG / JPEG)</option>
              <option value="3d">3D (NIfTI .nii / .nii.gz)</option>
            </select>
          </label>
          <label class="nv-btn" for="nv-image-input">Cargar imagen / volumen</label>
          <input id="nv-image-input" type="file" accept=".png,.jpg,.jpeg,.nii,.nii.gz" hidden />
        </div>
      </header>

      <main class="nv-main">
        <aside class="nv-sidebar">
          <section class="nv-card">
            <h2>1. Selección Interactivo (ROI y Semillas)</h2>
            <div class="nv-tool-grid">
              <button type="button" class="nv-btn active" data-tool="pan">Mover / Zoom</button>
              <button type="button" class="nv-btn" data-tool="roi">Dibujar ROI</button>
              <button type="button" class="nv-btn" data-tool="seed_fg">Semilla Primer Plano</button>
              <button type="button" class="nv-btn" data-tool="seed_bg">Semilla Fondo</button>
            </div>
            <div class="nv-row" style="margin-top: 0.55rem;">
              <button type="button" id="nv-fit-btn" class="nv-btn">Ajustar vista</button>
              <button type="button" id="nv-undo-seed-btn" class="nv-btn">Deshacer semilla</button>
              <button type="button" id="nv-clear-sel-btn" class="nv-btn">Limpiar todo</button>
            </div>
            <p id="nv-selection-summary" class="nv-muted" style="margin: 0.55rem 0 0;">
              Cargue una imagen para definir la ROI y marcar semillas.
            </p>
          </section>

          <section id="nv-3d-controls" class="nv-card" hidden>
            <h2>2. Navegación Axial 3D</h2>
            <label class="nv-field">
              <span>Corte axial k: <strong id="nv-slice-label">0 / 0</strong></span>
              <input id="nv-slice-slider" type="range" min="0" max="0" value="0" />
            </label>
            <div class="nv-form-grid" style="margin-top: 0.55rem;">
              <label class="nv-field">
                <span>k_min (ROI)</span>
                <input id="nv-kmin-input" type="number" min="0" value="0" />
              </label>
              <label class="nv-field">
                <span>k_max (ROI)</span>
                <input id="nv-kmax-input" type="number" min="1" value="1" />
              </label>
            </div>
          </section>

          <section class="nv-card">
            <h2>3. Modelo y Método Numérico (SOR)</h2>
            <div class="nv-form-grid">
              <label class="nv-field">
                <span>Contraste β (no negativo)</span>
                <input id="nv-beta-input" type="number" step="5" value="${DEFAULT_EXECUTION_PARAMETERS.beta}" />
              </label>
              <label class="nv-field">
                <span>Umbral (0, 1)</span>
                <input id="nv-threshold-input" type="number" step="0.05" value="${DEFAULT_EXECUTION_PARAMETERS.threshold}" />
              </label>
              <label class="nv-field">
                <span>Relajación ω ∈ (0, 2)</span>
                <input id="nv-omega-input" type="number" step="0.05" value="${DEFAULT_EXECUTION_PARAMETERS.omega}" />
              </label>
              <label class="nv-field">
                <span>Max. iteraciones</span>
                <input id="nv-maxiter-input" type="number" step="50" value="${DEFAULT_EXECUTION_PARAMETERS.maxIterations}" />
              </label>
              <label class="nv-field">
                <span>rtol</span>
                <input id="nv-rtol-input" type="number" step="1e-7" value="${DEFAULT_EXECUTION_PARAMETERS.rtol}" />
              </label>
              <label class="nv-field">
                <span>atol</span>
                <input id="nv-atol-input" type="number" step="1e-11" value="${DEFAULT_EXECUTION_PARAMETERS.atol}" />
              </label>
            </div>
            <div style="margin-top: 0.7rem;">
              <button type="button" id="nv-run-btn" class="nv-btn primary" disabled>
                Ejecutar segmentación SOR
              </button>
            </div>
          </section>

          <section class="nv-card">
            <h2>4. Capas Visuales</h2>
            <div class="nv-row">
              <label class="nv-muted">
                <input id="nv-show-mask" type="checkbox" checked /> Máscara
              </label>
              <label class="nv-muted">
                <input id="nv-show-boundary" type="checkbox" checked /> Contorno
              </label>
            </div>
            <label class="nv-field" style="margin-top: 0.45rem;">
              <span>Opacidad de máscara</span>
              <input id="nv-mask-opacity" type="range" min="0.1" max="0.9" step="0.05" value="0.42" />
            </label>
          </section>
        </aside>

        <section class="nv-workspace">
          <div id="nv-status-banner" class="nv-banner">
            Listo. Seleccione una imagen 2D o volumen 3D para comenzar.
          </div>

          <div id="nv-viewports-grid" class="nv-viewports">
            <div class="nv-stage-box">
              <div class="nv-stage-header">
                <span id="nv-2d-title">Visor 2D / Corte Axial (Konva)</span>
                <span id="nv-zoom-label">Zoom: 100%</span>
              </div>
              <div id="nv-konva-container" class="nv-stage-canvas"></div>
            </div>

            <div id="nv-3d-box" class="nv-stage-box" hidden>
              <div class="nv-stage-header">
                <span>Reconstrucción Volumétrica 3D · Marco RAS+ (mm)</span>
                <span>Arrastrar: rotar · Rueda: zoom</span>
              </div>
              <div id="nv-three-container" class="nv-stage-canvas"></div>
            </div>
          </div>

          <div class="nv-results-grid">
            <div class="nv-card">
              <h2>Comparación de Ejecuciones SOR en Sesión</h2>
              <p id="nv-system-parity-note" class="nv-muted">
                Ejecute el solver con distintos valores de ω para comparar barridos y residual final.
              </p>
              <div class="nv-table-wrap">
                <table class="nv-table">
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>ω</th>
                      <th>Estado</th>
                      <th>Barridos</th>
                      <th>Residual final</th>
                      <th>Tiempo (ms)</th>
                      <th>system_id</th>
                    </tr>
                  </thead>
                  <tbody id="nv-runs-tbody">
                    <tr><td colspan="7" class="nv-muted">Aún no hay ejecuciones registradas.</td></tr>
                  </tbody>
                </table>
              </div>
              <div class="nv-row" style="margin-top: 0.65rem;">
                <button type="button" id="nv-export-csv-btn" class="nv-btn" disabled>
                  Exportar CSV numérico
                </button>
                <button type="button" id="nv-export-png-btn" class="nv-btn" disabled>
                  Exportar PNG segmentado
                </button>
                <label class="nv-btn" for="nv-ref-input">Evaluar con referencia</label>
                <input id="nv-ref-input" type="file" accept=".png,.jpg,.jpeg,.nii,.nii.gz" hidden />
              </div>
              <p id="nv-metrics-output" class="nv-muted" style="margin-top: 0.45rem;"></p>
            </div>

            <div class="nv-card">
              <h2>Curva de Convergencia Residual</h2>
              <div id="nv-graph-container" class="nv-muted">
                La gráfica de residuales generada por el backend aparecerá aquí tras ejecutar SOR.
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  `

  const client = new NeuroVisionClient('/api/v1')
  const roiStore = new RoiStore()
  const seedStore = new SeedStore()
  const comparisonStore = new ComparisonStore()
  const executionGuard = new ExecutionSequenceGuard()

  const healthBadge = mustGetElement<HTMLSpanElement>(appRoot, '#nv-health-badge')
  const modeSelect = mustGetElement<HTMLSelectElement>(appRoot, '#nv-mode-select')
  const imageInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-image-input')
  const statusBanner = mustGetElement<HTMLDivElement>(appRoot, '#nv-status-banner')
  const selectionSummary = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-selection-summary')
  const runBtn = mustGetElement<HTMLButtonElement>(appRoot, '#nv-run-btn')
  const controls3dBox = mustGetElement<HTMLElement>(appRoot, '#nv-3d-controls')
  const sliceSlider = mustGetElement<HTMLInputElement>(appRoot, '#nv-slice-slider')
  const sliceLabel = mustGetElement<HTMLElement>(appRoot, '#nv-slice-label')
  const kMinInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-kmin-input')
  const kMaxInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-kmax-input')
  const viewportsGrid = mustGetElement<HTMLDivElement>(appRoot, '#nv-viewports-grid')
  const box3d = mustGetElement<HTMLDivElement>(appRoot, '#nv-3d-box')
  const zoomLabel = mustGetElement<HTMLSpanElement>(appRoot, '#nv-zoom-label')
  const runsTbody = mustGetElement<HTMLTableSectionElement>(appRoot, '#nv-runs-tbody')
  const parityNote = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-system-parity-note')
  const graphContainer = mustGetElement<HTMLDivElement>(appRoot, '#nv-graph-container')
  const exportCsvBtn = mustGetElement<HTMLButtonElement>(appRoot, '#nv-export-csv-btn')
  const exportPngBtn = mustGetElement<HTMLButtonElement>(appRoot, '#nv-export-png-btn')
  const refInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-ref-input')
  const metricsOutput = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-metrics-output')

  let study: LoadedStudy | null = null
  let pointerMode: ViewerPointerMode = 'pan'
  let isBusy = false

  function setBanner(
    message: string,
    tone: 'neutral' | 'success' | 'warning' | 'error' = 'neutral',
  ): void {
    statusBanner.textContent = message
    statusBanner.className = tone === 'neutral' ? 'nv-banner' : `nv-banner ${tone}`
  }

  function readExecutionParameters(): ExecutionParameters {
    return {
      beta: Number(mustGetElement<HTMLInputElement>(appRoot, '#nv-beta-input').value),
      threshold: Number(mustGetElement<HTMLInputElement>(appRoot, '#nv-threshold-input').value),
      omega: Number(mustGetElement<HTMLInputElement>(appRoot, '#nv-omega-input').value),
      maxIterations: Number(mustGetElement<HTMLInputElement>(appRoot, '#nv-maxiter-input').value),
      rtol: Number(mustGetElement<HTMLInputElement>(appRoot, '#nv-rtol-input').value),
      atol: Number(mustGetElement<HTMLInputElement>(appRoot, '#nv-atol-input').value),
    }
  }

  function syncAnnotationsAndSummary(): void {
    if (study === null) {
      viewer2d.setAnnotations({ roi: null, draftRoi: null, seeds: [] })
      selectionSummary.textContent = 'Cargue una imagen para definir la ROI y marcar semillas.'
      runBtn.disabled = true
      return
    }

    if (study.mode === '2d') {
      const roi = roiStore.getRoi2D()
      const seeds = seedStore.getSeeds2D()
      const seedStatus = validateSeedSet(seeds)
      viewer2d.setAnnotations({
        roi,
        draftRoi: roiStore.getDraftRoi(),
        seeds,
      })

      const roiText =
        roi === null
          ? 'ROI: sin definir'
          : `ROI: [${roi.x_min}, ${roi.x_max}) × [${roi.y_min}, ${roi.y_max})`
      selectionSummary.textContent = `${roiText} · ${seedStatus.message}`
      runBtn.disabled = isBusy || roi === null || !seedStatus.isValid
      return
    }

    const roi3d = roiStore.getRoi3D()
    const seeds3d = seedStore.getSeeds3D()
    const seedStatus = validateSeedSet(seeds3d)
    const visibleRoi = roi3d === null ? null : projectRoi3DToAxialSlice(roi3d, study.activeSliceK)
    const visibleSeeds = projectSeeds3DToSlice(seeds3d, study.activeSliceK)

    viewer2d.setAnnotations({
      roi: visibleRoi,
      draftRoi: roiStore.getDraftRoi(),
      seeds: visibleSeeds,
    })

    const roiText =
      roi3d === null
        ? 'ROI 3D: sin definir'
        : `ROI 3D: i[${roi3d.i_min},${roi3d.i_max}) j[${roi3d.j_min},${roi3d.j_max}) k[${roi3d.k_min},${roi3d.k_max})`
    selectionSummary.textContent = `${roiText} · ${seedStatus.message}`
    runBtn.disabled = isBusy || roi3d === null || !seedStatus.isValid
  }

  function refreshViewerFrame(resetView = false): void {
    if (study === null) {
      viewer2d.setFrame(null, true)
      return
    }

    if (study.mode === '2d') {
      viewer2d.setFrame(
        {
          width: study.width,
          height: study.height,
          grayscale: study.viewVolumeOrPlane,
          mask: study.maskVolumeOrPlane,
          boundaryMask: study.boundaryPlane2D,
        },
        resetView,
      )
      return
    }

    const shape3d: Shape3D = [study.width, study.height, study.depth]
    const grayscaleSlice = extractAxialSliceUint8(
      study.viewVolumeOrPlane,
      shape3d,
      study.activeSliceK,
    )
    const maskSlice =
      study.maskVolumeOrPlane === null
        ? null
        : extractAxialSliceUint8(study.maskVolumeOrPlane, shape3d, study.activeSliceK)

    viewer2d.setFrame(
      {
        width: study.width,
        height: study.height,
        grayscale: grayscaleSlice,
        mask: maskSlice,
        boundaryMask: null,
      },
      resetView,
    )
    sliceLabel.textContent = `${study.activeSliceK} / ${study.depth - 1}`
  }

  const viewer2d = new KonvaSliceViewer(mustGetElement(appRoot, '#nv-konva-container'), {
    onZoomChange: (scale) => {
      zoomLabel.textContent = `Zoom: ${Math.round(scale * 100)}%`
    },
    onPixelDown: ({ pixel }) => {
      if (study === null || isBusy) {
        return
      }
      if (pointerMode === 'roi') {
        roiStore.startDrag(pixel)
        syncAnnotationsAndSummary()
        return
      }
      if (pointerMode === 'seed_fg' || pointerMode === 'seed_bg') {
        const label = pointerMode === 'seed_fg' ? 'foreground' : 'background'
        const res =
          study.mode === '2d'
            ? seedStore.addSeed2D(pixel.x, pixel.y, label, roiStore.getRoi2D())
            : seedStore.addSeed3D(pixel.x, pixel.y, study.activeSliceK, label, roiStore.getRoi3D())
        if (!res.accepted) {
          setBanner(
            res.reason === 'NO_ROI'
              ? 'Dibuje primero una ROI antes de marcar semillas.'
              : 'La semilla debe colocarse estrictamente dentro de la ROI activa.',
            'warning',
          )
        }
        syncAnnotationsAndSummary()
      }
    },
    onPixelMove: ({ pixel }) => {
      if (study === null || pointerMode !== 'roi') {
        return
      }
      roiStore.updateDrag(pixel, study.width, study.height)
      syncAnnotationsAndSummary()
    },
    onPixelUp: ({ pixel }) => {
      if (study === null || pointerMode !== 'roi') {
        return
      }
      if (study.mode === '2d') {
        const nextRoi = roiStore.commitDrag2D(pixel, study.width, study.height)
        seedStore.pruneToRoi2D(nextRoi)
      } else {
        const kMin = Number(kMinInput.value)
        const kMax = Number(kMaxInput.value)
        const nextRoi3d = roiStore.commitDrag3D(
          pixel,
          study.width,
          study.height,
          kMin,
          kMax,
          study.depth,
        )
        if (nextRoi3d !== null) {
          kMinInput.value = String(nextRoi3d.k_min)
          kMaxInput.value = String(nextRoi3d.k_max)
        }
        seedStore.pruneToRoi3D(nextRoi3d)
      }
      syncAnnotationsAndSummary()
    },
  })

  const viewer3d = new ThreeMeshViewer(mustGetElement(appRoot, '#nv-three-container'))

  function renderComparisonTable(): void {
    const entries = comparisonStore.getEntries()
    const selected = comparisonStore.getSelectedEntry()
    exportCsvBtn.disabled = selected === null
    exportPngBtn.disabled = selected === null

    if (entries.length === 0) {
      runsTbody.innerHTML =
        '<tr><td colspan="7" class="nv-muted">Aún no hay ejecuciones registradas.</td></tr>'
      parityNote.textContent =
        'Ejecute el solver con distintos valores de ω para comparar barridos y residual final.'
      return
    }

    parityNote.textContent = comparisonStore.hasConsistentSystemId()
      ? 'Todos los ensayos comparten exactamente el mismo system_id (comparación pura de ω sobre el mismo Ax = b).'
      : 'Aviso: hay ejecuciones con distinto system_id (cambiaron imagen, ROI, semillas o β).'

    runsTbody.innerHTML = entries
      .map((entry) => {
        const isSelected = selected?.runId === entry.runId
        const residualText =
          entry.finalResidual !== null ? entry.finalResidual.toExponential(2) : 'N/A'
        return `
          <tr data-run-id="${entry.runId}" class="${isSelected ? 'selected' : ''}" style="cursor: pointer;">
            <td>${entry.index}</td>
            <td>${entry.omega}</td>
            <td>${entry.status}</td>
            <td>${entry.sweeps}</td>
            <td>${residualText}</td>
            <td>${(entry.elapsedSeconds * 1000).toFixed(1)}</td>
            <td>${entry.systemId.slice(0, 10)}…</td>
          </tr>
        `
      })
      .join('')
  }

  function applyResultVisuals(result: RunResultDTO): void {
    const outcome = interpretRunOutcome(result)
    setBanner(`${outcome.headline}. ${outcome.details}`, outcome.severity)

    if (result.graph.status === 'OK') {
      graphContainer.innerHTML = `<img class="nv-graph-img" src="data:image/png;base64,${result.graph.png_base64}" alt="Convergencia residual SOR" />`
    } else {
      const detail =
        'reason' in result.graph && typeof result.graph.reason === 'string'
          ? result.graph.reason
          : result.graph.status
      graphContainer.textContent = `Gráfica no disponible (${detail}).`
    }

    if (study === null) {
      return
    }

    if (!outcome.canRenderSegmentation) {
      study.maskVolumeOrPlane = null
      study.boundaryPlane2D = null
      viewer3d.setMesh(null)
      refreshViewerFrame(false)
      return
    }

    const snapshot = toRunSnapshot(result)
    if (isReconstructed2D(snapshot)) {
      study.maskVolumeOrPlane = expandRoiMask2D(
        snapshot.reconstruction.mask,
        snapshot.geometry.work_shape,
        snapshot.roi,
      )
      study.boundaryPlane2D = expandRoiMask2D(
        snapshot.reconstruction.boundary_mask,
        snapshot.geometry.work_shape,
        snapshot.roi,
      )
      viewer3d.setMesh(null)
      refreshViewerFrame(false)
      return
    }

    if (isReconstructed3D(snapshot)) {
      study.maskVolumeOrPlane = expandRoiMask3D(
        snapshot.reconstruction.mask,
        snapshot.geometry.work_shape,
        snapshot.roi,
      )
      study.boundaryPlane2D = null
      refreshViewerFrame(false)
      if (result.mesh.status === 'OK' || result.mesh.status === 'PARTIAL') {
        viewer3d.setMesh({
          vertices: result.mesh.vertices,
          faces: result.mesh.faces,
        })
        viewer3d.resize()
        if (result.mesh.status === 'PARTIAL') {
          setBanner(
            `${outcome.headline}. Superficie parcial: la region toca el limite de la ROI.`,
            'warning',
          )
        }
      } else {
        viewer3d.setMesh(null)
      }
    }
  }

  // Verificar estado del backend al iniciar
  void client
    .checkHealth()
    .then((health) => {
      healthBadge.textContent = `API ${health.status}`
      healthBadge.className = 'nv-badge ok'
    })
    .catch(() => {
      healthBadge.textContent = 'API sin conexión'
      healthBadge.className = 'nv-badge err'
    })

  // Herramientas de puntero
  appRoot.querySelectorAll<HTMLButtonElement>('[data-tool]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const nextTool = btn.dataset.tool as ViewerPointerMode
      pointerMode = nextTool
      viewer2d.setPointerMode(nextTool)
      appRoot
        .querySelectorAll<HTMLButtonElement>('[data-tool]')
        .forEach((b) => b.classList.toggle('active', b === btn))
    })
  })

  mustGetElement<HTMLButtonElement>(appRoot, '#nv-fit-btn').addEventListener('click', () => {
    viewer2d.fitToViewport()
  })

  mustGetElement<HTMLButtonElement>(appRoot, '#nv-undo-seed-btn').addEventListener('click', () => {
    if (study === null) {
      return
    }
    if (study.mode === '2d') {
      seedStore.undoLast2D()
    } else {
      seedStore.undoLast3D()
    }
    syncAnnotationsAndSummary()
  })

  mustGetElement<HTMLButtonElement>(appRoot, '#nv-clear-sel-btn').addEventListener('click', () => {
    roiStore.clear()
    seedStore.clearAll()
    if (study !== null) {
      study.maskVolumeOrPlane = null
      study.boundaryPlane2D = null
      viewer3d.setMesh(null)
      refreshViewerFrame(false)
    }
    syncAnnotationsAndSummary()
  })

  // Controles de capas visuales (máscara, contorno y opacidad)
  const showMaskInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-show-mask')
  const showBoundaryInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-show-boundary')
  const maskOpacityInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-mask-opacity')

  const syncOverlayControls = (): void => {
    viewer2d.setOverlayOptions({
      showMask: showMaskInput.checked,
      showBoundary: showBoundaryInput.checked,
      maskOpacity: Number(maskOpacityInput.value),
    })
  }
  showMaskInput.addEventListener('change', syncOverlayControls)
  showBoundaryInput.addEventListener('change', syncOverlayControls)
  maskOpacityInput.addEventListener('input', syncOverlayControls)

  // Carga de archivo y previsualización en capa_2_control
  imageInput.addEventListener('change', () => {
    const file = imageInput.files?.[0]
    if (file === undefined) {
      return
    }
    const mode: InputMode =
      file.name.toLowerCase().endsWith('.nii') || file.name.toLowerCase().endsWith('.nii.gz')
        ? '3d'
        : (modeSelect.value as InputMode)
    modeSelect.value = mode

    const { token, signal } = executionGuard.begin()
    isBusy = true
    study = null
    roiStore.clear()
    seedStore.clearAll()
    comparisonStore.clear()
    renderComparisonTable()
    viewer3d.setMesh(null)
    refreshViewerFrame(true)
    syncAnnotationsAndSummary()
    graphContainer.textContent = 'Grafica no disponible.'
    metricsOutput.textContent = 'Dice / IoU: no disponibles.'

    setBanner(`Cargando y normalizando ${file.name} (${mode.toUpperCase()})...`)
    void client
      .previewInput(file, mode, signal)
      .then((preview) => {
        if (!executionGuard.isLatest(token)) {
          return
        }
        if (preview.geometry.mode !== mode) {
          throw new Error('Modalidad de previsualizacion incompatible')
        }
        roiStore.clear()
        seedStore.clearAll()
        comparisonStore.clear()
        renderComparisonTable()
        viewer3d.setMesh(null)

        const decodedView = decodeArrayDTO(preview.view)
        if (preview.geometry.mode === '2d') {
          const [height, width] = preview.view.shape
          study = {
            file,
            mode: '2d',
            preview,
            width: width ?? 1,
            height: height ?? 1,
            depth: 1,
            viewVolumeOrPlane: decodedView,
            activeSliceK: 0,
            maskVolumeOrPlane: null,
            boundaryPlane2D: null,
          }
          controls3dBox.hidden = true
          box3d.hidden = true
          viewportsGrid.classList.remove('dual')
        } else {
          const [ni, nj, nk] = preview.geometry.work_shape
          const initialK = Math.floor(nk / 2)
          study = {
            file,
            mode: '3d',
            preview,
            width: ni,
            height: nj,
            depth: nk,
            viewVolumeOrPlane: decodedView,
            activeSliceK: initialK,
            maskVolumeOrPlane: null,
            boundaryPlane2D: null,
          }
          controls3dBox.hidden = false
          box3d.hidden = false
          viewportsGrid.classList.add('dual')
          sliceSlider.max = String(Math.max(0, nk - 1))
          sliceSlider.value = String(initialK)
          kMinInput.max = String(Math.max(0, nk - 1))
          kMaxInput.max = String(nk)
          kMinInput.value = String(Math.max(0, initialK - 2))
          kMaxInput.value = String(Math.min(nk, initialK + 3))
        }

        viewer2d.resize()
        viewer3d.resize()
        refreshViewerFrame(true)
        syncAnnotationsAndSummary()
        setBanner(
          `Estudio listo (${study.width}×${study.height}${study.mode === '3d' ? `×${study.depth}` : ''}). ` +
            'Seleccione "Dibujar ROI" para delimitar la región de interés.',
          'success',
        )
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof NeuroVisionApiError
            ? `[${err.code}] ${err.message}`
            : 'No se pudo previsualizar el archivo seleccionado.'
        if (executionGuard.isLatest(token)) {
          setBanner(msg, 'error')
        }
      })
      .finally(() => {
        executionGuard.finish(token)
        if (executionGuard.isLatest(token)) {
          isBusy = false
          syncAnnotationsAndSummary()
        }
      })
  })

  // Navegación de cortes 3D y ajuste de rango k de ROI
  sliceSlider.addEventListener('input', () => {
    if (study === null || study.mode !== '3d') {
      return
    }
    study.activeSliceK = Number(sliceSlider.value)
    refreshViewerFrame(false)
    syncAnnotationsAndSummary()
  })

  const handleKRangeChange = (): void => {
    if (study === null || study.mode !== '3d') {
      return
    }
    const updated = roiStore.updateRoi3DSliceRange(
      Number(kMinInput.value),
      Number(kMaxInput.value),
      study.depth,
    )
    if (updated !== null) {
      seedStore.pruneToRoi3D(updated)
      syncAnnotationsAndSummary()
    }
  }
  kMinInput.addEventListener('change', handleKRangeChange)
  kMaxInput.addEventListener('change', handleKRangeChange)

  // Ejecución de segmentación SOR
  runBtn.addEventListener('click', () => {
    if (study === null || isBusy) {
      return
    }

    const params = readExecutionParameters()
    const validation = validateExecutionParameters(params)
    if (!validation.isValid) {
      setBanner(validation.errors.join(' '), 'error')
      return
    }

    let request
    if (study.mode === '2d' && study.preview.geometry.mode === '2d') {
      const roi = roiStore.getRoi2D()
      const seeds = seedStore.getSeeds2D()
      if (roi === null || !validateSeedSet(seeds).isValid) {
        return
      }
      request = buildSegmentRequest2D(
        study.preview.input_id,
        study.preview.preparation_version,
        study.preview.geometry.work_shape,
        roi,
        seeds,
        params,
      )
    } else if (study.mode === '3d' && study.preview.geometry.mode === '3d') {
      const roi3d = roiStore.getRoi3D()
      const seeds3d = seedStore.getSeeds3D()
      if (roi3d === null || !validateSeedSet(seeds3d).isValid) {
        return
      }
      request = buildSegmentRequest3D(
        study.preview.input_id,
        study.preview.preparation_version,
        study.preview.geometry.work_shape,
        roi3d,
        seeds3d,
        params,
      )
    } else {
      return
    }

    const { token, signal } = executionGuard.begin()
    isBusy = true
    syncAnnotationsAndSummary()
    setBanner(`Resolviendo sistema lineal con SOR (ω = ${params.omega})...`)

    void client
      .segment(study.file, request, signal)
      .then((result) => {
        if (!executionGuard.isLatest(token)) {
          return
        }
        if (
          result.request_id !== request.request_id ||
          result.input_id !== request.input_id ||
          result.preparation_version !== request.preparation_version ||
          result.geometry.mode !== request.mode
        ) {
          throw new Error('Respuesta incompatible con la ejecucion solicitada')
        }
        const snapshot = toRunSnapshot(result)
        comparisonStore.recordRun(result, snapshot)
        renderComparisonTable()
        applyResultVisuals(result)
      })
      .catch((err: unknown) => {
        if (!executionGuard.isLatest(token)) {
          return
        }
        if (err instanceof DOMException && err.name === 'AbortError') {
          return
        }
        const msg =
          err instanceof NeuroVisionApiError
            ? `[${err.code}] ${err.message}`
            : 'Error inesperado durante la segmentación SOR.'
        setBanner(msg, 'error')
      })
      .finally(() => {
        executionGuard.finish(token)
        if (executionGuard.isLatest(token)) {
          isBusy = false
          syncAnnotationsAndSummary()
        }
      })
  })

  // Selección de fila en tabla comparativa
  runsTbody.addEventListener('click', (evt) => {
    const row = (evt.target as HTMLElement).closest<HTMLTableRowElement>('tr[data-run-id]')
    const runId = row?.dataset.runId
    if (runId === undefined) {
      return
    }
    const selected = comparisonStore.selectRun(runId)
    if (selected !== null) {
      renderComparisonTable()
      applyResultVisuals(selected.result)
    }
  })

  // Exportación CSV y PNG
  const downloadExport = (
    exportRequest: Parameters<NeuroVisionClient['exportResult']>[0],
  ): void => {
    void client
      .exportResult(exportRequest, study?.file)
      .then((exported) => {
        const url = URL.createObjectURL(exported.blob)
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = exported.filename
        anchor.click()
        URL.revokeObjectURL(url)
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof NeuroVisionApiError
            ? `[${err.code}] ${err.message}`
            : 'No se pudo exportar el archivo.'
        setBanner(msg, 'error')
      })
  }

  exportCsvBtn.addEventListener('click', () => {
    const selected = comparisonStore.getSelectedEntry()
    if (selected === null) {
      return
    }
    downloadExport({
      contract_version: '2',
      export_kind: 'numeric_csv',
      snapshot: selected.snapshot,
    })
  })

  exportPngBtn.addEventListener('click', () => {
    const selected = comparisonStore.getSelectedEntry()
    if (selected === null) {
      return
    }
    if (isReconstructed2D(selected.snapshot)) {
      downloadExport({
        contract_version: '2',
        export_kind: 'processed_png',
        snapshot: selected.snapshot,
      })
      return
    }
    if (isReconstructed3D(selected.snapshot)) {
      downloadExport({
        contract_version: '2',
        export_kind: 'processed_png',
        snapshot: selected.snapshot,
        slice_index: study?.activeSliceK ?? 0,
      })
      return
    }
    setBanner('Solo se puede exportar PNG de una ejecución con reconstrucción OK.', 'warning')
  })

  // Evaluación con máscara de referencia
  refInput.addEventListener('change', () => {
    const refFile = refInput.files?.[0]
    const selected = comparisonStore.getSelectedEntry()
    if (refFile === undefined || selected === null || study === null) {
      return
    }

    let evalRequest: Parameters<NeuroVisionClient['evaluate']>[2]
    if (isReconstructed2D(selected.snapshot)) {
      evalRequest = {
        contract_version: '2',
        reference_association: refFile.name,
        snapshot: selected.snapshot,
        reference_policy: 'BRISC_BIN_128',
      }
    } else if (isReconstructed3D(selected.snapshot)) {
      evalRequest = {
        contract_version: '2',
        reference_association: refFile.name,
        snapshot: selected.snapshot,
        reference_policy: 'ITKSNAP_LABEL_2',
      }
    } else {
      setBanner(
        'Seleccione una ejecución convergente con reconstrucción OK para evaluar.',
        'warning',
      )
      return
    }

    void client
      .evaluate(study.file, refFile, evalRequest)
      .then((metrics) => {
        comparisonStore.attachMetrics(selected.runId, metrics)
        metricsOutput.textContent = `Métricas (ejecución #${selected.index}): ${JSON.stringify(metrics)}`
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof NeuroVisionApiError
            ? `[${err.code}] ${err.message}`
            : 'No se pudo evaluar la máscara de referencia.'
        setBanner(msg, 'error')
      })
  })

  window.addEventListener('resize', () => {
    viewer2d.resize()
    viewer3d.resize()
  })
}

bootstrapApp()
