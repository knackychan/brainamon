<script lang="ts">
  import { tick, untrack } from 'svelte'
  import ProcessingArtwork from '../components/ProcessingArtwork.svelte'
  import Button from '../components/ui/Button.svelte'
  import { askAbout } from '../lib/ask.svelte'
  import { live } from '../lib/events.svelte'
  import { lib, type NeedKey } from '../lib/library.svelte'
  import { jobBusy, jobBusyMsg, jobHooks, startJob, type StartOpts } from '../lib/jobs'
  import { PROCESS_ACTIONS, processingEligible, processingTargets, recommendedProcessing } from '../lib/processing'
  import { topWin } from '../lib/windows.svelte'

  const copy = {
    thumb: {
      short: 'Titles and previews', unit: 'to fetch',
      description: 'Fill in missing thumbnails, titles and captions for saved links. Videos stay on the site.',
      cost: 'Fetching uses no AI. Some sites need browser cookies.',
      replace: 'Saved thumbnails and captions may be replaced. Custom titles and creators are kept.'
    },
    describe: {
      short: 'AI summaries', unit: 'to describe',
      description: 'Summarize the saved caption, title and thumbnail. Available page text or a saved transcript can also be used. This step skips video playback and transcription.',
      cost: 'Descriptions use your AI model. Provider charges may apply.',
      replace: 'Existing AI descriptions will be replaced.'
    },
    categorize: {
      short: 'Collections and tags', unit: 'to categorize',
      description: 'Use each item’s available content to assign a collection and up to three tags.',
      cost: 'Categorizing uses your AI model. Provider charges may apply.',
      replace: 'Existing collections and tags will be replaced.'
    },
    analyze: {
      short: 'Optional video analysis', unit: 'to analyze',
      description: 'Read frames or transcribe audio from a saved video. Missing videos are downloaded first. You can add an AI report.',
      cost: 'Allow several minutes per video. Transcription and AI reports can incur charges.',
      replace: 'Previously analyzed videos will run again with your chosen options.'
    },
    index: {
      short: 'Search by meaning', unit: 'to check',
      description: 'Check for new or changed text to make items searchable by meaning. Keyword search already works.',
      cost: 'Your embeddings provider may charge for new or changed text. Unchanged text is skipped.',
      replace: ''
    }
  } satisfies Record<NeedKey, {
    short: string; unit: string; description: string; cost: string; replace: string
  }>
  const format = new Intl.NumberFormat('en-US')
  const noun = (n: number, word: string) => n === 1 ? word : word + 's'
  const unavailable = (kind: NeedKey) => kind === 'thumb' ? 'No web links in scope' : 'No videos in scope'
  const qualifier = (kind: NeedKey) => kind === 'index' ? 'to check' : 'missing'

  let { ids, from, scope, initial, close }: {
    ids: number[]; from: 'visible' | 'selection'; scope: 'visible' | 'selected' | 'chosen'; initial?: NeedKey; close: () => void
  } = $props()
  const rows = $derived(ids.flatMap(id => { const row = lib.byId.get(id); return row ? [row] : [] }))
  const recommendation = $derived(recommendedProcessing(rows))
  let chosen = $state<NeedKey>(untrack(() => initial ?? recommendedProcessing(rows) ?? 'index'))
  let rerun = $state(false)
  let pending = $state<'review' | 'note' | null>(null)
  const steps = $derived(PROCESS_ACTIONS.map(({ kind, label }) => ({
    kind, label,
    eligible: rows.filter(row => processingEligible(row, kind)).length,
    missing: processingTargets(rows, kind).length,
  })))
  const step = $derived(steps.find(action => action.kind === chosen)!)
  const targets = $derived(processingTargets(rows, chosen, rerun))
  const unit = $derived(noun(targets.length, chosen === 'analyze' ? 'video' : 'item'))
  const targetCaption = $derived(`${unit} ${copy[chosen].unit}`)
  const reviewLabel = $derived(pending === 'review' ? 'Reviewing…' : !step.eligible ? 'Unavailable'
    : targets.length ? `Review ${format.format(targets.length)} ${unit}` : 'Already complete')
  const joining = $derived(chosen === 'analyze' && live.jobs.current?.kind === 'analyze')
  const replacement = $derived(joining ? 'Previously analyzed videos will run again with the current job’s options.' : copy[chosen].replace)
  const rerunHint = $derived(!step.eligible ? unavailable(chosen) : rerun ? replacement : !step.missing
    ? 'Already complete. Turn this on to run the step again.' : 'Skip items that already have this step.')
  const blocked = $derived(jobBusy() && !joining)
  const visibleIds = $derived(new Set(lib.visIds))
  const hidden = $derived(rows.filter(row => !visibleIds.has(row.id)).length)
  const scopeIds = $derived(rows.map(row => row.id))
  const noteIds = $derived(from === 'visible' ? scopeIds.slice(0, 30) : scopeIds)
  const scopeLabel = $derived(({ visible: 'Visible', selected: 'Selected', chosen: 'Chosen' })[scope] + ' ' + noun(rows.length, 'item'))

  function select(kind: NeedKey) {
    if (pending || kind === chosen) return
    chosen = kind
    rerun = false
  }

  async function handoff(event: MouseEvent, kind: NeedKey | 'note', options: StartOpts) {
    if (pending) return
    const trigger = event.currentTarget as HTMLButtonElement
    const owner = topWin()?.n
    pending = kind === 'note' ? 'note' : 'review'
    try {
      if (await startJob(kind, options)) close()
    } finally {
      pending = null
      await tick()
      if (topWin()?.n === owner && trigger.isConnected && !trigger.disabled && document.activeElement === document.body) {
        trigger.focus()
      }
    }
  }

  function go(event: MouseEvent) {
    if (blocked || !targets.length) return
    return handoff(event, chosen, { ids: targets, force: chosen !== 'index' && rerun, from })
  }

  function synthesize(event: MouseEvent) {
    if (jobBusy() || !noteIds.length) return
    return handoff(event, 'note', { ids: noteIds, from })
  }
</script>

{#snippet progress()}
  <div class="processing-busy">
    <p>{joining ? 'These videos can join the running analysis with its current options.' : jobBusyMsg() + '.'}</p>
    <button class="text-key" type="button" onclick={() => jobHooks.openProgress?.()}>Show progress</button>
  </div>
{/snippet}

<div class="cw-body processing-body">
  <ProcessingArtwork mode="defs" />
  <header class="window-head">
    <div class="context"><ProcessingArtwork name="library" /> Library</div>
    <h1 tabindex="-1" data-autofocus>Process items</h1>
    <p>Choose one step, then review its options and cost.</p>
    <div class="scope">
      <ProcessingArtwork name="stack" />
      <div><strong>{format.format(rows.length)}</strong><span>{scopeLabel}</span></div>
    </div>
    {#if hidden}
      <span class="outside">{format.format(hidden)} {noun(hidden, 'item')} outside the current filters</span>
    {/if}
  </header>
  {#if !rows.length}
    <div class="processing-empty">
      <h2>No items in this view</h2>
      <p>Select items or change your Library filters to get started.</p>
      {#if jobBusy()}{@render progress()}{/if}
    </div>
  {:else}
    <div class="workbench">
      <fieldset class="steps" disabled={!!pending}>
        <legend>Enrich and organize</legend>
        <div class="step-list">
          {#each steps as action (action.kind)}
            {@const suggested = recommendation === action.kind}
            <label class="step-key">
              <input type="radio" name="processing-step" value={action.kind} checked={chosen === action.kind}
                disabled={!action.eligible} onchange={() => select(action.kind)} />
              <ProcessingArtwork name={action.kind} />
              <span>
                <strong>{action.label}</strong>
                <small class:suggestion={suggested}>{!action.eligible ? unavailable(action.kind) : suggested ? 'Suggested next' : copy[action.kind].short}</small>
              </span>
              {#if action.eligible}
                <span class="step-total"><b>{format.format(action.missing)}</b>{qualifier(action.kind)}</span>
              {/if}
            </label>
          {/each}
        </div>
        <label class="compact-picker">
          <span class="sr">Processing step</span>
          <select value={chosen} onchange={event => select(event.currentTarget.value as NeedKey)}>
            {#each steps as action (action.kind)}
              {@const count = action.eligible ? `${format.format(action.missing)} ${qualifier(action.kind)}` : unavailable(action.kind)}
              <option value={action.kind} disabled={!action.eligible}>
                {action.label} · {count}{recommendation === action.kind ? ' · Suggested next' : ''}
              </option>
            {/each}
          </select>
        </label>
        {#if !recommendation}
          <p class="routine-status">No routine steps are missing. {steps.some(action => action.kind === 'analyze' && action.eligible)
            ? 'You can still analyze videos or check for changed text.' : 'You can still check for changed text.'}</p>
        {/if}
      </fieldset>
      <section class="inspector" aria-labelledby="processing-step-title">
        <div class="step-display">
          <div class="display-copy">
            <h2 id="processing-step-title">{step.label}</h2>
            <p>{copy[chosen].description}</p>
          </div>
          <ProcessingArtwork mode="cards" name={chosen} />
        </div>
        <div class="run-settings">
          <div class="counts" class:single-count={chosen === 'index'}>
            <div><strong>{format.format(targets.length)}</strong><span>{targetCaption}</span></div>
            {#if chosen !== 'index'}
              <div>
                <strong>{format.format(rerun ? step.eligible - step.missing : step.eligible)}</strong>
                <span>{rerun ? 'included again' : 'eligible for this step'}</span>
              </div>
            {/if}
          </div>
          {#if chosen !== 'index'}
            <label class="rerun">
              <span><strong>Include completed items</strong><small id="processing-rerun-hint">{rerunHint}</small></span>
              <input class="switch" type="checkbox" role="switch" aria-label="Include completed items"
                aria-describedby="processing-rerun-hint" bind:checked={rerun} disabled={!!pending || !step.eligible} />
            </label>
          {/if}
          <div class="cost">
            <ProcessingArtwork name="info" />
            <p>{copy[chosen].cost}{chosen === 'index' ? '' : ' Updated text also refreshes search and may incur embeddings charges.'}</p>
          </div>
          {#if jobBusy()}{@render progress()}{/if}
          <div class="review-line">
            <Button variant="pri" disabled={blocked || !targets.length} aria-disabled={!!pending || undefined} onclick={go}>
              <span>{reviewLabel}</span><ProcessingArtwork name="arrow" />
            </Button>
          </div>
        </div>
        <span class="sr" role="status">{step.label}. {format.format(targets.length)} {targetCaption}.{jobBusy() ? ' ' + jobBusyMsg() + '.' : ''}</span>
      </section>
      <section class="use-saved" aria-labelledby="processing-saved-title">
        <h2 id="processing-saved-title">Use your saved content</h2>
        <button class="use-key" type="button" disabled={!!pending} onclick={() => { close(); askAbout(scopeIds) }}>
          <span class="tool-tile wiskit"><ProcessingArtwork mode="wiskit" /></span>
          <span><strong>Ask Wiskit</strong><small>{rows.length > 8 ? 'First 8 items in the question.' : 'Chat with sources.'} AI charges may apply.</small></span>
          <ProcessingArtwork name="right" class="go" />
        </button>
        <button class="use-key" type="button" disabled={jobBusy()} aria-disabled={!!pending || undefined} onclick={synthesize}>
          <span class="tool-tile note"><ProcessingArtwork name="note" /></span>
          <span><strong>Synthesize a note</strong><small>{noteIds.length < rows.length
            ? 'Review a topic and AI cost for the first 30 visible items.' : 'Choose a topic and review the AI cost.'}</small></span>
          <ProcessingArtwork name="right" class="go" />
        </button>
      </section>
    </div>
  {/if}
</div>
