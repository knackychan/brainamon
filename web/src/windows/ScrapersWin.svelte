<script module lang="ts">
  // Keep a closed window's watcher cleanup ahead of any new window's watcher start.
  let watcherQueue: Promise<unknown> = Promise.resolve()
  function withWatcher<T>(run: () => Promise<T>): Promise<T> {
    const next = watcherQueue.then(run, run)
    watcherQueue = next
    return next
  }
</script>

<script lang="ts">
  import { onMount, tick, untrack } from 'svelte'
  import { api } from '../lib/api'
  import { live, on, type JobsState, type JobSnap, type ScrapeEvent } from '../lib/events.svelte'
  import { jobBusyMsg, jobHooks } from '../lib/jobs'
  import { openImport, openImportRecovery, openSettings } from '../lib/io-commands.svelte'
  import ImportSetup from '../components/ImportSetup.svelte'
  import ScraperArtwork from '../components/ScraperArtwork.svelte'
  import ScrapeTray from '../components/ScrapeTray.svelte'
  import WinBody from '../components/ui/WinBody.svelte'
  import { isSite, scrapeGuide, SITE_NAME, type Site } from '../lib/onboarding'
  import { browserLine } from '../lib/settings-lines'
  import type { BrowserProbe, ToolsView } from '../lib/setup'
  import { toast, setWS } from '../lib/ui.svelte'
  import { clearFilters, setFilter, clearSel, toggleSel } from '../lib/library.svelte'
  import { idleTray, startScan, readCount, imported, played, type Tray } from '../lib/scrape-tray'
  import { confirmWin } from '../lib/windows.svelte'

  let { close, focus = '' }: { close: () => void; focus?: string } = $props()
  const sites: Site[] = ['facebook', 'instagram', 'threads', 'youtube', 'reddit']
  type Method = 'automatic' | 'manual' | 'playlist' | 'file'
  type Run = { site: Site; method: 'automatic' | 'playlist'; remove: boolean; folder: string; job: number }
  type FileOutcome = { name: string; folder: string; site?: Site; job?: number; stage: NonNullable<ScrapeEvent['file']>['stage']; backupFailed?: boolean; tray?: Tray }
  type Panel = { title: string; reason: string; label: string; run?: () => void; extra?: string; alternate?: () => void }
  interface Registry { platforms: { key: Site; label: string }[]; playwright: { key: Site }[]; watching: boolean; dir: string }
  let site = $state<Site>(untrack(() => isSite(focus) ? focus : 'instagram'))
  let mode = $state<Method>(untrack(() => isSite(focus) ? 'manual' : 'automatic'))
  const methods = $derived<Method[]>(site === 'youtube' ? ['playlist', 'manual', 'file'] : ['automatic', 'manual', 'file'])
  const names = { automatic: 'Automatic', manual: 'Manual Scraping', playlist: 'Playlist link', file: 'Import CSV' }
  const icons = {
    automatic: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM3 8h18m-16-2h1m2 0h1',
    manual: 'm7 7-5 5 5 5m10-10 5 5-5 5m-4-13-3 16',
    playlist: 'M3 6h15M3 11h12M3 16h7m4-2 7 4-7 4z',
    file: 'M5 2h9l5 5v15H5zM14 2v6h5M8 12h8m-8 4h8',
  }
  let registry = $state<Registry | null>(null), registryError = $state('')
  let tools = $state<ToolsView | null>(null), toolsError = $state('')
  let probe = $state<BrowserProbe>({ runtime: null, checking: true, doing: '', error: '' })
  let setup: ImportSetup | undefined = $state()
  let toolDetails: HTMLDetailsElement | undefined = $state(), guideDetails: HTMLDetailsElement | undefined = $state()
  let body: HTMLDivElement | undefined = $state()
  let narrow = $state(false)
  let unsave = $state(false), remember = $state(false), stopAt = $state('')
  let igUser = $state(loadUsername()), playlistUrl = $state('')
  let starting = $state(false), stopping = $state<number | null>(null)
  let error = $state(''), dir = $state(''), watching = $state(false)
  let operation = $state<Run | null>(null)
  let ended = $state<JobSnap | null>(null)
  let submitted = $state<JobSnap | null>(null)
  let manual = $state<{ site: Site; step: 'watch' | 'open' | 'done'; open: boolean } | null>(null)
  let outcomes = $state<FileOutcome[]>([])
  let progress = $state<Record<number, { phase?: ScrapeEvent['phase']; tray: Tray; error?: string }>>({})
  let lines = $state<{ text: string; color: string }[]>([])
  let disposed = false
  let ownsWatcher = false

  const auto = $derived(mode === 'automatic')
  const scan = $derived(auto || mode === 'manual')
  const currentJob = $derived(live.jobs.current ?? submitted)
  const active = $derived(currentJob?.kind === 'scrape' || currentJob?.kind === 'youtube_playlist' ? currentJob : null)
  const activeMode = $derived(active?.kind === 'youtube_playlist' ? 'playlist' : 'automatic')
  const activeSite = $derived(active && operation?.job === active.id ? operation.site : active ? progress[active.id]?.tray.site || null : null)
  const showingRun = $derived(!!active && mode === activeMode && (!activeSite || activeSite === site))
  const busy = $derived(starting || !!currentJob)
  const name = $derived(SITE_NAME[site])
  const canRemove = $derived(auto ? ['facebook', 'instagram', 'reddit'].includes(site) : mode === 'manual' && site === 'facebook')
  const selectedRun = $derived(operation?.site === site && operation.method === mode ? operation : null)
  const terminal = $derived(selectedRun && ended?.id === selectedRun.job ? ended : null)
  const removeHint = $derived(!canRemove ? site === 'threads' ? 'Threads keeps your saved posts with either method.' :
    'Manual Scraping keeps your saves. Automatic also offers removal.' :
    'Off keeps your saves. ' + (site === 'facebook' ? mode === 'manual' ? 'On asks you to verify each batch CSV before removal.' :
      'On writes a recovery CSV before removing each batch from Facebook Saved.' :
      'On removes collected posts after CSV export, even if library import fails.'))
  const browserStatus = $derived(browserLine(probe))
  const manualAvailable = $derived(registry?.platforms.some(p => p.key === site))
  const autoAvailable = $derived(registry?.playwright.some(p => p.key === site))
  const ytdlp = $derived(tools?.tools.some(t => t.name === 'yt-dlp' && t.found))
  const openScan = $derived(`Open ${name} & scan`)
  const folder = $derived(dir || 'Downloads')
  const urlValid = $derived(validPlaylist(playlistUrl))
  const panel = $derived(describe())
  const methodHints = $derived({
    automatic: registryError ? 'Platform check failed' : probe.checking || !registry ? 'Checking tools' : probe.doing || probe.runtime?.state === 'installing'
      ? 'Installing tools' : !autoAvailable ? 'Worker unavailable' : probe.runtime?.state === 'ready' ? 'Browser tools ready' : 'Needs browser tools',
    manual: registry && !manualAvailable ? 'Script unavailable' : 'Use your browser',
    playlist: tools && !ytdlp ? 'Needs yt-dlp' : 'Use a playlist URL',
    file: 'Use an exported file',
  })

  function loadUsername() {
    try { return localStorage.getItem('cm.scrapers.igUser') ?? '' } catch { return '' }
  }
  $effect(() => { try { localStorage.setItem('cm.scrapers.igUser', igUser.trim()) } catch { /* private mode */ } })

  function chooseSite(next: Site) {
    if (next === site) return
    site = next; mode = next === 'youtube' ? 'playlist' : 'automatic'
    unsave = false; remember = false; stopAt = ''; error = ''
  }
  function chooseMethod(next: Method) {
    if (next === mode) return
    mode = next; unsave = false; error = ''
  }
  function newImport() {
    operation = null; ended = null; error = ''
  }
  function returnToRun() {
    if (activeSite && isSite(activeSite)) chooseSite(activeSite)
    else if (activeMode === 'playlist') chooseSite('youtube')
    else if (site === 'youtube') chooseSite('instagram')
    chooseMethod(activeMode)
    tick().then(() => body?.querySelector<HTMLElement>('#scraper-state')?.focus())
  }

  function validPlaylist(value: string) {
    try {
      const url = new URL(value.trim())
      const ids = url.searchParams.getAll('list').filter(Boolean)
      return /^https?:$/.test(url.protocol) && ['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'].includes(url.hostname) &&
        !url.username && !url.password && ['', '80', '443'].includes(url.port) && ['/playlist', '/watch'].includes(url.pathname) &&
        ids.length === 1 && /^[\w-]{2,128}$/.test(ids[0])
    } catch { return false }
  }

  function out(text: string, color = '') {
    lines = [...lines.slice(-499), { text, color }]
  }
  function failed(message: string) {
    if (!disposed) { error = message; out(message, 'r') }
  }
  async function loadRegistry() {
    registryError = ''
    try {
      const data = await api.get<Registry>('/api/scrapers')
      registry = data
      if (!ownsWatcher) { dir = data.dir; watching = data.watching }
    } catch (e) { registryError = (e as Error).message }
  }
  async function loadTools() {
    toolsError = ''
    try { tools = await api.get<ToolsView>('/api/settings/tools') }
    catch (e) { toolsError = (e as Error).message; tools = null }
  }
  $effect(() => { if (mode === 'playlist' && !untrack(() => tools)) untrack(loadTools) })

  function onScrape(event: ScrapeEvent) {
    if (event.line) out(event.line, event.c)
    const id = event.job
    if (id !== undefined && (event.phase || typeof event.read === 'number')) {
      const p = progress[id] ?? { tray: startScan(event.site || '') }
      progress[id] = {
        ...p, phase: event.phase ?? p.phase,
        tray: typeof event.read === 'number' ? readCount(p.tray, event.read) : p.tray,
      }
    }
    if (event.file || event.imported) {
      const name = event.file?.name || (id !== undefined ? 'Playlist CSV' : 'Watched CSV')
      const index = outcomes.findIndex(o => o.name === name && o.job === id)
      const previous = index >= 0 && event.file?.stage !== 'reading' ? outcomes[index] : undefined
      const next: FileOutcome = {
        ...previous, name, job: id, site: event.site ?? previous?.site, folder: previous?.folder ?? (id === undefined ? folder : 'data/scrapes'),
        stage: event.file?.stage ?? 'imported',
        backupFailed: event.file?.stage === 'backup_failed' || previous?.backupFailed,
      }
      if (event.imported) next.tray = imported(idleTray(event.site || ''), event.imported)
      if (index >= 0) outcomes[index] = next
      else outcomes = [next, ...outcomes].slice(0, 8)
    }
  }

  function settleJob(jobs: JobsState) {
    if (jobs.last && jobs.last.id === operation?.job) ended = jobs.last
    if (jobs.last?.id === submitted?.id || jobs.current) submitted = null
  }

  onMount(() => {
    loadRegistry()
    const query = matchMedia('(max-width: 560px)')
    let focusedPicker = false
    function resize() {
      const restore = focusedPicker && query.matches !== narrow
      narrow = query.matches
      if (restore) tick().then(() => body?.querySelector<HTMLElement>(narrow ? '#scraper-site' : 'input[name="scraper-site"]:checked')?.focus())
    }
    function trackFocus(event: FocusEvent) {
      focusedPicker = event.target instanceof Element && !!event.target.closest('.scrapers-win .source-band')
    }
    resize()
    document.addEventListener('focusin', trackFocus)
    query.addEventListener('change', resize)
    const offs = [
      on('scrape', onScrape),
      on('video_tools', () => { if (mode === 'playlist') loadTools() }),
      on('settings_changed', () => { loadRegistry(); if (mode === 'playlist') loadTools() }),
      on('job', settleJob),
      on('hello', ({ jobs }: { jobs: JobsState }) => settleJob(jobs)),
      on('job_item', (event: { job: number; state: string; error?: string }) => {
        if (event.state !== 'error' || !event.error || event.error === 'Stopped.') return
        if (event.job !== active?.id && event.job !== operation?.job && !starting) return
        const p = progress[event.job] ?? { tray: startScan('') }
        progress[event.job] = { ...p, error: event.error }
        out(event.error, 'r')
      }),
    ]
    return () => {
      disposed = true
      offs.forEach(off => off())
      document.removeEventListener('focusin', trackFocus)
      query.removeEventListener('change', resize)
      const id = !starting || operation?.job === active?.id ? active?.id : undefined
      if (id !== undefined && stopping !== id) stopJob(id).catch(() => {})
      withWatcher(async () => { if (ownsWatcher || watching) await api.post('/api/scrapers/watch', { on: false }) }).catch(() => {})
    }
  })

  function reveal(details: HTMLDetailsElement | undefined) {
    if (!details) return
    details.open = true
    details.querySelector('summary')?.focus()
  }
  async function install() {
    const ok = await confirmWin({ title: 'Install browser tools?', msg: 'Download about 540 MiB of Playwright and Chromium for automatic scans.', detail: 'Allow 2 GiB of free space during installation.', ok: 'Install tools' })
    if (ok && !disposed) {
      reveal(toolDetails)
      await setup?.act('install')
    }
  }
  function confirmRemoval(platform: Site, method: Method, remove: boolean) {
    if (!remove) return true
    const timing = platform === 'facebook' ? method === 'manual'
      ? 'The browser script asks you to verify each downloaded batch CSV before removing that batch.'
      : 'Each batch is written to a cumulative recovery CSV before its posts are removed.'
      : 'Collected posts are removed after the completed CSV is written.'
    return confirmWin({ title: 'Unsave after export?', msg: `Remove exported posts from your original ${SITE_NAME[platform]} Saved account?`,
      detail: `${timing} Keep the CSV until import succeeds. Earlier removals persist if you stop later.`, ok: 'Continue', danger: true })
  }
  async function watch() {
    if (disposed) return
    ownsWatcher = true
    const r = await api.post<{ watching: boolean; dir: string }>('/api/scrapers/watch', { on: true })
    if (!r.watching) throw new Error('The watcher did not start.')
    watching = r.watching; dir = r.dir
  }
  async function finishManual(handoff: NonNullable<typeof manual>) {
    if (handoff.step === 'watch') {
      try { await withWatcher(watch) }
      catch (e) { failed(`Could not watch for the CSV. ${(e as Error).message}`); return }
      handoff = { ...handoff, step: handoff.open ? 'open' : 'done' }
      manual = handoff
    }
    if (disposed) return
    if (handoff.step === 'open') {
      try { await api.post(`/api/scrapers/${handoff.site}/open`) }
      catch (e) { failed(`Could not open ${SITE_NAME[handoff.site]}. ${(e as Error).message}`); return }
      manual = { ...handoff, step: 'done' }
    }
    out(`${SITE_NAME[handoff.site]} script copied to clipboard.`, 'a')
  }
  async function launch(openPage = true, retry = false) {
    if (busy || !manualAvailable) return
    const platform = site, remove = canRemove && unsave, stop = stopAt.trim()
    const handoff = manual
    starting = true; error = ''
    try {
      if (retry && handoff?.site === platform) { await finishManual(handoff); return }
      if (!(await confirmRemoval(platform, 'manual', remove)) || disposed) return
      const query = new URLSearchParams({ stop_at: stop, unsave: String(remove) })
      const response = await fetch(`/api/scrapers/${platform}.js?${query}`)
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || response.statusText)
      const script = await response.text()
      if (disposed) return
      try { await navigator.clipboard.writeText(script) }
      catch (e) { failed(`Could not write to the clipboard. ${(e as Error).message}`); return }
      if (disposed) return
      const copy = { site: platform, step: 'watch' as const, open: openPage }
      manual = copy
      await finishManual(copy)
    } catch (e) { failed(`Could not prepare the script. ${(e as Error).message}`) }
    finally { starting = false }
  }

  const stopJob = (id: number) => api.post<JobsState>('/api/jobs/stop', { id })
  async function stopActive() {
    const id = active?.id
    if (id === undefined || stopping === id) return
    stopping = id; error = ''
    try { await stopJob(id) }
    catch (e) { stopping = null; failed((e as Error).message) }
  }
  function acceptRun(job: JobSnap, origin: Omit<Run, 'job'>) {
    if (!job.id) return
    operation = { ...origin, job: job.id }
    ended = live.jobs.last?.id === job.id ? live.jobs.last : job.state === 'running' || job.state === 'paused' ? null : job
    if (!ended && !live.jobs.current) submitted = job
  }
  async function startPw() {
    if (busy || !autoAvailable || probe.checking || probe.doing || probe.error || probe.runtime?.state !== 'ready') return
    const platform = site, remove = canRemove && unsave, stop = stopAt.trim(), keep = remember, username = igUser.trim()
    const sourceFolder = folder
    starting = true; error = ''
    try {
      if (!(await confirmRemoval(platform, 'automatic', remove)) || disposed) return
      await withWatcher(async () => {
        if (disposed) return
        ownsWatcher = true
        const job = await api.post<JobSnap>('/api/scrapers/playwright', { platform, stop_at: stop, unsave: remove,
          unsave_confirmed: remove, remember: keep, ...(platform === 'instagram' ? { username } : {}) })
        if (disposed) { if (job.id) await stopJob(job.id); return }
        acceptRun(job, { site: platform, method: 'automatic', remove, folder: sourceFolder })
        if (!ended) {
          try {
            await watch()
            if (operation && operation.job === job.id) operation.folder = folder
          } catch (e) { failed(`Could not watch for the CSV. ${(e as Error).message}`) }
        }
      })
    } catch (e) { failed((e as Error).message) }
    finally { starting = false }
  }
  async function startPlaylist() {
    if (busy || !ytdlp || !urlValid) return
    const url = playlistUrl.trim()
    starting = true; error = ''
    try {
      const job = await api.post<JobSnap>('/api/import/youtube-playlist', { url })
      if (disposed) { if (job.id) await stopJob(job.id); return }
      acceptRun(job, { site: 'youtube', method: 'playlist', remove: false, folder: 'data/scrapes' })
    } catch (e) { failed((e as Error).message) }
    finally { starting = false }
  }
  async function showImported(result: NonNullable<Tray['result']>) {
    if (active) {
      const ok = await confirmWin({ title: 'Stop and show in Library?', msg: 'Closing Scrapers stops the import and stops watching for new CSVs.',
        detail: 'Completed exports stay on this PC. Removals already made in your account still apply.', ok: 'Stop and show in Library' })
      if (!ok || disposed) return
    }
    clearFilters(); setFilter('sort', 'new'); clearSel()
    for (const id of result.ids) toggleSel(id, true)
    setWS('lib'); close()
    await tick()
    document.getElementById('board')?.scrollTo({ top: 0 })
    toast(`Selected the ${result.added} new items`)
  }

  function describe(): Panel {
    if (showingRun && active) {
      const p = progress[active.id], read = p?.tray.read
      const playlist = activeMode === 'playlist'
      const label = playlist ? 'Stop playlist import' : 'Stop scan'
      if (stopping === active.id) return { title: playlist ? 'Stopping playlist import' : 'Stopping the scan',
        reason: 'Waiting for the helper to close. Any completed export stays on this PC.', label: 'Stopping…' }
      const phase = p?.phase
      const titles = { browser: 'Waiting for the browser', login: 'Finish signing in', saved: 'Opening Saved',
        collecting: 'Scanning saved posts', reading: 'Reading playlist links' }
      const reasons = { browser: 'Sign in if asked in the separate browser window. Keep Scrapers open while the helper runs.',
        login: 'Complete sign-in, 2FA or CAPTCHA in the separate browser. The scan continues when Saved opens.',
        saved: 'If Saved does not open, choose it in the separate browser.',
        collecting: 'The library count appears after the exported CSV is imported.',
        reading: 'The CSV is written once the playlist has been read. Stopping can discard the unfinished list.' }
      const stage = phase ?? (playlist ? 'reading' : 'browser')
      return { title: read == null ? titles[stage] : `${read.toLocaleString()} ${playlist ? 'video links' : 'posts'} read`,
        reason: reasons[stage], label, run: stopActive }
    }
    if (mode === 'file') return { title: 'Use a saved file',
      reason: 'Open the file importer to choose a scraper CSV from this PC. Existing links are skipped. This leaves your original account untouched.',
      label: 'Choose CSV file', run: openImport }
    if (active) return { title: 'Another import is running', reason: `${active.label} is in progress. You can still use Import CSV.`,
      label: 'Return to active import', run: returnToRun }
    if (currentJob) return { title: 'Another job is running', reason: `${jobBusyMsg()}. You can still import a saved file.`,
      label: 'Show progress', run: () => jobHooks.openProgress?.() }
    if (starting) return { title: 'Preparing the import…', reason: 'Keep Scrapers open while the request completes.', label: 'Preparing…' }
    if (terminal && selectedRun) {
      const playlist = selectedRun.method === 'playlist'
      const title = terminal.state === 'stopped' ? playlist ? 'Playlist import stopped' : 'Scan stopped'
        : terminal.err ? 'Import ended with an error' : playlist ? 'Playlist import finished' :
          outcomes.length ? 'Scan finished' : 'Waiting for the exported CSV'
      const recovery = selectedRun.site === 'facebook' && selectedRun.remove
        ? ` Check ${selectedRun.folder} / pending / facebook-<run> for any completed batch CSV. Earlier removals still apply.` : ''
      const reason = (progress[terminal.id]?.error ? `${progress[terminal.id].error} ` : '') + (playlist
        ? 'If a playlist CSV was written, it is in data/scrapes.'
        : terminal.state === 'stopped' || terminal.err
          ? `Any CSV already written stays in ${selectedRun.folder}. Posts only read before stopping may have no file yet.${recovery}`
          : `Keep Scrapers open while it watches ${folder} for the CSV. Watched files appear below.`)
      return { title, reason, label: 'Start another import', run: newImport,
        extra: 'Choose an exported CSV', alternate: openImport }
    }
    if (mode === 'playlist') {
      if (toolsError) return { title: 'Could not check yt-dlp', reason: toolsError, label: 'Check again', run: loadTools }
      if (!tools) return { title: 'Checking for yt-dlp…', reason: 'Checking for the local playlist reader.', label: 'Import playlist' }
      if (!ytdlp) return { title: 'Playlist reader needed', reason: 'Install or locate yt-dlp in Settings › Imports & downloads. Manual Scraping works in your signed-in YouTube browser.',
        label: 'Use Manual Scraping', run: () => chooseMethod('manual'), extra: 'Video tools', alternate: () => openSettings('imports', 'set-s-tools-video') }
      return { title: 'Import one playlist', reason: 'Add links and available titles for up to 10,000 videos. Your playlist stays intact. Private lists may need YouTube cookies in Settings › Imports & downloads.',
        label: 'Import playlist', run: urlValid ? startPlaylist : undefined }
    }
    if (registryError) return { title: 'Could not check platforms', reason: registryError, label: 'Retry platform check', run: loadRegistry }
    if (mode === 'manual') {
      const handoff = manual?.site === site ? manual : null
      if (!registry || !manualAvailable) return { title: registry ? 'Script unavailable' : 'Checking platforms…',
        reason: registry ? `The ${name} script is missing on this PC. You can still choose Import CSV.` : 'Checking for the local scraper script.',
        label: 'Copy script & open site' }
      if (handoff?.step === 'watch' || handoff?.step === 'open') return { title: 'Script copied',
        reason: handoff.step === 'watch' ? 'Start watching for the CSV before running the copied script.' : `Open ${name} in the browser where you’re signed in.`,
        label: handoff.step === 'watch' ? 'Retry watching' : 'Retry opening site', run: () => launch(handoff.open, true),
        extra: 'Copy script again', alternate: () => launch(handoff.open) }
      if (handoff) return { title: handoff.open ? 'Watching for your CSV' : 'Script copied',
        reason: `${handoff.open ? '' : `Open ${name} in your signed-in browser. `}Run the copied script in Console. Keep Scrapers open to import the CSV from ${folder}.`,
        label: 'View browser instructions', run: () => reveal(guideDetails), extra: 'Copy script again', alternate: () => { manual = null; error = '' } }
      return { title: 'Use your signed-in browser', reason: `Copy the ${name} script, open the site, then run it in the browser console. Brainamon watches ${folder} for its CSV.`,
        label: unsave ? 'Review script & removal' : 'Copy script & open site', run: () => launch(),
        extra: 'Copy script only', alternate: () => launch(false) }
    }
    if (!registry || probe.checking) return { title: 'Checking browser tools…',
      reason: 'Checking Python and Chromium before scanning. Manual Scraping and Import CSV are available now.', label: openScan }
    if (!autoAvailable) return { title: 'Automatic worker unavailable', reason: `The ${name} worker is missing on this PC. Reinstall Brainamon to restore it.`,
      label: 'Use Manual Scraping', run: () => chooseMethod('manual') }
    if (probe.runtime?.state === 'installing' || probe.doing) return { title: 'Preparing browser tools…', reason: browserStatus.text,
      label: probe.doing ? openScan : 'Cancel installation', run: probe.doing ? undefined : () => setup?.act('cancel') }
    if (probe.error || probe.runtime?.state === 'failed' || probe.runtime?.workers === false) return {
      title: 'Browser tool check failed', reason: browserStatus.text, label: 'Check again', run: () => setup?.recheck(),
      extra: 'Browser tool details', alternate: () => reveal(toolDetails) }
    if (probe.runtime?.state !== 'ready') {
      const runtime = probe.runtime
      return { title: 'Browser tools needed',
        reason: !runtime?.supported ? 'The browser-tool installer does not support this PC. Use a compatible environment or choose Manual Scraping.'
          : !runtime.python ? 'Automatic needs Python 3.14 on this PC. Manual Scraping works in your signed-in browser.'
          : 'Automatic needs Chromium on this PC. Use your signed-in browser now, or choose Import CSV if you have an export.',
        label: 'Use Manual Scraping', run: () => chooseMethod('manual'),
        extra: runtime?.supported && runtime.python ? 'Install browser tools' : 'Browser tool details',
        alternate: runtime?.supported && runtime.python ? install : () => reveal(toolDetails) }
    }
    return { title: 'Ready to scan', reason: `Open a separate browser, sign in to ${name} if asked, and keep Scrapers open to import the exported CSV.`,
      label: unsave ? 'Review scan & removal' : openScan, run: startPw }
  }
</script>

{#snippet icon(path: string)}
  <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={path} /></svg>
{/snippet}

<WinBody bind:ref={body}>
  <header class="window-head">
    <div class="context">{@render icon('M12 2v11m-4-4 4 4 4-4M5 11l-2 5v5h18v-5l-2-5M3 16h5l1 2h6l1-2h5')} Scrapers <span>SCR-08</span></div>
    <h1 tabindex="-1" data-autofocus>Import saved posts</h1>
  </header>
  <div class="source-band">
    {#if narrow}
      <label class="small-picker"><b>Platform</b><span>
        <img src={`/scrapers/logos/${site}.svg`} alt="" />
        <select id="scraper-site" aria-label="Platform" value={site} onchange={e => chooseSite(e.currentTarget.value as Site)}>
          {#each sites as key}<option value={key}>{SITE_NAME[key]}</option>{/each}
        </select>
      </span></label>
    {:else}
      <fieldset><legend>Platform</legend><div class="platforms">
        {#each sites as key}
          <label class="source-key" data-site={key}>
            <input name="scraper-site" type="radio" value={key} checked={site === key} onchange={() => chooseSite(key)} />
            <span class="badge"><img src={`/scrapers/logos/${key}.svg`} alt="" /></span>
            <span>{SITE_NAME[key]}</span>
          </label>
        {/each}
      </div></fieldset>
    {/if}
  </div>
  <div class="workbench">
    <div class="method-column">
      <fieldset><legend>Import method</legend><div class="methods">
        {#each methods as method (method)}
          <label class="method-key">
            <input name="scraper-method" type="radio" data-method={method} value={method} checked={mode === method} aria-label={names[method]}
              aria-describedby={`scraper-hint-${method}`} onchange={() => chooseMethod(method)} />
            {@render icon(icons[method])}
            <span><b>{names[method]}</b><small id={`scraper-hint-${method}`}>{method !== 'file' && active && mode !== method ? 'Job in progress' : methodHints[method]}</small></span>
          </label>
        {/each}
      </div></fieldset>
      {#if mode !== 'file'}
        <aside class="folder-note">
          {@render icon('M3 6h6l2 2h10v11H3z')}
          <div><h3>CSV folder</h3><strong>{mode === 'playlist' ? 'data/scrapes' : folder}</strong>
            <p>{mode === 'playlist' ? 'Completed playlists are saved here before library import.' : 'Keep Scrapers open to import new exports from this folder.'}</p></div>
        </aside>
      {/if}
    </div>
    <div class="workflow">
      {#if mode === 'file' && currentJob}
        <div class="other-job"><span>{currentJob.label} is in progress.</span>
          <button class="quiet-key" type="button" onclick={active ? returnToRun : () => jobHooks.openProgress?.()}>{active ? 'Return to active import' : 'Show progress'}</button>
        </div>
      {/if}
      <section class="display" aria-labelledby="scraper-state">
        <div class="display-copy">
          <div class="route"><span>{showingRun && !activeSite && activeMode === 'automatic' ? 'Active import' : name}</span><i aria-hidden="true">/</i><span>{names[mode]}</span></div>
          <div role="status" aria-atomic="true">
            <h2 id="scraper-state" tabindex="-1">{panel.title}</h2><p id="scraper-reason">{panel.reason}</p>
          </div>
        </div>
        <ScraperArtwork {site} />
        {#if mode === 'playlist' && !active && !terminal}
          <form id="scraper-playlist" onsubmit={e => { e.preventDefault(); if (panel.run === startPlaylist) startPlaylist() }}>
            <label class="url-row"><b id="scraper-url-label">Playlist link</b><input type="url" maxlength="4096" bind:value={playlistUrl}
              placeholder="https://www.youtube.com/playlist?list=…" autocomplete="off" aria-labelledby="scraper-url-label" aria-describedby="scraper-url-help" required />
              <small id="scraper-url-help">{playlistUrl.trim() && !urlValid ? 'Paste one YouTube playlist or watch link containing a valid list= value.' : 'Use a YouTube playlist or watch link with list=.'}</small></label>
          </form>
        {/if}
        <div class="display-actions">
          <button type="button" class="key primary" data-run aria-describedby="scraper-reason" disabled={!panel.run} onclick={panel.run}>
            <span>{panel.label}</span>{@render icon('M4 12h15m-6-6 6 6-6 6')}
          </button>
          {#if panel.extra}<button class="quiet-key" type="button" onclick={panel.alternate}>{panel.extra}</button>{/if}
        </div>
        {#if error}<p class="action-error" role="alert">{error}</p>{/if}
        {#each outcomes as result (`${result.job ?? 'watch'}:${result.name}`)}
          <section class="file-outcome" aria-label={result.job === undefined ? 'Watched-file result' : 'Playlist result'}>
            <p><b>{result.job === undefined ? 'Watched CSV' : 'Playlist CSV'}{result.site && result.job === undefined ? ` · ${SITE_NAME[result.site]}` : ''}</b> · {result.name}</p>
            {#if result.backupFailed}<p>The backup copy could not be made. Check the watch folder for the original.</p>{/if}
            {#if result.stage === 'reading' || result.stage === 'backup_failed'}<p role="status">Reading the exported CSV…</p>
            {:else if result.stage === 'import_failed'}<p role="status">CSV import failed. Choose the original from {result.folder}. Existing links are skipped.</p>
              <button class="quiet-key" onclick={() => openImportRecovery({ file: result.name, folder: result.folder, saved: result.job !== undefined })}>Choose CSV to retry</button>
            {:else if result.stage === 'fetch_failed'}<p role="status">Import succeeded. Link details could not be queued.</p>{/if}
            {#if result.tray}
              <ScrapeTray tray={result.tray} onplayed={() => { if (result.tray) result.tray = played(result.tray) }}
                onshow={() => { if (result.tray?.result) showImported(result.tray.result) }} />
            {/if}
          </section>
        {/each}
      </section>
      {#if scan && site !== 'youtube' && !showingRun && !terminal}
        <section class="preferences" aria-labelledby="scraper-pref-heading">
          <h3 id="scraper-pref-heading">Account choices</h3>
          <div class="pref-list">
            <label class="pref"><span><b>Remove from saved posts after export</b><small id="scraper-remove-help">{removeHint}</small></span>
              <input class="switch" type="checkbox" role="switch" aria-label="Remove from saved posts after export" aria-describedby="scraper-remove-help" bind:checked={unsave} disabled={!canRemove || starting} />
            </label>
            {#if auto}
              <label class="pref"><span><b>Remember this login on this PC</b><small id="scraper-remember-help">Encrypts this site’s cookies and local storage for your Windows account.</small></span>
                <input class="switch" type="checkbox" role="switch" aria-label="Remember this login on this PC" aria-describedby="scraper-remember-help" bind:checked={remember} disabled={starting} />
              </label>
            {/if}
          </div>
        </section>
      {/if}
      {#if scan && !showingRun && !terminal}
        <details><summary>Scan options · {auto && site === 'instagram' ? 'stop title and username' : 'stop at title'}</summary>
          <div class="details-body fields">
            <label>Stop at title (optional)<input bind:value={stopAt} placeholder="Part of a post title" autocomplete="off" /></label>
            {#if auto && site === 'instagram'}<label>Instagram username (optional)<input bind:value={igUser} placeholder="Found from the page if empty" autocomplete="off" /><small>The desktop app remembers this field on this PC.</small></label>{/if}
            <p class="option-note">Keep Scrapers open to import finished CSVs from {folder}.</p>
            {#if auto}
              <p class="option-note">Scans stop after two hours. Turning Remember off skips saving refreshed login data.
                <button class="quiet-key" onclick={() => openSettings('imports', 'set-s-dl-logins')}>Manage site logins in Settings</button>
              </p>
            {/if}
          </div>
        </details>
      {/if}
      <details bind:this={toolDetails} hidden={!auto}><summary>Browser tool details</summary>
        <div class="details-body"><ImportSetup bind:this={setup} lead={false} section="browser" onprobe={state => probe = state} /></div>
      </details>
      {#if mode === 'manual'}
        <details bind:this={guideDetails}><summary>Browser instructions</summary><div class="details-body">
          <ol>
            <li>Open {name} in a browser where you’re signed in.</li>
            {#each scrapeGuide(site, false).steps.slice(1) as step}<li>{step}</li>{/each}
          </ol>
          {#if site === 'facebook'}<p>If removal is enabled, verify each downloaded CSV when the script asks. Cancelling there keeps that batch saved and stops the browser script.</p>{/if}
          <a href="/guides/manual-scraping.png" target="_blank" rel="noreferrer">View illustrated guide</a>
          <p>{watching ? 'Watching for scraper CSVs in' : 'CSV folder'} · {folder}</p>
        </div></details>
      {/if}
      <details><summary>Activity</summary><div class="details-body">
        {#if lines.length}<ul>{#each lines as line}<li class:error-line={line.color === 'r'}>{line.text}</li>{/each}</ul>
        {:else}<p>No import activity yet.</p>{/if}
      </div></details>
    </div>
  </div>
</WinBody>
