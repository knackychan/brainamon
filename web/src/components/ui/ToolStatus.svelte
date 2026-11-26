<script lang="ts">
  // Settings shows the written state beside each name. Setup uses the compact chip, with the state
  // available to screen readers. Each group announces changes in its own status line.
  let { state, name = '' }: { state: string; name?: string } = $props()
  const labels: Record<string, string> = { checking: 'Checking…', ready: 'Ready', missing: 'Not set up', older: 'Update needed', failed: 'Needs attention', installing: 'Installing…', off: 'Not set up' }
  const mark = $derived(state === 'ready' ? '✓' : state === 'checking' || state === 'installing' ? '…' : state === 'missing' || state === 'off' ? '○' : '!')
  const text = $derived(labels[state] ?? 'Needs attention')
  const attention = $derived(mark === '!')
</script>
<span class="tool-status" class:ready={state === 'ready'} class:pending={state === 'checking' || state === 'installing'} class:attention>
  <span class="tool-status-mark" aria-hidden="true">{mark}</span>
  {#if name}<span class="tool-status-name">{name}</span>{/if}
  <span class="tool-status-text" class:sr={!!name && !attention}>{text}</span>
</span>
