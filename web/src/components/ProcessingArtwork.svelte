<script lang="ts">
  import type { NeedKey } from '../lib/library.svelte'

  type Glyph = NeedKey | 'library' | 'stack' | 'note' | 'info' | 'arrow' | 'right'
  let { name, mode = 'glyph', class: cls }: {
    name?: Glyph; mode?: 'glyph' | 'cards' | 'wiskit' | 'defs'; class?: string
  } = $props()
</script>

{#if mode === 'defs'}
  <svg width="0" height="0" style="position:absolute" aria-hidden="true">
    <defs>
      <filter id="processing-wiskit-key" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -3 4 -4 0 6"/></filter>
      <symbol id="processing-library" viewBox="0 0 24 24"><path d="M3 5h4v14H3zm6 0h4v14H9zm6 1 4-1 3 13-4 1z"/></symbol>
      <symbol id="processing-stack" viewBox="0 0 24 24"><path d="m2 8 10-5 10 5-10 5zm1 5 9 4 9-4m-18 5 9 4 9-4"/></symbol>
      <symbol id="processing-thumb" viewBox="0 0 24 24"><path d="M10 7l2-2a5 5 0 0 1 7 7l-3 3m-2 2-2 2a5 5 0 0 1-7-7l3-3m1 6 6-6"/></symbol>
      <symbol id="processing-describe" viewBox="0 0 24 24"><path d="M4 4h16v13H9l-5 4zm4 5h8m-8 4h5"/></symbol>
      <symbol id="processing-categorize" viewBox="0 0 24 24"><path d="M3 6h7l2 3h9v11H3zM7 5V3h6l2 3h4"/></symbol>
      <symbol id="processing-analyze" viewBox="0 0 24 24"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m10 8 6 4-6 4z"/></symbol>
      <symbol id="processing-index" viewBox="0 0 24 24"><circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/></symbol>
      <symbol id="processing-note" viewBox="0 0 24 24"><path d="M5 2h11l4 4v15H5zM15 2v5h5M8 11h9m-9 4h6"/></symbol>
      <symbol id="processing-info" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.4"/></symbol>
      <symbol id="processing-arrow" viewBox="0 0 24 24"><path d="M4 12h15m-6-6 6 6-6 6"/></symbol>
      <symbol id="processing-right" viewBox="0 0 24 24"><path d="m9 5 7 7-7 7"/></symbol>
    </defs>
  </svg>
{:else if mode === 'cards'}
  <svg class="card-art" viewBox="0 0 210 150" aria-hidden="true">
    <g stroke="#9bceb1" fill="none" opacity=".42" stroke-linecap="square">
      <path d="m8 120 72 16 104-18m-160 9 71 15 100-19M15 66h6m-3-3v6m167-44h8m-4-4v8m3 75h6m-3-3v6"/>
    </g>
    <g stroke="#203832" stroke-width="2.5" stroke-linejoin="round">
      <g transform="translate(70 23) rotate(12 42 46)">
        <rect width="86" height="91" rx="6" fill="#b8b0c9"/><path d="M12 14h50m-50 8h37" stroke="#635c76"/>
      </g>
      <g transform="translate(51 26) rotate(2 48 46)">
        <rect width="93" height="94" rx="6" fill="#eab696"/><path d="M11 13h55m-55 7h33" stroke="#936a58"/>
      </g>
      <g transform="translate(33 30) rotate(-9 49 48)">
        <rect x="2" y="3" width="100" height="94" rx="6" fill="#557769"/>
        <rect width="100" height="94" rx="6" fill="#f5efdc"/>
        <rect x="8" y="8" width="84" height="51" rx="3" fill="#b9dcd1"/>
        <circle cx="71" cy="21" r="6" fill="#ffda71" stroke="none"/>
        <path d="m9 45 18-18 15 16 12-10 21 25H9z" fill="#48907f" stroke="none"/>
        <path d="m30 58 27-32 24 24 10-6v13z" fill="#286751" stroke="none"/>
        <path d="M10 70h54m-54 9h39" stroke="#536b61" stroke-width="4"/>
        <path d="M10 85h24" stroke="#afb5a5" stroke-width="2"/>
      </g>
      <g transform="translate(124 83) rotate(6 18 18)">
        <rect x="1" y="3" width="40" height="40" rx="8" fill="#354c40"/>
        <rect width="40" height="40" rx="8" fill="#ffda71"/>
        <svg x="8" y="8" width="24" height="24" viewBox="0 0 24 24" class="art-glyph"><use href={`#processing-${name}`}/></svg>
      </g>
    </g>
  </svg>
{:else if mode === 'wiskit'}
  <svg viewBox="23 26 52 30" aria-hidden="true">
    <image href="/wiskit/sheet.png" width="672" height="392" filter="url(#processing-wiskit-key)" style="image-rendering:pixelated" />
  </svg>
{:else}
  <svg class={['icon', cls]} viewBox="0 0 24 24" aria-hidden="true"><use href={`#processing-${name}`} /></svg>
{/if}
