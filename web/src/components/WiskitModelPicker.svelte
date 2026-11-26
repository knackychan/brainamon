<script lang="ts">
  // Provider and model use the real catalog, including the selected provider's key status.
  import type { Snippet } from 'svelte'
  import type { ModelChoice, ModelView } from '../lib/setup'
  import Label from './ui/Label.svelte'
  let { catalog, choice = $bindable(), saved, children }: { catalog: ModelView; choice: ModelChoice; saved: ModelChoice; children?: Snippet } = $props()
  function changeProvider() {
    choice = { provider: choice.provider, model: catalog.models[choice.provider]?.[0]?.id ?? '' }
  }
</script>

<div class="set-field">
  <Label for="set-s-models-provider" id="set-s-models-wiskit" tabindex={-1}>Wiskit provider{#if choice.provider !== saved.provider}<small class="set-draft">Unsaved</small>{/if}{@render children?.()}</Label>
  <div>
    <select class="inp" id="set-s-models-provider" bind:value={choice.provider} onchange={changeProvider} aria-label="Wiskit provider">
      {#each catalog.providers as p (p.id)}
        <option value={p.id} disabled={!p.has_key && p.id !== choice.provider}>{p.label}{p.has_key ? '' : ' (no key)'}</option>
      {/each}
    </select>
  </div>
</div>
<div class="set-field">
  <Label for="set-s-models-model">Wiskit model{#if choice.model !== saved.model}<small class="set-draft">Unsaved</small>{/if}</Label>
  <div>
    <select class="inp" id="set-s-models-model" bind:value={choice.model} aria-label="Wiskit model">
      {#each catalog.models[choice.provider] ?? [] as m (m.id)}<option value={m.id}>{m.label}</option>{/each}
    </select>
  </div>
</div>
