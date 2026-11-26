<script lang="ts">
  import type { Site } from '../lib/onboarding'
  let { site }: { site: Site } = $props()
</script>

<div class="scraper-art" data-site={site} aria-hidden="true">
  <div class="art-shadow"></div>
  <div class="folder-back"></div>
  <div class="sheet back-sheet"></div>
  <div class="sheet source-sheet">
    <span class="print-mark"><img src={`/scrapers/logos/${site}.svg`} alt="" /></span><i></i><i></i>
  </div>
  <div class="folder-front"><b></b><i></i></div>
</div>
