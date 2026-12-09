import type {
  InputMode,
  ROI3DSelection,
  ROISelection,
  Seed,
  Seed3D,
  SeedLabel,
} from '../../shared/types/contracts'

interface SelectionView {
  readonly studyKey: object
  readonly mode: InputMode
  readonly activeSliceK: number
  readonly kMin: number
  readonly kMax: number
  readonly roi: ROISelection | ROI3DSelection | null
  readonly seeds: readonly (Seed | Seed3D)[]
  readonly busy: boolean
}

interface SelectionActions {
  applyRoi(box: ROISelection, kMin: number, kMax: number): string | null
  saveSeed(index: number | null, x: number, y: number, k: number, label: SeedLabel): string | null
  removeSeed(index: number): string | null
}

/** Editor de presentacion: la seleccion confirmada reside exclusivamente en los stores. */
export class NumericSelectionEditor {
  private view: SelectionView | null = null
  private roiKey = ''
  private seedKey = ''
  private kRangeKey = ''
  private editingIndex: number | null = null
  private readonly fields: HTMLFieldSetElement
  private readonly roiInputs: HTMLInputElement[]
  private readonly roiLabels: HTMLElement[]
  private readonly kMin: HTMLInputElement
  private readonly kMax: HTMLInputElement
  private readonly kFields: HTMLElement[]
  private readonly seedX: HTMLInputElement
  private readonly seedY: HTMLInputElement
  private readonly seedK: HTMLInputElement
  private readonly seedKField: HTMLElement
  private readonly seedXLabel: HTMLElement
  private readonly seedYLabel: HTMLElement
  private readonly seedLabel: HTMLSelectElement
  private readonly seedSave: HTMLButtonElement
  private readonly seedCancel: HTMLButtonElement
  private readonly rows: HTMLTableSectionElement
  private readonly dimensions: HTMLElement
  private readonly message: HTMLElement

  constructor(
    private readonly root: HTMLElement,
    private readonly actions: SelectionActions,
  ) {
    root.innerHTML = `
      <summary>Edición exacta de ROI y semillas</summary>
      <fieldset data-exact-fields style="border:0;padding:0;margin:0;min-width:0;">
        <p class="nv-muted">Límites máximos exclusivos. Los cambios se confirman al aplicar la ROI.</p>
        <div class="nv-form-grid">
          ${['x_min', 'x_max', 'y_min', 'y_max']
            .map(
              (name) => `
            <label class="nv-field"><span data-roi-label>${name}</span>
              <input data-roi-value type="number" min="0" step="1" />
            </label>`,
            )
            .join('')}
          <label class="nv-field" data-exact-k-field hidden><span>k_min</span><input data-exact-k-min type="number" min="0" step="1" /></label>
          <label class="nv-field" data-exact-k-field hidden><span>k_max</span><input data-exact-k-max type="number" min="1" step="1" /></label>
        </div>
        <p data-dimensions class="nv-muted">ROI sin definir.</p>
        <button data-apply-roi type="button" class="nv-btn">Aplicar ROI numérica</button>
        <p class="nv-muted">Semillas en coordenadas globales de trabajo (RAS+ en 3D).</p>
        <div class="nv-form-grid">
          <label class="nv-field"><span data-seed-x-label>x</span><input data-seed-x type="number" min="0" step="1" /></label>
          <label class="nv-field"><span data-seed-y-label>y</span><input data-seed-y type="number" min="0" step="1" /></label>
          <label class="nv-field" data-seed-k-field hidden><span>k</span><input data-seed-k type="number" min="0" step="1" /></label>
          <label class="nv-field"><span>Clase</span><select data-seed-label><option value="background">Fondo</option><option value="foreground">Primer plano</option></select></label>
        </div>
        <div class="nv-row" style="margin-top:0.5rem;">
          <button data-save-seed type="button" class="nv-btn">Agregar semilla</button>
          <button data-cancel-seed type="button" class="nv-btn" hidden>Cancelar edición</button>
        </div>
        <div class="nv-table-wrap" style="max-height:15rem;overflow-y:auto;">
          <table class="nv-table" aria-label="Semillas confirmadas"><thead><tr><th>Coordenadas</th><th>Clase</th><th>Acciones</th></tr></thead><tbody data-seed-rows></tbody></table>
        </div>
        <p data-exact-message class="nv-muted" role="status" aria-live="polite"></p>
      </fieldset>`
    const get = <T extends HTMLElement>(selector: string): T => {
      const element = root.querySelector<T>(selector)
      if (element === null) throw new Error(`Falta control de selección: ${selector}`)
      return element
    }
    this.fields = get<HTMLFieldSetElement>('[data-exact-fields]')
    this.roiInputs = Array.from(root.querySelectorAll<HTMLInputElement>('[data-roi-value]'))
    this.roiLabels = Array.from(root.querySelectorAll<HTMLElement>('[data-roi-label]'))
    this.kMin = get<HTMLInputElement>('[data-exact-k-min]')
    this.kMax = get<HTMLInputElement>('[data-exact-k-max]')
    this.kFields = Array.from(root.querySelectorAll<HTMLElement>('[data-exact-k-field]'))
    this.seedX = get<HTMLInputElement>('[data-seed-x]')
    this.seedY = get<HTMLInputElement>('[data-seed-y]')
    this.seedK = get<HTMLInputElement>('[data-seed-k]')
    this.seedKField = get<HTMLElement>('[data-seed-k-field]')
    this.seedXLabel = get<HTMLElement>('[data-seed-x-label]')
    this.seedYLabel = get<HTMLElement>('[data-seed-y-label]')
    this.seedLabel = get<HTMLSelectElement>('[data-seed-label]')
    this.seedSave = get<HTMLButtonElement>('[data-save-seed]')
    this.seedCancel = get<HTMLButtonElement>('[data-cancel-seed]')
    this.rows = get<HTMLTableSectionElement>('[data-seed-rows]')
    this.dimensions = get<HTMLElement>('[data-dimensions]')
    this.message = get<HTMLElement>('[data-exact-message]')
    get<HTMLButtonElement>('[data-apply-roi]').addEventListener('click', () => this.applyRoi())
    this.seedSave.addEventListener('click', () => this.saveSeed())
    this.seedCancel.addEventListener('click', () => this.resetSeedForm())
    this.sync(null)
  }

  sync(view: SelectionView | null): void {
    const newStudy = this.view?.studyKey !== view?.studyKey
    const nextRoiKey = JSON.stringify(view?.roi ?? null)
    const nextSeedKey = JSON.stringify(view?.seeds ?? [])
    const nextKRangeKey = JSON.stringify([view?.kMin, view?.kMax])
    const roiChanged = newStudy || this.roiKey !== nextRoiKey
    const seedsChanged = newStudy || this.seedKey !== nextSeedKey
    this.view = view
    this.root.hidden = view === null
    this.fields.disabled = view === null || view.busy
    if (view === null) {
      this.roiKey = ''
      this.seedKey = ''
      this.kRangeKey = ''
      this.resetSeedForm()
      this.rows.replaceChildren()
      this.message.textContent = ''
      return
    }
    const is3D = view.mode === '3d'
    const names = is3D ? ['i_min', 'i_max', 'j_min', 'j_max'] : ['x_min', 'x_max', 'y_min', 'y_max']
    this.roiLabels.forEach((label, index) => {
      label.textContent = names[index] ?? ''
    })
    this.seedXLabel.textContent = is3D ? 'i' : 'x'
    this.seedYLabel.textContent = is3D ? 'j' : 'y'
    this.seedKField.hidden = !is3D
    this.kFields.forEach((field) => {
      field.hidden = !is3D
    })
    if (roiChanged || this.kRangeKey !== nextKRangeKey) {
      this.kMin.value = is3D && Number.isFinite(view.kMin) ? String(view.kMin) : ''
      this.kMax.value = is3D && Number.isFinite(view.kMax) ? String(view.kMax) : ''
    }
    if (roiChanged) {
      const roi = view.roi
      const values =
        roi === null
          ? []
          : 'x_min' in roi
            ? [roi.x_min, roi.x_max, roi.y_min, roi.y_max]
            : [roi.i_min, roi.i_max, roi.j_min, roi.j_max]
      this.roiInputs.forEach((input, index) => {
        input.value = String(values[index] ?? '')
      })
      if (roi === null) this.dimensions.textContent = 'ROI sin definir.'
      else {
        const shape =
          'x_min' in roi
            ? [roi.x_max - roi.x_min, roi.y_max - roi.y_min]
            : [roi.i_max - roi.i_min, roi.j_max - roi.j_min, roi.k_max - roi.k_min]
        this.dimensions.textContent = `${shape.join(' × ')} · ${shape.reduce((a, b) => a * b, 1)} elementos`
      }
    }
    if (roiChanged || seedsChanged) {
      this.resetSeedForm()
      this.message.textContent = ''
    }
    if (seedsChanged) this.renderSeeds(view.seeds)
    this.roiKey = nextRoiKey
    this.seedKey = nextSeedKey
    this.kRangeKey = nextKRangeKey
  }

  private applyRoi(): void {
    if (this.view === null || this.view.busy) return
    const [xMin, xMax, yMin, yMax] = this.roiInputs.map((input) => input.valueAsNumber)
    if (xMin === undefined || xMax === undefined || yMin === undefined || yMax === undefined) return
    const error = this.actions.applyRoi(
      { x_min: xMin, x_max: xMax, y_min: yMin, y_max: yMax },
      this.kMin.valueAsNumber,
      this.kMax.valueAsNumber,
    )
    this.message.textContent = error ?? 'ROI aplicada. Revise las semillas conservadas.'
  }

  private saveSeed(): void {
    if (this.view === null || this.view.busy) return
    const label = this.seedLabel.value
    if (label !== 'foreground' && label !== 'background') return
    const error = this.actions.saveSeed(
      this.editingIndex,
      this.seedX.valueAsNumber,
      this.seedY.valueAsNumber,
      this.seedK.valueAsNumber,
      label,
    )
    if (error === null) this.resetSeedForm()
    this.message.textContent = error ?? 'Semilla guardada.'
  }

  private resetSeedForm(): void {
    this.editingIndex = null
    this.seedX.value = ''
    this.seedY.value = ''
    this.seedK.value = String(this.view?.activeSliceK ?? '')
    this.seedSave.textContent = 'Agregar semilla'
    this.seedCancel.hidden = true
  }

  private renderSeeds(seeds: readonly (Seed | Seed3D)[]): void {
    this.rows.replaceChildren()
    for (const [index, seed] of seeds.entries()) {
      const row = this.rows.insertRow()
      const coords = 'x' in seed ? [seed.x, seed.y] : [seed.i, seed.j, seed.k]
      row.insertCell().textContent = `(${coords.join(', ')})`
      row.insertCell().textContent = seed.label === 'foreground' ? 'Primer plano' : 'Fondo'
      const cell = row.insertCell()
      const edit = document.createElement('button')
      edit.type = 'button'
      edit.className = 'nv-btn'
      edit.textContent = 'Editar'
      edit.setAttribute('aria-label', `Editar semilla ${coords.join(', ')}`)
      edit.addEventListener('click', () => {
        if (this.view === null || this.view.busy) return
        this.editingIndex = index
        this.seedX.value = String(coords[0])
        this.seedY.value = String(coords[1])
        if ('k' in seed) this.seedK.value = String(seed.k)
        this.seedLabel.value = seed.label
        this.seedSave.textContent = 'Guardar edición'
        this.seedCancel.hidden = false
        this.seedX.focus()
      })
      const remove = document.createElement('button')
      remove.type = 'button'
      remove.className = 'nv-btn'
      remove.textContent = 'Eliminar'
      remove.setAttribute('aria-label', `Eliminar semilla ${coords.join(', ')}`)
      remove.addEventListener('click', () => {
        if (this.view === null || this.view.busy) return
        const error = this.actions.removeSeed(index)
        this.message.textContent = error ?? 'Semilla eliminada.'
      })
      cell.append(edit, remove)
    }
  }
}
