<script lang="ts">
  import type { ActId, BackupState } from '../lib/backup-state'
  import Button from './ui/Button.svelte'
  import KeyIcon from './ui/KeyIcon.svelte'
  const uid = $props.id()
  let { state, last = '', onaction, onsettings, reason = '', allowAction = true }: {
    state: BackupState; last?: string; onaction: (id: ActId) => void; onsettings?: () => void; reason?: string; allowAction?: boolean
  } = $props()
  const why = $derived(reason || state.hero.primary?.why || '')
  const headlines: Record<string, string> = {
    paused: 'Your backup is paused.',
    'paused-task': 'Your backup is paused.',
    'not-connected': 'Your library is on this PC.',
    'not-configured': 'Your library is on this PC.',
    safe: 'Your library is backed up.',
    'sign-in-expired': 'Reconnect Google Drive.',
    'first-backup': 'Your library is backing up.',
    'backing-up': 'Your library is backing up.',
  }
  const headline = $derived(headlines[state.id] || state.hero.text)
</script>

<section class="set-backup-hero" aria-label="Library backup status">
  <div class="set-hero-copy">
    <span class="set-signal"><i class:attention={state.kind === 'paused' || state.kind === 'failed'}></i>{state.rows.account.kind === 'empty' ? 'Local library' : 'Google Drive backup'}</span>
    <h3 aria-live="polite" aria-atomic="true">{headline}</h3>
    {#if headline !== state.hero.text && !['not-connected', 'not-configured'].includes(state.id)}<p>{state.hero.text}</p>{/if}
    {#if state.hero.detail}<p>{state.hero.detail}</p>{/if}
    {#if state.hero.alert}<p role="alert">{state.hero.alert}</p>{/if}
    {#if state.blocked}<p role="status">{state.blocked}</p>{/if}
    {#if why}<p id={`${uid}-why`}>{why}</p>{/if}
    <div class="set-hero-actions">
      {#if allowAction && state.hero.primary && !state.task?.primary}<Button variant="pri" size="sm" disabled={!!why} aria-describedby={why ? `${uid}-why` : undefined} onclick={() => onaction(state.hero.primary!.id)}>{#if state.hero.primary.icon}<KeyIcon name={state.hero.primary.icon} />{/if}{state.hero.primary.label}</Button>{/if}
      {#if onsettings}<button type="button" class="set-hero-link" onclick={onsettings}>Backup settings</button>{/if}
    </div>
    {#if last}<small>Last successful backup: {last}</small>{/if}
  </div>
    <svg class="set-desk-art" viewBox="0 0 270 164" fill="none" aria-hidden="true">
      <defs>
        <filter id={`${uid}-wiskit`} color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -3 4 -4 0 6"/></filter>
        <pattern id={`${uid}-keys`} width="8" height="6" patternUnits="userSpaceOnUse"><rect x="1" y="1" width="6" height="3.5" fill="#888b79"/><path d="M1 1h5" stroke="#ffffda"/></pattern>
        <pattern id={`${uid}-scan`} width="6" height="4" patternUnits="userSpaceOnUse"><path d="M0 3.5h6" stroke="#9ae8bd" opacity=".12"/></pattern>
      </defs>
      <g stroke="#afd8ac" opacity=".32" stroke-linecap="square">
        <path d="m6 130 69 21 153-37 35 9M29 114l125 37 109-27M162 12v6m-3-3h6M50 77v6m-3-3h6M239 88v6m-3-3h6M70 34v4m-2-2h4"/>
      </g>
      <path fill="#104f46" d="m18 124 77 27 149-35-79-25z"/>
      <!-- A desktop and its copy in Drive. The screen glyph changes with the backup state. -->
      <g stroke="#182d29" stroke-width="2.4" stroke-linejoin="round">
        <path fill="#e4ddbd" d="m77 101 82-19 28 7v12l-82 23-28-10z"/>
        <path fill="#acae96" d="m77 101 28 8 82-20v12l-82 23-28-10z"/>
        <path fill="#e7e0c1" d="m77 101 28 8v15l-28-10z"/>
        <path fill="#c7c6a8" d="m78 42 11-8 62-12 29 9 4 5v56l-8 7-65 16-33-11z"/>
        <path fill="#f8efd0" d="m78 42 65-15 29 8-64 16z"/>
        <path fill="#989c85" d="m148 34 22-5 10 2 4 5v56l-6 5-26 7z"/>
        <path fill="#e5dfbf" d="m76 40 73-17 6 4v64l-5 7-72 16-5-4V46z"/>
        <path fill="#a8ad95" d="m82 46 64-15v47l-64 15z"/>
        <path fill="#164f46" d="m86 49 56-13v38L86 87z"/>
        <path fill={`url(#${uid}-scan)`} stroke="none" d="m86 49 56-13v38L86 87z"/>
        <g transform="matrix(1,-.23,0,1,88,50)" stroke="none">
          <path fill="#9dd8ad" d="M9 6h12l4 4h13v3H9z"/>
          <path fill="#d3eabb" d="M8 13h31l-3 15H6z"/>
          <path fill="#396c59" d="M23 17h3v7h-3zm5 0h3v7h-3z" class:art-hidden={state.kind !== 'paused'}/>
          <path fill="#396c59" d="m20 20 3 3 6-7 2 2-8 9-5-5z" class:art-hidden={state.kind === 'paused'}/>
        </g>
        <path d="m85 99 17-4m-17 8 12-3m62-51 15-4m-15 8 15-4m-15 8 15-4m-15 8 15-4" stroke="#737965" stroke-width="2.1"/>
        <path d="m131 92 12-3" stroke-width="3"/>
        <path d="m144 86 3-.8" stroke="#eed059" stroke-width="3"/>
        <path fill="#eae6ce" d="m42 119 61-15 27 12-1 5-62 16-27-12z"/>
        <path fill="#b3b59b" d="m40 124 27 8 63-16-1 5-62 16-27-12z"/>
        <path fill={`url(#${uid}-keys)`} stroke="none" transform="matrix(.9,-.22,.85,.32,48,120)" d="M0 0h60v20H0z"/>
        <path d="m140 115 12-3q9-2 5-10" stroke="#ced5b4" stroke-width="1.5"/>
        <path fill="#dbdcc0" d="m137 113 7-2 8 2v5l-8 3-9-3v-3z"/>
      </g>
      <path d="m188 72 17-4v-9l12-3" stroke="#c9dfb6" stroke-width="2" stroke-dasharray="3 4"/>
      <svg x="15" y="84" width="58" height="34" viewBox="23 26 52 30"><image href="/wiskit/sheet.png" width="672" height="392" filter={`url(#${uid}-wiskit)`} style="image-rendering:pixelated" /></svg>
      <g transform="translate(216 31)" stroke="#1b3833" stroke-linejoin="round" stroke-width="2.25">
        <path fill="#6ea795" d="M0 21v-7l4-4 4-1V5l5-4 7-1 5 3 3 5 4-1 6 4v9l-5 4-28 6z"/>
        <path fill="#c4ddbc" d="M-3 18v-7l4-4 5-1V2l5-4 7-1 5 3 3 5 4-1 6 4v9l-5 4-28 6z"/>
      </g>
    </svg>
</section>
