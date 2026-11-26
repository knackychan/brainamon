<script lang="ts">
  // The rail's Jobs module: the running job without opening the progress window (kind, label, state,
  // done + failed of total, a 12-segment bar, the current step line) with Pause / Resume / Stop
  // (jobControl, as the progress window). Pinned above the rail's scroll area, so it stays in view on
  // every workspace. All of it comes from live (the SSE `job` / `job_item` events). While a job runs
  // (not paused) one thing moves: the dscan sweep in the bar's front segment, or across the whole bar
  // for a one-item job (a connections scan). Idle and paused draw nothing that moves.
  // The Google Drive backup has a DRIVE row only while it is something to watch (D14): the first backup, removing
  // phones, another long task, or a pause that waits for Resume. A small change upload stays out of it.
  import { onMount } from 'svelte'
  import { api } from '../lib/api'
  import { backupState } from '../lib/backup-state'
  import { uploadPercent } from '../lib/backup'
  import { runCmd } from '../lib/commands'
  import { JOB_SHORT, live } from '../lib/events.svelte'
  import { openSettings } from '../lib/io-commands.svelte'
  import { jobControl } from '../lib/jobs'
  import { requestLabel, reviewRequest } from '../lib/job-requests'
  import { progress } from '../lib/progress'
  import { toast } from '../lib/ui.svelte'
  import Count from '../lib/motion/Count.svelte'
  import Progress from './ui/Progress.svelte'
  import Button from './ui/Button.svelte'
  import KeyIcon from './ui/KeyIcon.svelte'

  const job = $derived(live.jobs.current)
  const last = $derived(live.jobs.last)
  const held = $derived(live.finished)
  const finishText = $derived(held ? [held.done ? `${held.done} done` : '', held.err ? `${held.err} failed` : '', held.skipped ? `${held.skipped} skipped` : ''].filter(Boolean).join(' · ') : '')
  const request = $derived(live.jobs.request?.state === 'pending' ? live.jobs.request : null)
  const n = $derived(job ? job.done + (job.skipped ?? 0) + job.err : 0)
  const lit = $derived(job && job.total ? Math.min(12, Math.floor(12 * n / job.total)) : 0)
  const paused = $derived(job?.state === 'paused')
  // the segment being filled: the one after the lit run (none when paused or full)
  const lead = $derived(paused ? -1 : lit)
  const short = (k: string) => JOB_SHORT[k] ?? k.toUpperCase()
  // the Google Drive backup (server/sync.py), shown under the jobs, and the Obsidian vault sync
  const cl = $derived(live.cloud)
  let now = $state(Date.now())
  onMount(() => { const t = setInterval(() => { now = Date.now() }, 15000); return () => clearInterval(t) })
  const backup = $derived(backupState(cl, null, now))
  const drive = $derived.by((): { row: string; step: string; pct: number | null; kind: 'paused' | 'pausing' | 'busy' | 'error'; action?: 'pause' | 'resume' } | null => {
    if (!cl?.signed_in) return null
    const task = backup.task
    if (cl.task?.kind === 'disconnect' && !cl.task.error || cl.state === 'disconnecting') return null
    if (cl.state === 'stopping') return { row: 'Pausing after the current upload request', step: '', pct: null, kind: 'pausing' }
    if (task) {
      const kind = task.kind === 'paused' ? 'paused' : task.kind === 'failed' ? 'error' : 'busy'
      const action = task.primary?.id === 'resume' ? 'resume' : task.quiet.some(a => a.id === 'pause') ? 'pause' : undefined
      return { row: `${task.title} · step ${task.step} of ${task.of}`, step: task.error || task.steps.find(s => s.state === 'active')?.label || '',
        pct: task.pct ?? null, kind, action }
    }
    if (backup.kind === 'paused') return { row: backup.hero.text, step: backup.hero.detail || '', pct: null, kind: 'paused',
      action: backup.hero.primary?.id === 'resume' ? 'resume' : undefined }
    if (!cl.last_publish && ['starting', 'publishing'].includes(cl.state)) {
      const pct = uploadPercent(cl) ?? null
      return { row: backup.hero.text, step: backup.hero.detail || '', pct, kind: 'busy', action: 'pause' }
    }
    return null
  })
  // Disconnect waits for the upload threads to end: said at once, no bar
  const mirrorMove = $derived(cl?.state === 'disconnecting' || (cl?.task?.kind === 'disconnect' && !cl.task.error) ? 'Disconnecting from Google Drive' : '')
  // the vault sync has its own On / Off (vault_running), not the mirror's
  const vaultBusy = $derived(!!cl?.vault_running && (cl.vault_state === 'syncing' || cl.vault_state === 'starting'))
  const vaultMove = $derived(cl?.vault_state === 'stopping' ? 'Stopping the vault sync' : '')
  const vp = $derived(cl && vaultBusy ? progress(cl.vault_done, cl.vault_total, cl.vault_since) : { pct: 0, left: '' })
  const seg = (pct: number) => Math.min(12, Math.floor(12 * pct / 100))
  const uploading = $derived(!!drive || vaultBusy || !!mirrorMove || !!vaultMove)

  async function call(path: 'pause' | 'resume') {
    try { await api.post(`/api/cloud/${path}`) } catch (e) { toast((e as Error).message, 'w') }
  }
</script>

{#snippet segBar(label: string, pct: number, held = false)}
  <div class="prog" role="progressbar" aria-label={label} aria-valuemin="0" aria-valuemax="100" aria-valuenow={Math.round(pct)}>
    {#each { length: 12 } as _, i (i)}<i class:lit={i < seg(pct)} class:lead={!held && i === seg(pct)}></i>{/each}
  </div>
{/snippet}

<section class="wg rjobs" class:on={!!job || uploading || !!request || !!held} class:fin={!job && !request && !!held} aria-labelledby="h-rjobs">
  <header class="wg-hd"><h2 id="h-rjobs">Jobs</h2><span class="n" role="status">{job ? (paused ? 'Paused' : 'Running') : request ? 'Pending approval' : held ? 'Done' : drive?.kind === 'paused' ? 'Paused' : drive?.kind === 'busy' || vaultBusy ? 'Uploading' : drive || mirrorMove || vaultMove ? 'Drive' : 'Idle'}</span></header>
  {#if request}
    <p class="rj-row"><b class="rj-k">PENDING</b><span class="l" title={`${request.source}: ${requestLabel(request)}`}>{requestLabel(request)}</span></p>
    <p class="rj-step">{request.source} · awaiting your approval</p>
    <div class="rj-keys"><Button onclick={reviewRequest}>Review request</Button></div>
  {/if}
  {#if held}
    <p class="rj-row rj-done"><b class="rj-k">{short(held.kind)}</b><span class="l">{held.label}</span><span class="rj-ok mo-pop">✓ {held.done + held.skipped + held.err}/{held.total}</span></p>
    <Progress label={`${held.label} finished`} done />
    <p class="rj-row rj-fin"><span class="l">{finishText}</span>{#if !job}<Button onclick={() => runCmd('progress')}>Progress</Button>{/if}</p>
  {/if}
  {#if job}
    <p class="rj-row"><b class="rj-k">{short(job.kind)}</b><span class="l">{job.label}{job.auto ? ' · auto' : ''}</span><Count class="c" value={n} fmt={v => `${v}/${job.total}`} jump={job.id} /></p>
    {#if job.total > 1}
      <div class="prog" role="progressbar" aria-label={`${job.label} progress`} aria-valuemin="0" aria-valuemax={job.total} aria-valuenow={n}>
        {#each { length: 12 } as _, i (i)}<i class:lit={i < lit} class:lead={i === lead}></i>{/each}
      </div>
    {:else}
      <!-- one long step (a connections scan, one note): no count to fill, so the scan bar runs -->
      <div class="rj-run" class:held={paused} role="progressbar" aria-label={`${job.label} running`}></div>
    {/if}
    {#if live.step}<p class="rj-step" title={live.step}>{live.step}</p>{/if}
    <div class="rj-keys">
      <Button onclick={() => jobControl(paused ? 'resume' : 'pause')}>{paused ? 'Resume' : 'Pause'}</Button>
      <Button variant="danger" onclick={() => jobControl('stop')}>Stop</Button>
      <Button onclick={() => runCmd('progress')}>Progress</Button>
    </div>
    {#if job.err}<p class="rj-err">{job.err} failed</p>{/if}
    {#if job.skipped}<p class="rj-step">{job.skipped} skipped · Nothing to describe yet: open it online once or add a note.</p>{/if}
  {:else if !request && !held}
    <p class="rj-row rj-idle"><span class="l">idle{last ? ` · last: ${short(last.kind)} ${last.done}/${last.total}${last.skipped ? `, ${last.skipped} skipped` : ''}${last.err ? `, ${last.err} failed` : ''}${last.state === 'stopped' ? ', stopped' : ''}` : ''}</span>
      {#if last}<Button onclick={() => runCmd('progress')}>Progress</Button>{/if}</p>
  {/if}
  {#if drive}
    <p class="rj-row"><b class="rj-k">DRIVE</b><span class="l">{drive.row}</span>{#if drive.pct !== null}<span class="c">{Math.round(drive.pct)}%</span>{/if}</p>
    {#if drive.pct !== null}{@render segBar(drive.row, drive.pct, drive.kind !== 'busy')}{/if}
    {#if drive.pct === null && drive.kind === 'busy'}<Progress label={drive.row} />{/if}
    {#if drive.step}<p class="rj-step">{drive.step}</p>{/if}
    {#if drive.kind !== 'pausing'}
      <div class="rj-keys">
        {#if drive.action === 'resume'}<Button onclick={() => call('resume')}><KeyIcon name="play" />Resume backup</Button>
        {:else if drive.action === 'pause'}<Button onclick={() => call('pause')}><KeyIcon name="pause" />Pause backup</Button>{/if}
        <Button onclick={() => openSettings('backup', backup.task ? 'set-s-sync-task' : 'set-s-sync-uploads')}>Progress</Button>
      </div>
    {/if}
  {/if}
  {#if mirrorMove}
    <p class="rj-row"><b class="rj-k">DRIVE</b><span class="l">{mirrorMove}</span>{#if cl?.state === 'disconnecting' && cl.total}<span class="c">{cl.done}/{cl.total}</span>{/if}</p>
  {/if}
  {#if vaultBusy && cl}
    <p class="rj-row"><b class="rj-k">VAULT</b><span class="l" title={cl.vault_step}>{cl.vault_step || 'Obsidian vault · starting'}</span>{#if cl.vault_total}<span class="c">{cl.vault_done}/{cl.vault_total} · {vp.pct}%</span>{:else if cl.vault_done}<span class="c">{cl.vault_done} files</span>{/if}</p>
    {#if cl.vault_total}{@render segBar('Obsidian vault sync', vp.pct)}
    {:else}<div class="rj-run" role="progressbar" aria-label={cl.vault_step || 'Starting Obsidian vault sync'}></div>{/if}
    {#if vp.left}<p class="rj-step">{vp.left}</p>{/if}
  {/if}
  {#if vaultMove}
    <p class="rj-row"><b class="rj-k">VAULT</b><span class="l">{vaultMove}</span></p>
  {/if}
  {#if vaultBusy || vaultMove}
    <div class="rj-keys"><Button onclick={() => openSettings('obsidian', 'set-s-sync-vault')}>Vault progress</Button></div>
  {:else if mirrorMove && !drive}
    <div class="rj-keys"><Button onclick={() => openSettings('backup', 'set-s-sync-task')}>Progress</Button></div>
  {/if}
</section>
