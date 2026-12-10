import { ComparisonStore } from './features/comparacion/comparisonStore'
import {
  DEFAULT_EXECUTION_PARAMETERS,
  ExecutionSequenceGuard,
  buildSegmentRequest2D,
  buildSegmentRequest3D,
  inputCompatibilityMessage,
  interpretRunOutcome,
  validateExecutionParameters,
  type ExecutionParameters,
} from './features/ejecucion/executionController'
import { RoiStore, projectRoi3DToAxialSlice } from './features/roi/roiManager'
import { validExactRoi2D, validExactRoi3D } from './features/seleccion/numericSelection'
import { NumericSelectionEditor } from './features/seleccion/numericSelectionEditor'
import { SeedStore, projectSeeds3DToSlice, validateSeedSet } from './features/semillas/seedManager'
import { KonvaSliceViewer } from './features/visor/KonvaSliceViewer'
import { MeshPresentation } from './features/visor/meshPresentation'
import { ThreeMeshViewer } from './features/visor/ThreeMeshViewer'
import type { ViewerPointerMode } from './features/visor/types'
import {
  NeuroVisionApiError,
  NeuroVisionClient,
  isReconstructed2D,
  isReconstructed3D,
  toRunSnapshot,
} from './shared/api/neurovisionApi'
import { sameJson } from './shared/api/responseValidation'
import { decodeArrayDTO, extractAxialSliceUint8 } from './shared/geometry/arrayDecoder'
import { expandRoiMask2D, expandRoiMask3D } from './shared/geometry/roiMaskProjection'
import type { InputMode, PreviewDTO, RunResultDTO, Shape3D } from './shared/types/contracts'
import './styles/base.css'

// Control habilitará esta opción al integrar y verificar el proveedor real.
const REFERENCE_EVALUATION_ENABLED: boolean = false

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
          <p class="nv-muted">Prototipo educativo de segmentación asistida. No es una herramienta de diagnóstico.</p>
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
          <input id="nv-image-input" type="file" accept=".png,.jpg,.jpeg" hidden />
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
            <details id="nv-exact-selection" style="margin-top:0.7rem;" hidden></details>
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
                <input id="nv-beta-input" type="number" step="any" min="0" required placeholder="Ingrese β" />
              </label>
              <label class="nv-field">
                <span>Umbral (0, 1)</span>
                <input id="nv-threshold-input" type="number" step="0.05" value="${DEFAULT_EXECUTION_PARAMETERS.threshold}" />
              </label>
              <label class="nv-field">
                <span>Relajación ω ∈ (0, 2)</span>
                <input id="nv-omega-input" type="number" step="any" required placeholder="Ingrese ω" />
              </label>
              <label class="nv-field">
                <span>Máx. barridos (1–2000)</span>
                <input id="nv-maxiter-input" type="number" step="1" min="1" max="2000" value="${DEFAULT_EXECUTION_PARAMETERS.maxIterations}" />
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
            <p class="nv-muted">Indique β y ω explícitamente. Las tolerancias y el máximo inicial son provisionales.</p>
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
              <p id="nv-roi-domain" class="nv-muted" style="margin: 0.4rem 0.6rem;">Solo se segmenta dentro de la ROI. El exterior no está evaluado y no es fondo confirmado.</p>
              <div id="nv-konva-container" class="nv-stage-canvas"></div>
            </div>

            <div id="nv-3d-box" class="nv-stage-box" hidden>
              <div class="nv-stage-header">
                <span>Superficie 3D · RAS+ (mm), vista centrada</span>
                <span>Arrastrar: rotar · Rueda: zoom</span>
              </div>
              <p id="nv-mesh-backend" class="nv-muted" role="status" style="margin: 0.4rem 0.6rem;">Malla del backend: sin ejecución seleccionada.</p>
              <p id="nv-mesh-client" class="nv-muted" role="status" style="margin: 0.4rem 0.6rem;">Visor 3D: sin superficie seleccionada.</p>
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
                      <th>system_id</th><th>β / umbral / rtol / atol / máximo</th>
                    </tr>
                  </thead>
                  <tbody id="nv-runs-tbody">
                    <tr><td colspan="8" class="nv-muted">Aún no hay ejecuciones registradas.</td></tr>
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
                <button type="button" class="nv-btn" id="nv-ref-btn" disabled>Evaluar con referencia</button>
                <input id="nv-ref-input" type="file" accept=".png,.jpg,.jpeg,.nii,.nii.gz" hidden disabled />
              </div>
              <div class="nv-field" style="margin-top: 0.65rem;">
                <span>Asociación de referencia (solo ROI)</span>
                <select id="nv-ref-evidence">
                  <option value="">Seleccione la evidencia de correspondencia</option>
                  <option value="manifest">Manifiesto verificado</option>
                  <option value="documented_pair">Par documentado</option>
                </select>
                <label><input type="checkbox" id="nv-ref-confirmed" /> Confirmo que la referencia corresponde al mismo original.</label>
                <label><input type="checkbox" id="nv-ref-authorized" /> Confirmo que su uso está autorizado.</label>
                <span class="nv-muted">La evaluación requiere un proveedor habilitado. La confirmación no certifica procedencia ni alineación clínica.</span>
              </div>
              <p id="nv-metrics-output" class="nv-muted" style="margin-top: 0.45rem;">Evaluación de referencia pendiente de integración del proveedor real.</p>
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
  const roiDomain = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-roi-domain')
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
  const refButton = mustGetElement<HTMLButtonElement>(appRoot, '#nv-ref-btn')
  const refInput = mustGetElement<HTMLInputElement>(appRoot, '#nv-ref-input')
  const metricsOutput = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-metrics-output')

  let study: LoadedStudy | null = null
  let pointerMode: ViewerPointerMode = 'pan'
  let isBusy = false
  let displayedRunId: string | null = null
  const refEvidence = mustGetElement<HTMLSelectElement>(appRoot, '#nv-ref-evidence')
  const refConfirmed = mustGetElement<HTMLInputElement>(appRoot, '#nv-ref-confirmed')
  const refAuthorized = mustGetElement<HTMLInputElement>(appRoot, '#nv-ref-authorized')

  const numericEditor = new NumericSelectionEditor(mustGetElement(appRoot, '#nv-exact-selection'), {
    applyRoi(box, kMin, kMax) {
      if (study === null || isBusy) return 'No hay estudio disponible o hay una operación activa.'
      let removed: number
      if (study.mode === '2d') {
        if (!validExactRoi2D(box, study.width, study.height))
          return 'ROI inválida: use enteros, límites exclusivos, dimensiones mínimas de 2 × 2 y hasta 4096 elementos.'
        if (sameJson(roiStore.getRoi2D(), box)) return null
        invalidateResultVisuals()
        roiStore.restore2D(box)
        removed = seedStore.pruneToRoi2D(box)
      } else {
        const roi = {
          i_min: box.x_min,
          i_max: box.x_max,
          j_min: box.y_min,
          j_max: box.y_max,
          k_min: kMin,
          k_max: kMax,
        }
        if (!validExactRoi3D(roi, study.width, study.height, study.depth))
          return 'ROI 3D inválida: revise los seis límites enteros, el dominio y el máximo de 4096 elementos.'
        if (sameJson(roiStore.getRoi3D(), roi)) return null
        invalidateResultVisuals()
        roiStore.restore3D(roi)
        removed = seedStore.pruneToRoi3D(roi)
        kMinInput.value = String(roi.k_min)
        kMaxInput.value = String(roi.k_max)
        if (study.activeSliceK < roi.k_min || study.activeSliceK >= roi.k_max) {
          study.activeSliceK = roi.k_min
          sliceSlider.value = String(roi.k_min)
          refreshViewerFrame(false)
        }
      }
      syncAnnotationsAndSummary()
      setBanner(
        `ROI actualizada. Semillas fuera de la nueva ROI eliminadas: ${removed}.`,
        removed > 0 ? 'warning' : 'success',
      )
      return null
    },
    saveSeed(index, x, y, k, label) {
      if (study === null || isBusy) return 'No hay estudio disponible o hay una operación activa.'
      const accepted =
        study.mode === '2d'
          ? seedStore.saveExact2D(index, { x, y, label }, roiStore.getRoi2D())
          : seedStore.saveExact3D(index, { i: x, j: y, k, label }, roiStore.getRoi3D())
      if (!accepted)
        return 'Semilla inválida: use enteros dentro de la ROI, sin duplicados y con al menos una incógnita y máximo 2048 semillas.'
      invalidateResultVisuals()
      syncAnnotationsAndSummary()
      return null
    },
    removeSeed(index) {
      if (study === null || isBusy) return 'No hay estudio disponible o hay una operación activa.'
      const accepted =
        study.mode === '2d' ? seedStore.removeExact2D(index) : seedStore.removeExact3D(index)
      if (!accepted) return 'La semilla ya no existe.'
      invalidateResultVisuals()
      syncAnnotationsAndSummary()
      return null
    },
  })

  function setBanner(
    message: string,
    tone: 'neutral' | 'success' | 'warning' | 'error' = 'neutral',
  ): void {
    statusBanner.textContent = message
    statusBanner.className = tone === 'neutral' ? 'nv-banner' : `nv-banner ${tone}`
  }

  function readExecutionParameters(): ExecutionParameters {
    return {
      beta: mustGetElement<HTMLInputElement>(appRoot, '#nv-beta-input').valueAsNumber,
      threshold: mustGetElement<HTMLInputElement>(appRoot, '#nv-threshold-input').valueAsNumber,
      omega: mustGetElement<HTMLInputElement>(appRoot, '#nv-omega-input').valueAsNumber,
      maxIterations: mustGetElement<HTMLInputElement>(appRoot, '#nv-maxiter-input').valueAsNumber,
      rtol: mustGetElement<HTMLInputElement>(appRoot, '#nv-rtol-input').valueAsNumber,
      atol: mustGetElement<HTMLInputElement>(appRoot, '#nv-atol-input').valueAsNumber,
    }
  }

  function syncAnnotationsAndSummary(): void {
    numericEditor.sync(
      study === null
        ? null
        : {
            studyKey: study,
            mode: study.mode,
            activeSliceK: study.activeSliceK,
            kMin: kMinInput.valueAsNumber,
            kMax: kMaxInput.valueAsNumber,
            roi: study.mode === '2d' ? roiStore.getRoi2D() : roiStore.getRoi3D(),
            seeds: study.mode === '2d' ? seedStore.getSeeds2D() : seedStore.getSeeds3D(),
            busy: isBusy,
          },
    )
    appRoot
      .querySelectorAll<HTMLInputElement | HTMLButtonElement>(
        '#nv-kmin-input, #nv-kmax-input, #nv-undo-seed-btn, #nv-clear-sel-btn, #nv-beta-input, #nv-threshold-input, #nv-omega-input, #nv-maxiter-input, #nv-rtol-input, #nv-atol-input',
      )
      .forEach((element) => {
        element.disabled = isBusy
      })
    syncResultActions()
    const domainRoi = study?.mode === '3d' ? roiStore.getRoi3D() : null
    const outsideSlice =
      study !== null &&
      domainRoi !== null &&
      (study.activeSliceK < domainRoi.k_min || study.activeSliceK >= domainRoi.k_max)
    roiDomain.textContent = outsideSlice
      ? 'Corte fuera de la ROI: no evaluado. La ausencia de máscara no confirma fondo.'
      : 'Solo se segmenta dentro de la ROI. El exterior no está evaluado y no es fondo confirmado.'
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
      const elements = roi === null ? 0 : (roi.x_max - roi.x_min) * (roi.y_max - roi.y_min)
      if (elements > 4096 || seeds.length > 2048 || (roi !== null && seeds.length >= elements))
        selectionSummary.textContent +=
          ' · Selección fuera de límites: ROI ≤4096, semillas ≤2048 y al menos una incógnita.'
      runBtn.disabled =
        isBusy ||
        roi === null ||
        !seedStatus.isValid ||
        elements > 4096 ||
        seeds.length > 2048 ||
        seeds.length >= elements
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
    const elements =
      roi3d === null
        ? 0
        : (roi3d.i_max - roi3d.i_min) * (roi3d.j_max - roi3d.j_min) * (roi3d.k_max - roi3d.k_min)
    if (elements > 4096 || seeds3d.length > 2048 || (roi3d !== null && seeds3d.length >= elements))
      selectionSummary.textContent +=
        ' · Selección fuera de límites: ROI ≤4096, semillas ≤2048 y al menos una incógnita.'
    runBtn.disabled =
      isBusy ||
      roi3d === null ||
      !seedStatus.isValid ||
      elements > 4096 ||
      seeds3d.length > 2048 ||
      seeds3d.length >= elements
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
        invalidateResultVisuals()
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
        if (res.accepted) invalidateResultVisuals()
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
      if (study === null || isBusy || pointerMode !== 'roi') {
        return
      }
      roiStore.updateDrag(pixel, study.width, study.height)
      syncAnnotationsAndSummary()
    },
    onPixelUp: ({ pixel }) => {
      if (study === null || isBusy || pointerMode !== 'roi') {
        return
      }
      if (study.mode === '2d') {
        const nextRoi = roiStore.commitDrag2D(pixel, study.width, study.height)
        seedStore.pruneToRoi2D(nextRoi)
      } else {
        const kMin = kMinInput.valueAsNumber
        const kMax = kMaxInput.valueAsNumber
        if (!validKRange(kMin, kMax, study.depth)) {
          roiStore.cancelDrag()
          syncAnnotationsAndSummary()
          setBanner('Rango k inválido: use enteros y k_min < k_max.', 'warning')
          return
        }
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

  const meshContainer = mustGetElement<HTMLElement>(appRoot, '#nv-three-container')
  const meshBackend = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-mesh-backend')
  const meshClient = mustGetElement<HTMLParagraphElement>(appRoot, '#nv-mesh-client')
  const meshPresenter = new MeshPresentation(
    (onFailure) => new ThreeMeshViewer(meshContainer, onFailure),
    (status) => {
      meshBackend.textContent = status.backend
      meshClient.textContent = status.client
      if (status.clientFailed) meshContainer.replaceChildren()
    },
  )

  function syncResultActions(): void {
    const selected = comparisonStore.getSelectedEntry()
    const sameStudy =
      selected !== null && study !== null && selected.inputId === study.preview.input_id
    exportCsvBtn.disabled = isBusy || !sameStudy
    const reconstructed = selected !== null && selected.reconstructionStatus === 'OK'
    let validSlice = true
    if (selected !== null && study !== null && isReconstructed3D(selected.snapshot)) {
      validSlice =
        study.activeSliceK >= selected.snapshot.roi.k_min &&
        study.activeSliceK < selected.snapshot.roi.k_max
    }
    exportPngBtn.disabled = isBusy || !sameStudy || !reconstructed || !validSlice
    refInput.disabled = !REFERENCE_EVALUATION_ENABLED || isBusy || !sameStudy || !reconstructed
    refButton.disabled = refInput.disabled
    refEvidence.disabled = refInput.disabled
    refConfirmed.disabled = refInput.disabled
    refAuthorized.disabled = refInput.disabled
  }

  function renderMetrics(): void {
    if (!REFERENCE_EVALUATION_ENABLED) {
      metricsOutput.textContent =
        'Evaluación de referencia pendiente de integración del proveedor real.'
      return
    }
    const selected = comparisonStore.getSelectedEntry()
    const m = selected?.metrics
    if (m == null) {
      metricsOutput.textContent = 'Dice / IoU: no disponibles para la ejecución seleccionada.'
      return
    }
    const value = (n: number | null) => (n === null ? 'No definido' : n.toFixed(4))
    metricsOutput.textContent =
      `Ejecución #${selected?.index} · ROI · Dice: ${value(m.dice)} · IoU: ${value(m.iou)} · TP: ${m.true_positives} · FP: ${m.false_positives} · FN: ${m.false_negatives}` +
      (m.volume_mm3 === null ? '' : ` · Volumen: ${m.volume_mm3.toFixed(3)} mm³`)
  }

  function renderComparisonTable(): void {
    const entries = comparisonStore.getEntries()
    const selected = comparisonStore.getSelectedEntry()
    syncResultActions()
    renderMetrics()
    runsTbody.replaceChildren()
    if (entries.length === 0) {
      const row = runsTbody.insertRow()
      const cell = row.insertCell()
      cell.colSpan = 8
      cell.textContent = 'Aún no hay ejecuciones registradas.'
      parityNote.textContent = 'Ejecute SOR con distintos valores de ω para comparar.'
      return
    }
    parityNote.textContent =
      entries.length === 1
        ? 'Seleccione otra configuración y ejecute SOR para comparar.'
        : !comparisonStore.hasConsistentSystemId()
          ? 'Sistemas distintos: no es una comparación aislada de ω.'
          : comparisonStore.hasOnlyOmegaChanges()
            ? 'Mismo sistema y mismos parámetros restantes: comparación aislada de ω.'
            : 'Mismo sistema, pero otros parámetros o selección difieren, o no cambió ω.'
    for (const entry of entries) {
      const row = runsTbody.insertRow()
      row.dataset.runId = entry.runId
      row.classList.toggle('selected', selected?.runId === entry.runId)
      row.style.cursor = 'pointer'
      const config = entry.snapshot.effective_solver
      const fields = [
        String(entry.index),
        String(entry.omega),
        entry.status,
        String(entry.sweeps),
        entry.finalResidual?.toExponential(2) ?? 'N/A',
        (entry.elapsedSeconds * 1000).toFixed(1),
        entry.systemId.slice(0, 10) + '…',
        `${entry.beta} / ${entry.threshold} / ${config.rtol} / ${config.atol} / ${config.max_iterations}`,
      ]
      for (const field of fields) row.insertCell().textContent = field
    }
  }

  function invalidateResultVisuals(): void {
    if (displayedRunId === null || study === null) return
    displayedRunId = null
    study.maskVolumeOrPlane = null
    study.boundaryPlane2D = null
    meshPresenter.show(null)
    refreshViewerFrame(false)
    graphContainer.textContent =
      'Selección modificada. El resultado anterior sigue disponible en el historial.'
    setBanner(
      'Selección o parámetros modificados. Ejecute SOR o seleccione un resultado anterior.',
      'neutral',
    )
  }

  function restoreSelection(snapshot: ReturnType<typeof toRunSnapshot>): void {
    seedStore.clearAll()
    if ('x_min' in snapshot.roi) {
      roiStore.restore2D(snapshot.roi)
      for (const seed of snapshot.seeds)
        if ('x' in seed) seedStore.addSeed2D(seed.x, seed.y, seed.label, snapshot.roi)
    } else {
      roiStore.restore3D(snapshot.roi)
      for (const seed of snapshot.seeds)
        if ('i' in seed) seedStore.addSeed3D(seed.i, seed.j, seed.k, seed.label, snapshot.roi)
      kMinInput.value = String(snapshot.roi.k_min)
      kMaxInput.value = String(snapshot.roi.k_max)
      if (
        study !== null &&
        (study.activeSliceK < snapshot.roi.k_min || study.activeSliceK >= snapshot.roi.k_max)
      ) {
        study.activeSliceK = snapshot.roi.k_min
        sliceSlider.value = String(study.activeSliceK)
      }
    }
    const fields = {
      beta: snapshot.effective_model.beta,
      threshold: snapshot.effective_model.threshold,
      omega: snapshot.effective_solver.omega,
      rtol: snapshot.effective_solver.rtol,
      atol: snapshot.effective_solver.atol,
      maxiter: snapshot.effective_solver.max_iterations,
    }
    for (const [key, value] of Object.entries(fields))
      mustGetElement<HTMLInputElement>(appRoot, `#nv-${key}-input`).value = String(value)
    syncAnnotationsAndSummary()
  }

  function validKRange(min: number, max: number, depth: number): boolean {
    return Number.isInteger(min) && Number.isInteger(max) && min >= 0 && max <= depth && min < max
  }

  function applyResultVisuals(result: RunResultDTO): void {
    if (
      study === null ||
      result.input_id !== study.preview.input_id ||
      !sameJson(result.geometry, study.preview.geometry)
    )
      throw new Error('Resultado de otro estudio')
    const outcome = interpretRunOutcome(result)
    const snapshot = toRunSnapshot(result)
    restoreSelection(snapshot)
    displayedRunId = result.run_id
    setBanner(`${outcome.headline}. ${outcome.details}`, outcome.severity)

    if (result.graph.status === 'OK') {
      const img = document.createElement('img')
      img.className = 'nv-graph-img'
      img.alt = 'Convergencia residual SOR'
      img.src = `data:image/png;base64,${result.graph.png_base64}`
      graphContainer.replaceChildren(img)
    } else {
      const detail = result.graph.reason
      graphContainer.textContent = `Gráfica no disponible (${detail}).`
    }

    if (!outcome.canRenderSegmentation) {
      study.maskVolumeOrPlane = null
      study.boundaryPlane2D = null
      meshPresenter.show(result.mesh)
      refreshViewerFrame(false)
      return
    }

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
      meshPresenter.show(null)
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
      meshPresenter.show(result.mesh)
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
      const nextTool = btn.dataset.tool
      if (
        nextTool !== 'pan' &&
        nextTool !== 'roi' &&
        nextTool !== 'seed_fg' &&
        nextTool !== 'seed_bg'
      )
        return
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
    if (isBusy) return
    invalidateResultVisuals()
    if (study.mode === '2d') {
      seedStore.undoLast2D()
    } else {
      seedStore.undoLast3D()
    }
    syncAnnotationsAndSummary()
  })

  mustGetElement<HTMLButtonElement>(appRoot, '#nv-clear-sel-btn').addEventListener('click', () => {
    if (isBusy) return
    invalidateResultVisuals()
    roiStore.clear()
    seedStore.clearAll()
    if (study !== null) {
      study.maskVolumeOrPlane = null
      study.boundaryPlane2D = null
      meshPresenter.show(null)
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
    imageInput.value = ''
    if (file === undefined) {
      return
    }
    const mode: InputMode = modeSelect.value === '3d' ? '3d' : '2d'
    const incompatibility = inputCompatibilityMessage(mode, file.name)
    if (incompatibility !== null) {
      setBanner(incompatibility, 'warning')
      return
    }

    const { token, signal } = executionGuard.begin()
    isBusy = true
    study = null
    displayedRunId = null
    refEvidence.value = ''
    refConfirmed.checked = false
    refAuthorized.checked = false
    refInput.value = ''
    roiStore.clear()
    seedStore.clearAll()
    comparisonStore.clear()
    renderComparisonTable()
    meshPresenter.show(null)
    refreshViewerFrame(true)
    syncAnnotationsAndSummary()
    graphContainer.textContent = 'Grafica no disponible.'
    renderMetrics()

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
        meshPresenter.show(null)

        const decodedView = decodeArrayDTO(preview.view)
        if (preview.geometry.mode === '2d') {
          const [height, width] = preview.geometry.work_shape
          study = {
            file,
            mode: '2d',
            preview,
            width,
            height,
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
        meshPresenter.resize()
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
    if (isBusy) return
    const min = kMinInput.valueAsNumber,
      max = kMaxInput.valueAsNumber
    if (!validKRange(min, max, study.depth)) {
      setBanner('Rango k inválido: use enteros y k_min < k_max.', 'warning')
      const roi = roiStore.getRoi3D()
      if (roi !== null) {
        kMinInput.value = String(roi.k_min)
        kMaxInput.value = String(roi.k_max)
      }
      return
    }
    invalidateResultVisuals()
    const updated = roiStore.updateRoi3DSliceRange(min, max, study.depth)
    if (updated !== null) {
      seedStore.pruneToRoi3D(updated)
    }
    syncAnnotationsAndSummary()
  }
  kMinInput.addEventListener('change', handleKRangeChange)
  kMaxInput.addEventListener('change', handleKRangeChange)

  modeSelect.addEventListener('change', () => {
    imageInput.accept = modeSelect.value === '3d' ? '.nii,.nii.gz' : '.png,.jpg,.jpeg'
    executionGuard.cancelCurrent()
    isBusy = false
    study = null
    displayedRunId = null
    imageInput.value = ''
    refInput.value = ''
    refEvidence.value = ''
    refConfirmed.checked = false
    refAuthorized.checked = false
    roiStore.clear()
    seedStore.clearAll()
    comparisonStore.clear()
    meshPresenter.show(null)
    controls3dBox.hidden = true
    box3d.hidden = true
    viewportsGrid.classList.remove('dual')
    refreshViewerFrame(true)
    renderComparisonTable()
    syncAnnotationsAndSummary()
    graphContainer.textContent = 'Gráfica no disponible.'
    setBanner('Cargue un archivo de la modalidad seleccionada.')
  })
  for (const name of ['beta', 'threshold', 'omega', 'rtol', 'atol', 'maxiter']) {
    mustGetElement<HTMLInputElement>(appRoot, `#nv-${name}-input`).addEventListener(
      'input',
      invalidateResultVisuals,
    )
  }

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

    invalidateResultVisuals()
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
        if (study === null || !sameJson(result.geometry, study.preview.geometry))
          throw new Error('Resultado de otro estudio')
        const snapshot = toRunSnapshot(result)
        // El resultado validado se registra antes de cualquier presentación opcional.
        comparisonStore.recordRun(result, snapshot)
        renderComparisonTable()
        try {
          applyResultVisuals(result)
        } catch {
          invalidateResultVisuals()
          setBanner(
            'Ejecución registrada; no se pudo presentar el resultado. Consulte el historial y las exportaciones.',
            'warning',
          )
        }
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
    if (isBusy || !(evt.target instanceof Element)) return
    const row = evt.target.closest<HTMLTableRowElement>('tr[data-run-id]')
    const runId = row?.dataset.runId
    if (runId === undefined) {
      return
    }
    const selected = comparisonStore.selectRun(runId)
    if (selected !== null) {
      renderComparisonTable()
      try {
        applyResultVisuals(selected.result)
      } catch {
        invalidateResultVisuals()
        setBanner('Resultado incompatible con el visor.', 'error')
      }
    }
  })

  // Exportación CSV y PNG
  const finishOperation = (token: number): void => {
    executionGuard.finish(token)
    if (executionGuard.isLatest(token)) {
      isBusy = false
      syncAnnotationsAndSummary()
    }
  }

  const reportError = (err: unknown, fallback: string): void => {
    const msg =
      err instanceof NeuroVisionApiError
        ? `[${err.code}] ${err.message}`
        : err instanceof Error
          ? err.message
          : fallback
    setBanner(msg, 'error')
  }

  const downloadExport = (
    exportRequest: Parameters<NeuroVisionClient['exportResult']>[0],
  ): void => {
    if (isBusy || study === null || study.preview.input_id !== exportRequest.snapshot.input_id)
      return
    const file = exportRequest.export_kind === 'processed_png' ? study.file : undefined
    const { token, signal } = executionGuard.begin()
    isBusy = true
    syncAnnotationsAndSummary()
    void client
      .exportResult(exportRequest, file, signal)
      .then((exported) => {
        if (!executionGuard.isLatest(token)) return
        const url = URL.createObjectURL(exported.blob)
        const anchor = document.createElement('a')
        anchor.href = url
        anchor.download = exported.filename
        document.body.append(anchor)
        anchor.click()
        anchor.remove()
        window.setTimeout(() => URL.revokeObjectURL(url), 1000)
        setBanner('Exportación preparada para descargar.', 'success')
      })
      .catch((err: unknown) => {
        if (executionGuard.isLatest(token)) reportError(err, 'No se pudo exportar.')
      })
      .finally(() => finishOperation(token))
  }

  exportCsvBtn.addEventListener('click', () => {
    const selected = comparisonStore.getSelectedEntry()
    if (selected === null || exportCsvBtn.disabled) return
    downloadExport({
      contract_version: '2',
      export_kind: 'numeric_csv',
      snapshot: selected.snapshot,
      ...(selected.metrics === null ? {} : { metrics: selected.metrics }),
    })
  })

  exportPngBtn.addEventListener('click', () => {
    const selected = comparisonStore.getSelectedEntry()
    if (selected === null || study === null || exportPngBtn.disabled) return
    if (isReconstructed2D(selected.snapshot)) {
      downloadExport({
        contract_version: '2',
        export_kind: 'processed_png',
        snapshot: selected.snapshot,
      })
    } else if (isReconstructed3D(selected.snapshot)) {
      const k = study.activeSliceK
      if (k < selected.snapshot.roi.k_min || k >= selected.snapshot.roi.k_max) return
      downloadExport({
        contract_version: '2',
        export_kind: 'processed_png',
        snapshot: selected.snapshot,
        slice_index: k,
      })
    }
  })

  refButton.addEventListener('click', () => {
    if (!refInput.disabled) refInput.click()
  })

  refInput.addEventListener('change', () => {
    const reference = refInput.files?.[0]
    refInput.value = ''
    const selected = comparisonStore.getSelectedEntry()
    const loaded = study
    if (
      reference === undefined ||
      selected === null ||
      loaded === null ||
      isBusy ||
      refInput.disabled
    )
      return
    const evidence = refEvidence.value
    if (
      (evidence !== 'manifest' && evidence !== 'documented_pair') ||
      !refConfirmed.checked ||
      !refAuthorized.checked
    ) {
      setBanner(
        'Confirme la correspondencia documentada y el uso autorizado antes de evaluar.',
        'warning',
      )
      return
    }
    if (reference.size > 1024 ** 2 || reference.size === 0) {
      setBanner('Referencia fuera del presupuesto de archivo del piloto (1 MiB).', 'warning')
      return
    }
    const snapshot = selected.snapshot
    refConfirmed.checked = false
    refAuthorized.checked = false
    const { token, signal } = executionGuard.begin()
    isBusy = true
    syncAnnotationsAndSummary()
    void (async () => {
      const bytes = await reference.arrayBuffer()
      const hash = await crypto.subtle.digest('SHA-256', bytes)
      const referenceId = Array.from(new Uint8Array(hash), (b) =>
        b.toString(16).padStart(2, '0'),
      ).join('')
      if (!executionGuard.isLatest(token)) return
      const association: Parameters<NeuroVisionClient['evaluate']>[2]['association'] = {
        input_id: snapshot.input_id,
        reference_id: referenceId,
        evidence,
        confirmed: true as const,
        authorized_use: true as const,
      }
      let request: Parameters<NeuroVisionClient['evaluate']>[2]
      if (isReconstructed2D(snapshot))
        request = {
          contract_version: '2',
          snapshot,
          reference_policy: 'BRISC_BIN_128',
          association,
        }
      else if (isReconstructed3D(snapshot))
        request = {
          contract_version: '2',
          snapshot,
          reference_policy: 'ITKSNAP_LABEL_2',
          association,
        }
      else throw new Error('Seleccione una ejecución reconstruida.')
      const metrics = await client.evaluate(loaded.file, reference, request, signal)
      if (!executionGuard.isLatest(token)) return
      comparisonStore.attachMetrics(selected.runId, metrics)
      renderMetrics()
      setBanner('Evaluación de la ROI completada. No constituye validación clínica.', 'success')
    })()
      .catch((err: unknown) => {
        if (!executionGuard.isLatest(token)) return
        if (err instanceof NeuroVisionApiError && err.status === 404)
          setBanner('Evaluación aún no habilitada en el backend.', 'warning')
        else reportError(err, 'No se pudo evaluar la referencia.')
      })
      .finally(() => finishOperation(token))
  })

  window.addEventListener('resize', () => {
    viewer2d.resize()
    meshPresenter.resize()
  })
}

bootstrapApp()
