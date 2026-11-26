<script lang="ts">
  // Settings (V6 winSettings), in the first-run tour's order and words (SetupHub, OptionalSetup and
  // WiskitKeyWin: Wiskit, API keys, Sync; Turn on, Install, Check again, Save, Done; the neutral dot).
  // Wiskit: AI models (one Wiskit model, the search provider), API keys (.env through config.py: the page
  // only sees "set" or "not set" and can replace or remove a key), Local model, Claude Code
  // (Wiskit's third Ask mode, knowledge/claude_code.py; find, install link, sign in). Sync: Cloud (Google Drive, server/sync.py;
  // projects/mobile-app/PLAN.md). Library: Tools (FFmpeg, ffprobe, yt-dlp, Deno, browser tools), Downloads
  // (site logins, the scraper watch folder). Application: App (projects/desktop-app), License.
  // Keys, models, the local server and the watch folder wait for Save, and the footer names the sections
  // with edits not saved yet; everything else applies at once. Find a setting searches SECTIONS.
  import type { Snippet } from 'svelte'
  import { onMount, setContext, tick, untrack } from 'svelte'
  import { api } from '../lib/api'
  import type { CloudSnapshot, CloudView, RecoveryView, Sizes } from '../lib/backup'
  import { refreshAskOptions } from '../lib/ask.svelte'
  import { confirmWin, topWin, wins } from '../lib/windows.svelte'
  import { runCmd } from '../lib/commands'
  import { live, on } from '../lib/events.svelte'
  import { onb, openWiskitKey } from '../lib/onboarding.svelte'
  import { isDesktop, pickPath, type PickKind } from '../lib/pick'
  import { progress } from '../lib/progress'
  import { toast } from '../lib/ui.svelte'
  import { restartApp } from '../lib/restart'
  import WiskitModelPicker from '../components/WiskitModelPicker.svelte'
  import ToolsSettings from '../components/ToolsSettings.svelte'
  import ImportSetup from '../components/ImportSetup.svelte'
  import SiteSessions from '../components/SiteSessions.svelte'
  import LicenseSettings from '../components/LicenseSettings.svelte'
  import BackupPhonesPage from './BackupPhonesPage.svelte'
  import BackupTaskPanel from '../components/BackupTaskPanel.svelte'
  import SettingsBackupHero from '../components/SettingsBackupHero.svelte'
  import { openRecover } from '../lib/recover'
  import ObsidianSettings from '../components/ObsidianSettings.svelte'
  import type { ModelView, ModelChoice, SetupView, ToolsView, InstallView, BrowserRuntime } from '../lib/setup'
  import type { MapStatus, ObsidianView } from '../lib/obsidian'
  import { toolsReady } from '../lib/onboarding'
  import { backupState, type ActId, type BackupState, type Line } from '../lib/backup-state'
  import { videoLine, browserLine, vaultLine as sectionVaultLine, mapStatusLine } from '../lib/settings-lines'
  import { TABS, SECTIONS, ICONS, resolveSettings, type Page, type Sec, type TabDef, type SettingsTab } from '../lib/settings-navigation'
  import Button, { QUIET_PRIMARY } from '../components/ui/Button.svelte'
  import Hint from '../components/ui/Hint.svelte'
  import Label from '../components/ui/Label.svelte'
  import Progress from '../components/ui/Progress.svelte'
  import Status from '../components/ui/Status.svelte'
  import WinBody from '../components/ui/WinBody.svelte'
  import WinFoot from '../components/ui/WinFoot.svelte'
  import Disclosure from '../components/ui/Disclosure.svelte'
  import GroupBox from '../components/ui/GroupBox.svelte'
  import ItemList from '../components/ui/ItemList.svelte'
  import Segmented from '../components/ui/Segmented.svelte'
  import TextButton from '../components/ui/TextButton.svelte'
  import InfoTip from '../components/ui/InfoTip.svelte'
  import ToggleRow from '../components/ui/ToggleRow.svelte'

  let { close, tab = 'overview', section = '', navigation = 0 }: { close: () => void; tab?: SettingsTab; section?: string; navigation?: number } = $props()
  let cur = $state<Page>('overview')
  let visited = $state<Partial<Record<Page, boolean>>>({ overview: true })
  let navigated = -1
  let pendingSection = ''
  let cancelRequest = $state({ serial: 0 })
  let navigationBlocked = $state('')
  function focusSection() {
    void tick().then(() => requestAnimationFrame(() => {
      const fallback = ({ 'set-s-sync-task': 'set-s-sync-status', 'set-s-obsidian-more': 'set-s-obsidian-vault',
        'set-s-sync-account-more': 'set-s-sync-account', 'set-s-sync-backup-more': 'set-s-sync-uploads',
        'set-s-sync-recovery-more': 'set-s-sync-recovery', 'set-s-sync-phones-more': 'set-s-sync-pair',
        'set-s-cc-wiskit': 'set-s-cc-program', 'set-s-cc-approvals': 'set-s-cc-program',
        'a-warm': 'a-tray', 'a-notice': 'a-tray' } as Record<string, string>)[pendingSection] || ''
      const target = pendingSection && document.getElementById(pendingSection)
      const el = target && !target.matches(':disabled') ? target : fallback ? document.getElementById(fallback) : null
      if (!el || !body?.contains(el) || el.closest('[hidden]')) return
      pendingSection = ''
      if (el instanceof HTMLDetailsElement) el.open = true
      for (let parent = el.parentElement; parent && parent !== body; parent = parent.parentElement) {
        if (parent instanceof HTMLDetailsElement) parent.open = true
      }
      el.scrollIntoView({ block: 'start' })
      el.focus({ preventScroll: true })
      // a newly opened window focuses its heading in the same frame: take focus back once
      requestAnimationFrame(() => { if (document.activeElement === heading || document.activeElement === document.body) el.focus({ preventScroll: true }) })
    }))
  }
  $effect(() => {
    const targetTab = tab, targetSection = section, request = navigation
    untrack(() => {
      if (navigated === request) return
      const { page, target } = resolveSettings(targetTab, targetSection)
      if (backupForm && target) { navigationBlocked = 'Finish or cancel the open backup form before navigating.'; return }
      if (!selectTab(page)) return
      navigated = request
      pendingSection = target
      focusSection()
    })
  })
  interface Opt { id: string; label: string }
  // ── Claude Code: Wiskit's third Ask mode (server/routes/claude_code.py); installed builds bundle its MCP server ──
  interface CcTest { ok: boolean; state: string; version: string; message: string }
  interface CcView { available: boolean; path: string; detected: string; enabled: boolean; model: string; models: Opt[]; auto_approve: boolean; winget: boolean }
  let cc = $state<CcView | null>(null)
  let ccPath = $state('')
  let ccTest = $state<CcTest | null>(null)
  let ccBusy = $state(false)
  let ccTesting = $state(false)
  let ccError = $state('')
  let ccErrorAt = $state<'test' | 'set'>('test')      // shown under Test, or under the switches
  // the tabs in the tour's order of concepts; `apply` says when an edit takes effect
  const GROUPS = $derived([...new Set(TABS.map(t => t.group))])
  const current = $derived(TABS.find(t => t.id === cur) ?? TABS[0])
  let body: HTMLDivElement | undefined = $state()
  function selectTab(id: Page): boolean {
    if (backupForm && id !== cur) { navigationBlocked = 'Finish or cancel the open backup form before changing sections.'; return false }
    navigationBlocked = ''
    pendingSection = ''
    cur = id
    visited[id] = true
    body?.scrollTo(0, 0)
    if (id === 'ai') void loadAudioTools()
    return true
  }
  let heading: HTMLHeadingElement | undefined = $state()
  let overviewTaskNode: HTMLDivElement | undefined = $state()
  let overviewHadTask = false
  let overviewTaskFocused = false

  // ── Find a setting: every section, with the words someone might type for what is in it ──
  let find = $state('')
  const found = $derived.by(() => {
    const q = find.trim().toLowerCase()
    if (!q) return []
    const words = q.split(/\s+/)
    const hits: { s: Sec; t: TabDef; rank: number }[] = []
    for (const s of SECTIONS) {
      if (s.id === 'set-s-sync-task' && !hasBackupTask()) continue
      const t = TABS.find(x => x.id === s.tab)
      if (!t) continue
      const hay = `${s.title} ${t.label} ${t.group} ${s.words}`.toLowerCase()
      if (!words.every(w => hay.includes(w))) continue
      hits.push({ s, t, rank: s.title.toLowerCase().includes(q) ? 0 : t.label.toLowerCase().includes(q) ? 1 : 2 })
    }
    return hits.sort((a, b) => a.rank - b.rank)
  })
  function hasBackupTask() { return !!backupView.task }
  async function jump(s: Sec) {
    if (backupForm) { navigationBlocked = 'Finish or cancel the open backup form before navigating.'; return }
    if (!selectTab(s.tab)) return
    find = ''
    pendingSection = s.id === 'set-s-local' ? 'l-url' : s.id
    focusSection()
  }
  const jumpTo = (id: string) => {
    const s = SECTIONS.find(x => x.id === id)
    if (s) jump(s)
  }
  function findKey(e: KeyboardEvent) {
    if (e.key === 'ArrowDown' && found.length) { e.preventDefault(); document.querySelector<HTMLButtonElement>('.set-found .set-hit')?.focus() }
    else if (e.key === 'Enter' && found.length) { e.preventDefault(); jump(found[0].s) }
    else if (e.key === 'Escape' && find) { e.preventDefault(); e.stopPropagation(); find = '' }     // Escape again closes the window
  }

  async function loadCc() {
    try {
      const result = await api.get<CcView>('/api/claude-code')
      cc = result; ccPath = cc.path || cc.detected
    } catch { cc = null }
  }
  async function browseCc() {
    const p = await pickPath('claude')
    if (p) { ccPath = p; ccTest = null }
  }
  async function findCc() {
    ccError = ''
    await loadCc()
    if (cc && !cc.path && !cc.detected) { ccError = 'Claude Code was not found on this PC. Install it, or browse to claude.exe.'; ccErrorAt = 'test' }
    if (cc?.detected) { ccPath = cc.detected; ccTest = null }
  }
  async function loginCc() {
    ccBusy = true; ccError = ''
    try { await api.post('/api/claude-code/login', { path: ccPath.trim() }); toast('Finish signing in to Claude Code in the terminal window, then press Test') }
    catch (e) { ccError = (e as Error).message; ccErrorAt = 'test' } finally { ccBusy = false }
  }
  async function testCc() {
    ccBusy = true; ccTesting = true; ccError = ''
    try {
      const r = await api.post<CcView & { test: CcTest }>('/api/claude-code/test', { path: ccPath.trim() })
      ccTest = r.test
      cc = r
    } catch (e) { ccError = (e as Error).message; ccErrorAt = 'test' } finally { ccBusy = false; ccTesting = false }
  }
  async function setCc(o: { enabled?: boolean; model?: string; auto_approve?: boolean }) {
    ccBusy = true; ccError = ''
    try {
      cc = await api.put<CcView>('/api/claude-code', o)
      refreshAskOptions()                       // Wiskit shows or hides its Claude Code button
      if (o.enabled !== undefined) toast(o.enabled ? 'Claude Code mode is on in Wiskit' : 'Claude Code mode is off', o.enabled ? '' : 'off')
      if (o.auto_approve !== undefined) toast(o.auto_approve ? 'Claude Code requests now run without asking' : 'Claude Code requests wait for your click', o.auto_approve ? '' : 'off')
    } catch (e) { ccError = (e as Error).message; ccErrorAt = 'set'; loadCc() } finally { ccBusy = false }
  }
  const ccPassed = $derived(!!(ccTest?.ok && cc && ccPath.trim() === cc.path))
  const ccState = $derived.by((): { on: boolean; line: string } => {
    const c = cc, t = ccTest
    if (!c) return { on: false, line: '' }
    if (t) return { on: t.ok, line: `${t.ok ? 'Ready' : t.state === 'logged_out' ? 'Not logged in' : t.state === 'missing' ? 'Not found' : 'Error'}${t.version ? ` (${t.version})` : ''}: ${t.message}` }
    if (c.enabled && c.path) return { on: true, line: 'On in Wiskit. Press Test to check it again.' }
    if (!c.path && c.detected) return { on: false, line: 'Found on this PC. Press Test to use it.' }   // the field above shows where
    if (!c.path) return { on: false, line: 'Not found on this PC. Install Claude Code and log in, or choose claude.exe or claude.cmd.' }
    return { on: false, line: 'Not tested yet. Press Test to check the program and its login.' }
  })

  interface View {
    keys: Record<string, boolean>; plain: Record<string, string>; freellmapi_default_base: string
    downloads: Record<string, string>; default_watch_dir: string
    models: ModelView
  }
  let v = $state<View | null>(null)
  const NO_KEYS = { anthropic: '', openai: '', freellmapi: '', local: '' }
  let keyIn = $state<Record<string, string>>({ ...NO_KEYS })
  let clear = $state<Record<string, boolean>>({})
  let replacing = $state<Record<string, boolean>>({})
  let plain = $state<Record<string, string>>({})
  let dl = $state<Record<string, string>>({})
  let wiskit = $state<ModelChoice>({ provider: '', model: '' })
  let embed = $state('')
  let busy = $state(false)
  let saveError = $state('')
  let keySaving = $state('')
  let keyResult = $state<Record<string, { error?: string; saved?: boolean }>>({})
  let refreshing = $state(false)
  let refreshed = $state('')
  let refreshError = $state('')
  let linkError = $state('')
  let loadError = $state('')
  let appError = $state('')
  let cloudError = $state('')
  // Wiskit is on when its provider has a key: the same test as the tour (onboarding view, provider_problem)
  const wiskitOn = $derived(!!v && !!v.models.providers.find(p => p.id === wiskit.provider)?.has_key)
  let audioTools = $state<ToolsView | null>(null)
  let audioToolsError = $state('')
  async function loadAudioTools() {
    try { audioTools = await api.get<ToolsView>('/api/settings/tools'); audioToolsError = '' }
    catch (e) { audioTools = null; audioToolsError = (e as Error).message }
  }
  const audioReady = $derived(!!audioTools && ['ffmpeg', 'ffprobe'].every(name => audioTools?.tools.some(t => t.name === name && t.state === 'ready')))
  // the tabs with edits that wait for Save
  const same = (a?: string | null, b?: string | null) => (a ?? '') === (b ?? '')
  const keyEdited = (k: string) => !!keyIn[k]?.trim() || (!!clear[k] && !!v?.keys[k])
  const dirty = $derived.by((): Page[] => {
    const x = v
    if (!x) return []
    const out: Page[] = []
    if (wiskit.provider !== x.models.jarvis.provider || wiskit.model !== x.models.jarvis.model || embed !== x.models.embed_provider) out.push('ai')
    if (['anthropic', 'openai', 'freellmapi'].some(keyEdited) || !same(plain.freellmapi_base, x.plain.freellmapi_base)) out.push('ai')
    if (keyEdited('local') || !same(plain.local_base, x.plain.local_base) || !same(plain.local_model, x.plain.local_model)) out.push('ai')
    if (Object.keys(x.downloads).some(k => !same(dl[k], x.downloads[k]))) out.push('imports')
    return out
  })
  const dirtyNames = $derived(TABS.filter(t => dirty.includes(t.id)).map(t => t.label))
  // master rule 1: while edits wait for Save, Save leads and every other primary steps back (`keep` opts out)
  setContext(QUIET_PRIMARY, () => dirty.length > 0)
  // OpenAI drafts take precedence; otherwise the footer owns non-key edits and one visible key can lead.
  const settingsEdited = $derived(!!v && (wiskit.provider !== v.models.jarvis.provider || wiskit.model !== v.models.jarvis.model || embed !== v.models.embed_provider
    || !same(plain.freellmapi_base, v.plain.freellmapi_base) || !same(plain.local_base, v.plain.local_base) || !same(plain.local_model, v.plain.local_model)))
  const keyTyped = $derived(Object.values(keyIn).some(x => !!x?.trim()))
  let advancedOpen = $state(false)
  const primaryKey = $derived(keyIn.openai?.trim() ? 'openai' : !settingsEdited && !dirty.includes('imports')
    ? ['anthropic', ...(advancedOpen ? ['freellmapi', 'local'] : [])].find(k => keyIn[k]?.trim()) ?? '' : '')

  interface AppView { version: string; frozen: boolean; automatic_updates: boolean; data_dir: string; data_dir_next: string; autostart: boolean; widget: boolean; tray: boolean; warm: boolean; notice: boolean; toasts: Toasts; can_quit: boolean }
  interface Toasts { on: boolean; jobs: boolean; approval: boolean; claude: boolean; capture: boolean }
  const TOAST_KINDS: [keyof Omit<Toasts, 'on'>, string, string][] = [
    ['jobs', 'Jobs', 'When a job finishes or fails.'],
    ['approval', 'Approval requests', 'When Claude Code needs your decision.'],
    ['claude', 'Claude Code activity', 'When Claude Code takes an action.'],
    ['capture', 'New captures', 'When Wiskit or a scraper adds something.'],
  ]
  let appv = $state<AppView | null>(null)
  let appBusy = $state(false)
  let quitting = $state(false)
  let newData = $state('')
  let diag = $state('')
  let diagBusy = $state(false)
  let diagError = $state('')
  let testing = $state(false)
  let testLine = $state('')
  let testFailed = $state(false)
  let changingFolder = $state(false)                  // Library folder: Use another folder… opened the field
  let addingLogin = $state(false)                      // SiteSessions' add flow is open: it leads Imports

  let sectionOwned = $state({ video: false, browser: false, obsidian: false })
  let videoTools = $state<ToolsView | null>(null), videoInstall = $state<InstallView | null>(null)
  let browserRuntime = $state<BrowserRuntime | null>(null), obsidianView = $state<ObsidianView | null>(null)
  let videoPending = $state(true), browserPending = $state(true), obsidianPending = $state(true)
  let videoError = $state(''), browserError = $state(''), obsidianError = $state('')
  let videoChild = $state<Line | null>(null), browserChild = $state<Line | null>(null)
  let obsidianChild = $state<{ vault: Line; map: Line } | null>(null)
  let videoRequest = 0, browserRequest = 0, obsidianRequest = 0
  let latestMap: MapStatus | null = null
  const videoStatus = $derived(videoChild ?? videoLine({ tools: videoTools, install: videoInstall, checking: videoPending, starting: false, error: videoError }))
  const browserStatus = $derived(browserChild ?? browserLine({ runtime: browserRuntime, checking: browserPending, doing: '', error: browserError }))
  const obsidianVaultStatus = $derived(obsidianChild?.vault ?? sectionVaultLine({ view: obsidianView, pending: obsidianPending, error: obsidianError }))
  const obsidianMapStatus = $derived(obsidianChild?.map ?? mapStatusLine({ view: obsidianView, pending: obsidianPending, error: obsidianError, job: live.jobs.current }))
  const priority: Record<Line['kind'], number> = { failed: 0, paused: 1, working: 2, loading: 3, empty: 4, done: 5 }
  function winner(items: { line: Line; id: string }[]) { return items.reduce((a, b) => priority[b.line.kind] < priority[a.line.kind] ? b : a) }
  const importsChoice = $derived(winner([{ line: videoStatus, id: 'set-s-tools-video' }, { line: browserStatus, id: 'set-s-tools-browser' }]))
  async function loadVideo(force = false) {
    if (sectionOwned.video || (videoPending && videoRequest && !force)) return
    const request = ++videoRequest; videoPending = true; videoError = ''
    try {
      const [tools, install] = await Promise.all([api.get<ToolsView>('/api/settings/tools'), api.get<InstallView>('/api/settings/tools/install')])
      if (request === videoRequest && !sectionOwned.video) { videoTools = tools; videoInstall = install; onb.tools = toolsReady(tools) }
    } catch (e) { if (request === videoRequest && !sectionOwned.video) { videoTools = null; videoInstall = null; videoError = (e as Error).message || 'Could not read video tools.' } }
    finally { if (request === videoRequest && !sectionOwned.video) videoPending = false }
  }
  async function loadBrowser(force = false) {
    if (sectionOwned.browser || (browserPending && browserRequest && !force)) return
    const request = ++browserRequest; browserPending = true; browserError = ''
    try { const r = await api.get<BrowserRuntime>('/api/settings/scraper-runtime'); if (request === browserRequest && !sectionOwned.browser) { browserRuntime = r; onb.browser = r.state === 'ready' } }
    catch (e) { if (request === browserRequest && !sectionOwned.browser) { browserRuntime = null; browserError = (e as Error).message || 'Could not read browser tools.' } }
    finally { if (request === browserRequest && !sectionOwned.browser) browserPending = false }
  }
  async function loadObsidian(force = false) {
    if (sectionOwned.obsidian || (obsidianPending && obsidianRequest && !force)) return
    const request = ++obsidianRequest; obsidianPending = true; obsidianError = ''
    try {
      const v = await api.get<ObsidianView>('/api/obsidian')
      if (request === obsidianRequest && !sectionOwned.obsidian) obsidianView = latestMap && (latestMap.seq ?? 0) >= (v.status.seq ?? 0) ? { ...v, status: latestMap } : v
    } catch (e) { if (request === obsidianRequest && !sectionOwned.obsidian) { obsidianView = null; obsidianError = (e as Error).message || 'Could not read the vault.' } }
    finally { if (request === obsidianRequest && !sectionOwned.obsidian) obsidianPending = false }
  }
  function refreshSections(force = false) { void loadVideo(force); void loadBrowser(force); void loadObsidian(force) }
  function receiveVideo(line: Line) { if (!sectionOwned.video) { sectionOwned.video = true; videoRequest++ }; videoChild = line }
  function receiveBrowser(line: Line) { if (!sectionOwned.browser) { sectionOwned.browser = true; browserRequest++ }; browserChild = line }
  function receiveObsidian(lines: { vault: Line; map: Line }) { if (!sectionOwned.obsidian) { sectionOwned.obsidian = true; obsidianRequest++ }; obsidianChild = lines }
  async function exportDiagnostics() {
    diagBusy = true; diagError = ''
    try { diag = (await api.post<{ path: string }>('/api/app/diagnostics')).path } catch (e) { diagError = (e as Error).message } finally { diagBusy = false }
  }
  function revealDiag() {
    diagError = ''
    api.post('/api/reveal', { path: diag }).catch(e => { diagError = (e as Error).message })
  }

  // Installed app only: point location.json at another data folder (nothing is moved; next start).
  async function setDataDir() {
    if (!newData.trim()) return
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/data-dir', { path: newData.trim() }); newData = ''; toast(appv.can_quit ? 'Restart Brainamon to open that library folder' : 'Brainamon uses that data folder from the next start') }
    catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }
  async function browseData() {
    const p = await pickPath('folder')
    if (p) newData = p
  }

  async function setAutostart(on: boolean) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/autostart', { on }); toast(on ? 'Brainamon will start with Windows' : 'Start with Windows is off', on ? '' : 'off') }
    catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }
  interface Upd { current: string; latest?: string; newer?: boolean; notes?: string; size?: number; error?: string }
  let upd = $state<Upd | null>(null)
  let updateLoaded = $state(false)
  let updState = $state<'' | 'checking' | 'downloading' | 'ready' | 'installing'>('')
  let updName = ''
  let updPct = $state(0)
  let updError = $state('')
  let updLater = $state(false)                        // Later: the ready update stops asking until the window reopens
  interface DlStatus { state: string; done: number; total: number; name: string; error: string }
  async function checkUpdate() {
    updState = 'checking'; updError = ''
    try { upd = await api.get<Upd>('/api/app/update') }
    catch (e) { updError = (e as Error).message; updState = ''; return }
    await loadUpdate()
  }
  type UpdateStatus = DlStatus & Upd & { version: string; automatic: boolean }
  function takeUpdate(st: UpdateStatus) {
    if (updState === 'installing') return
    updateLoaded = true
    upd = st.latest || st.current ? { ...st, error: undefined } : null
    updName = st.name
    updState = ['checking', 'downloading', 'ready'].includes(st.state) ? st.state as typeof updState : ''
    updPct = st.total ? Math.floor(st.done / st.total * 100) : 0
    updError = st.error || ''
  }
  async function loadUpdate() {
    try { takeUpdate(await api.get<UpdateStatus>('/api/app/update/status')) }
    catch (e) { updError = (e as Error).message }
  }
  async function downloadUpdate() {
    updError = ''
    try { takeUpdate(await api.post<UpdateStatus>('/api/app/update/download')) }
    catch (e) { updError = (e as Error).message }
  }
  async function setAutomatic(on: boolean) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/update/automatic', { on }) }
    catch (e) { updError = (e as Error).message } finally { appBusy = false }
  }
  async function installUpdate() {
    updState = 'installing'; updError = ''
    try {
      await api.post('/api/app/update/install', { name: updName })
      toast('Installing the update: Brainamon restarts when it is done')
      setTimeout(() => window.pywebview?.api?.close?.(), 800)
    } catch (e) { updError = (e as Error).message; updState = 'ready' }
  }
  async function setWidget(on: boolean) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/widget', { on }); toast(on ? 'Wiskit is on your desktop' : 'Wiskit left the desktop', on ? '' : 'off') }
    catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }
  async function setTray(on: boolean) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/tray', { on }); toast(on ? 'Minimizing now goes to the tray' : 'Minimizing stays on the taskbar', on ? '' : 'off') }
    catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }
  async function setWarm(on: boolean) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/warm', { on }); toast(on ? 'The window stays warm in the tray' : 'The window closes when it goes to the tray', on ? '' : 'off') }
    catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }

  async function setNotice(on: boolean) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/notice', { on }); toast(on ? 'You will get a notice when Brainamon goes to the tray' : 'No notice when Brainamon goes to the tray', on ? '' : 'off') }
    catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }
  async function setToasts(o: Partial<Toasts>) {
    appBusy = true
    try { appv = await api.put<AppView>('/api/app/toasts', o) } catch (e) { toast((e as Error).message, 'w') } finally { appBusy = false }
  }
  async function testToast() {
    testing = true; testLine = ''
    try { await api.post('/api/app/toasts/test'); testFailed = false; testLine = 'Sent. If nothing appears, check the notification settings of Windows.' }
    catch (e) { testFailed = true; testLine = (e as Error).message } finally { testing = false }
  }
  let restarting = $state(false)
  async function restart() {
    appBusy = true; restarting = true
    try { await restartApp() } catch (e) { toast((e as Error).message, 'w'); appBusy = false; restarting = false }
  }
  async function quitApp() {
    const ok = await confirmWin({ title: 'Quit completely', msg: 'Stop Brainamon, including its background server?', detail: 'Jobs, uploads, vault sync and Wiskit on the desktop stop until you start Brainamon again. Closing the window alone keeps the background server running.', ok: 'Quit completely', danger: true })
    if (!ok) return
    appBusy = true; quitting = true
    try {
      await api.post('/api/app/quit')
      toast('Brainamon stopped')
      window.pywebview?.api?.close?.()
    } catch (e) { toast((e as Error).message, 'w'); appBusy = false; quitting = false }
  }

  // ── Cloud: Google Drive. The Backup & phones page (BackupPhonesPage.svelte) shows and drives it; this window keeps the status
  // for it, for the Obsidian tab's vault sync and for the Overview, and the recovery facts the Overview needs. ──
  let rec = $state<RecoveryView | null>(null), recError = $state(''), recPending = $state(true)
  let recRequest = 0, recoveryCloudKey = ''
  async function loadRecoveryStatus() {
    const request = ++recRequest
    rec = null; recError = ''; recPending = true
    try {
      const r = await api.get<RecoveryView>('/api/cloud/recovery')
      if (request === recRequest) { rec = r; onb.recovery = r.enrolled }
    } catch (e) { if (request === recRequest) recError = (e as Error).message || 'Unknown error.' }
    finally { if (request === recRequest) recPending = false }
  }
  let cloud = $state<CloudView | null>(null)
  $effect(() => {
    const c = cloud
    if (!c) return
    const key = JSON.stringify([c.signed_in, c.account, c.key_missing, c.rotation, c.error_code, c.last_publish, c.task?.id, c.task?.stage])
    untrack(() => { if (recoveryCloudKey && key !== recoveryCloudKey) void loadRecoveryStatus(); recoveryCloudKey = key })
  })
  let backupForm = $state(false)               // a form of the page is open (a danger key is its submit): Done steps back
  let sizes = $state<Sizes | null>(null)
  let cloudBusy = $state(false)
  let cloudNow = $state(Date.now())
  const syncStatus = $derived(backupState(cloud, recPending ? null : recError ? 'error' : rec, cloudNow).rows.vault)
  const obsidianChoice = $derived(winner([{ line: obsidianVaultStatus, id: 'set-s-obsidian-vault' }, { line: syncStatus, id: 'set-s-sync-vault' }, { line: obsidianMapStatus, id: 'set-s-obsidian-map' }]))
  let backupChild = $state<BackupState | null>(null)
  let actionRequest = $state<{ id: ActId; serial: number } | undefined>()
  let pendingAction: ActId | null = null, actionSerial = 0
  const backupView = $derived(backupChild ?? backupState(cloud, recPending ? null : recError ? 'error' : rec, cloudNow))
  $effect.pre(() => {
    const present = !!backupView.task
    untrack(() => {
      if (overviewHadTask && !present && (overviewTaskFocused || overviewTaskNode?.contains(document.activeElement))) {
        overviewTaskFocused = false
        void tick().then(() => { if (cur === 'overview' && document.activeElement === document.body) heading?.focus({ preventScroll: true }) })
      }
      overviewHadTask = present
    })
  })
  function receiveBackupModel(state: BackupState) {
    backupChild = state
    if (pendingAction) { const id = pendingAction; pendingAction = null; actionRequest = { id, serial: ++actionSerial } }
  }
  function backupAction(id: ActId) {
    if ((id === 'pause' || id === 'resume' || id === 'keep-going') && cur === 'overview') {
      if (cloudBusy) return
      void cloudDo(id === 'pause' ? '/api/cloud/pause' : '/api/cloud/resume', undefined, { state: id === 'pause' ? 'stopping' : 'starting', error: '' }, 'backup')
      return
    }
    if (!selectTab(id === 'add-phone' ? 'phones' : 'backup')) return
    pendingAction = id
    if (backupChild && cloud) { pendingAction = null; actionRequest = { id, serial: ++actionSerial } }
  }
  const updatesStatus = $derived.by((): Line => {
    if (updError || upd?.error) return { kind: 'failed', tone: 'next', text: updError || upd?.error || '' }
    if (['checking', 'downloading', 'installing'].includes(updState)) return { kind: 'working', tone: 'busy', text: updState === 'checking' ? 'Checking for updates…' : updState === 'downloading' ? `Downloading update · ${updPct}%` : 'Installing update…' }
    if (!updateLoaded) return { kind: 'loading', tone: 'todo', text: 'Checking update status…' }
    if (updState === 'ready') return { kind: 'paused', tone: 'next', text: `${updName || upd?.latest || 'Update'} ready to install` }
    if (!upd) return { kind: 'empty', tone: 'optional', text: 'Updates have not been checked yet.' }
    return upd.newer ? { kind: 'empty', tone: 'optional', text: `${upd.latest} available` } : { kind: 'done', tone: 'done', text: `${upd.current} · up to date${appv?.frozen ? '' : ' · from source'}` }
  })
  const aiChoice = $derived.by(() => {
    const provider = v?.models.providers.find(p => p.id === wiskit.provider)?.label ?? wiskit.provider
    const model = v?.models.models[wiskit.provider]?.find(m => m.id === wiskit.model)?.label ?? wiskit.model
    const ai: Line = !v ? loadError ? { kind: 'failed', tone: 'next', text: loadError } : { kind: 'loading', tone: 'todo', text: 'Checking Wiskit…' }
      : wiskitOn ? { kind: 'done', tone: 'done', text: `${provider} · ${model}` } : { kind: 'empty', tone: 'optional', text: `Needs a ${provider} key` }
    const claude: Line = ccError || (ccTest && !ccTest.ok) ? { kind: 'failed', tone: 'next', text: ccError || ccState.line } : ccBusy || ccTesting ? { kind: 'working', tone: 'busy', text: 'Checking Claude Code…' } : { kind: 'done', tone: 'done', text: ccState.line }
    return winner([{ line: ai, id: 'set-s-models-wiskit' }, ...(cc?.available ? [{ line: claude, id: 'set-s-cc-program' }] : [])])
  })
  function navNote(id: Page): string {
    if (dirty.includes(id)) return 'Not saved yet'
    if (id === 'overview' || id === 'desktop' || id === 'library') return ''
    const kind = id === 'about' ? updatesStatus.kind : id === 'ai' ? aiChoice.line.kind : id === 'imports' ? importsChoice.line.kind : id === 'obsidian' ? obsidianChoice.line.kind : id === 'phones' ? backupView.rows.phones.kind : backupView.kind
    return kind === 'failed' ? 'Needs you' : kind === 'paused' ? 'Paused' : kind === 'working' ? 'Working' : ''
  }
  let cloudErr = $state<{ where: string; msg: string } | null>(null)
  const mb = (b: number) => b >= 1e9 ? `${(b / 1073741824).toFixed(1)} GB` : `${Math.max(b ? 0.1 : 0, b / 1048576).toFixed(1)} MB`
  const when = (ms: number) => ms ? new Date(ms).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'never'
  // the last `cloud` event: an answer read before it (a lower seq) keeps its state fields
  let cloudSnap: CloudSnapshot | null = null
  let cloudEpoch = 0, freshCloud = true
  function takeView(v: CloudView) {
    const next = cloudSnap && v.seq < cloudSnap.seq ? { ...v, ...cloudSnap } : v
    if (freshCloud || !cloud || next.seq >= cloud.seq) { cloud = next; freshCloud = false }
  }
  // `pending` shows at once; the answer or a `cloud` event replaces it. A failure rolls it back unless the
  // server has moved on since (a newer seq), and shows where it happened (`where`: the section's actions)
  async function cloudDo(path: string, body?: unknown, pending?: Partial<CloudView>, where = 'phone'): Promise<boolean> {
    cloudBusy = true; cloudErr = null
    const before = cloud, epoch = cloudEpoch
    if (cloud && pending) cloud = { ...cloud, ...pending }
    try { const result = await api.post<CloudView>(path, body); if (epoch === cloudEpoch) takeView(result); return true } catch (e) {
      if (epoch === cloudEpoch && before && cloud?.seq === before.seq) cloud = before
      if (epoch === cloudEpoch) cloudErr = { where, msg: (e as Error).message }; return false
    } finally { cloudBusy = false }
  }
  // Drop a phone from vault sync (spec 1b decision 5): asks beside the button, then its file list leaves Drive
  async function dropDevice(device: string) {
    const ok = await confirmWin({ title: 'Drop this phone from vault sync?', msg: `${device} is forgotten: its file list leaves Drive and vault sync stops waiting for it.`,
                                  detail: 'Nothing on the phone is deleted. The PC forgets this phone; it can rejoin by syncing again.', ok: 'Drop', danger: true })
    if (ok) await cloudDo('/api/cloud/vault/drop', { device }, undefined, 'vault')
  }

  // the Obsidian vault sync: its own On / Off beside the phone mirror, on the same Google sign-in
  const vaultLine = $derived.by(() => {
    const c = cloud
    if (!c) return ''
    if (!c.licensed) return 'Update Brainamon on this PC for payment-free vault sync.'
    if (c.vault_state === 'starting') return c.state === 'signing-in' ? 'Waiting for the Google sign-in.' : 'Starting: comparing the vault with the phone.'
    if (c.vault_state === 'stopping') return 'Stopping vault sync. Finishing requests already in progress.'
    if (c.vault_state === 'syncing') { const pr = progress(c.vault_done, c.vault_total, c.vault_since); return `${c.vault_step}${c.vault_total ? `: ${c.vault_done} of ${c.vault_total} files${pr.left ? `, ${pr.left}` : ''}` : c.vault_done ? `: ${c.vault_done} files` : ''}.` }
    if (c.vault_state === 'brake') return 'Held: this round would delete many files.'
    if (c.vault_state === 'error') return 'Stopped on an error. The reason is below.'
    if (c.vault_running) return c.vault_skipped_note ? `Vault sync is on. ${c.vault_skipped_note}` : 'Vault sync is on. Up to date.'
    return c.vault.on ? 'Vault sync is on but not running.' : 'Vault sync is off.'
  })
  const vaultMoving = $derived(!!cloud && (cloud.vault_state === 'starting' || cloud.vault_state === 'stopping'))
  const vaultGate = $derived(cloud?.recovery_gate_active ? `${cloud.recovery_activity?.step || 'A recovery change is in progress.'} Wait for it to finish.` : '')
  const vaultPct = $derived(cloud?.vault_state === 'syncing' && cloud.vault_total ? progress(cloud.vault_done, cloud.vault_total, cloud.vault_since).pct : undefined)
  async function cloudOpt(o: Partial<CloudView['options']> | { phone_url: string }, where = 'phone') {
    cloudErr = null
    const epoch = cloudEpoch
    try { const result = await api.put<CloudView>('/api/cloud/options', o); if (epoch === cloudEpoch) takeView(result) } catch (e) { if (epoch === cloudEpoch) cloudErr = { where, msg: (e as Error).message } }
  }
  // a transition the server is still in: account and sync actions wait for it
  const cloudMoving = $derived(!!cloud && ['signing-in', 'starting', 'stopping', 'disconnecting'].includes(cloud.state))

  function load(x: View) {
    v = x
    plain = { ...x.plain }
    dl = { ...x.downloads }
    wiskit = { ...x.models.jarvis }
    embed = x.models.embed_provider
    focusSection()
  }
  function resetKeys() {
    keyIn = { ...NO_KEYS }
    clear = {}
    replacing = {}
    keyResult = {}
  }
  function discard() {
    if (v) load(v)
    resetKeys()
    saveError = ''
  }
  function loadSettings() {
    loadError = ''
    api.get<View>('/api/settings').then(load).catch(e => { loadError = (e as Error).message })
  }
  // another window saved settings (Turn on Wiskit, a site login): show it, and keep edits that wait for Save
  async function refreshView() {
    if (busy) return
    try {
      const x = await api.get<View>('/api/settings')
      if (dirty.length) v = x
      else load(x)
    } catch { /* the window keeps what it shows */ }
  }
  function loadApp() {
    appError = ''
    api.get<AppView>('/api/app').then(a => { appv = a; focusSection() }).catch(e => { appError = (e as Error).message })
  }
  // Also used after a reconnect: a restarted server counts seq from 0 again.
  function loadCloud(reset = false) {
    cloudError = ''
    if (reset) { cloudEpoch++; cloudSnap = null; freshCloud = true }
    const epoch = cloudEpoch
    return api.get<CloudView>('/api/cloud').then(c => { if (epoch !== cloudEpoch) return false; takeView(c); focusSection(); return true }).catch(e => { if (epoch === cloudEpoch) cloudError = (e as Error).message; return false })
  }
  onMount(() => {
    const window = wins.find(w => w.id === 'settings')
    if (window) window.beforeClose = beforeClose
    const observer = new MutationObserver(() => { if (pendingSection) focusSection() })
    if (body) observer.observe(body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden', 'class', 'disabled'] })
    loadApp()
    loadSettings()
    loadRecoveryStatus()
    loadCloud()
    loadUpdate()
    const updateTimer = setInterval(() => {
      cloudNow = Date.now(); loadUpdate()
      if (!sectionOwned.video && videoInstall?.state === 'running' && !videoPending) void loadVideo()
      if (!sectionOwned.browser && browserRuntime?.state === 'installing' && !browserPending) void loadBrowser()
    }, 2000)
    api.get<Sizes>('/api/cloud/sizes').then(z => { sizes = z }).catch(() => {})
    loadCc()
    refreshSections()
    const offs = [
      on('hello', () => { loadCloud(true); loadUpdate(); latestMap = null; refreshSections(true) }),
      on('update', takeUpdate),
      on('cloud', (d: CloudSnapshot) => {
        if (!freshCloud && d.seq < Math.max(cloudSnap?.seq ?? 0, cloud?.seq ?? 0)) return
        cloudSnap = d
        if (cloud) { cloud = { ...cloud, ...d }; freshCloud = false }
      }),
      on('settings_changed', () => { refreshView(); if (visited.ai) void loadAudioTools(); refreshSections() }),
      on('map', (d: MapStatus) => {
        if (sectionOwned.obsidian) return
        if (!latestMap || (d.seq ?? 0) >= (latestMap.seq ?? 0)) latestMap = d
        if (obsidianView && (d.seq ?? 0) >= (obsidianView.status.seq ?? 0)) obsidianView = { ...obsidianView, status: d }
      }),
      on('job', d => { if (!sectionOwned.obsidian && !d.current && d.last?.kind === 'refresh_map') void loadObsidian() }),
    ]
    return () => { if (window) delete window.beforeClose; cloudEpoch++; recRequest++; videoRequest++; browserRequest++; obsidianRequest++; observer.disconnect(); clearInterval(updateTimer); offs.forEach(off => off()) }
  })

  const KEYS: [string, string][] = [['openai', 'OpenAI'], ['anthropic', 'Anthropic'], ['freellmapi', 'FreeLLMAPI key']]
  const KEY_NAMES: Record<string, string> = { anthropic: 'Anthropic', openai: 'OpenAI', freellmapi: 'FreeLLMAPI', local: 'Local server' }
  function keyState(k: string): string {
    const typed = !!keyIn[k]?.trim(), saved = !!v?.keys[k]
    if (keySaving === k) return 'Saving on this PC…'
    if (typed) return saved ? 'New key: press Save key to replace the saved one' : 'New key: press Save key to store it on this PC'
    if (clear[k] && saved) return 'Removal pending: press Confirm removal'
    return saved ? 'Saved on this PC' : 'Not set'
  }
  async function saveKey(k: string) {
    if (busy || !v || !keyEdited(k)) return
    busy = true; keySaving = k; keyResult[k] = {}
    try {
      const value = keyIn[k].trim()
      const r = await api.put<View>('/api/settings', value ? { keys: { [k]: value } } : { clear_keys: [k] })
      // Only availability changed; the other saved baselines and drafts still belong to this form.
      v = { ...v, keys: r.keys, models: { ...v.models, providers: r.models.providers } }
      keyIn[k] = ''; clear[k] = false; replacing[k] = false; keyResult[k] = { saved: true }
      refreshAskOptions()
    } catch (e) { keyResult[k] = { error: (e as Error).message } }
    finally { busy = false; keySaving = '' }
  }
  function cancelKeyReplacement(k: string) {
    keyIn[k] = ''; clear[k] = false; replacing[k] = false; keyResult[k] = {}
    void tick().then(() => document.getElementById(`replace-${k}`)?.focus())
  }
  // 1. Get a key, as in Turn on Wiskit: the provider's key page in the browser (POST /api/app/setup/link)
  async function openKeyPage(k: string) {
    linkError = ''
    try { await api.post('/api/app/setup/link', { name: k }); toast(`Opening the ${KEY_NAMES[k]} key page in your browser`) }
    catch (e) { linkError = (e as Error).message }
  }
  async function browse(k: string, kind: PickKind) {
    const p = await pickPath(kind)
    if (p) dl[k] = p
  }
  // Save keeps the window open; Done closes it. The payload is the one Settings always sent.
  async function save() {
    if (busy || !v) return
    busy = true; saveError = ''
    try {
      const keys = Object.fromEntries(Object.entries(keyIn).filter(([, val]) => val.trim()))
      const r = await api.put<View>('/api/settings', {
        keys, clear_keys: Object.keys(clear).filter(k => clear[k] && !keyIn[k]?.trim()), plain, downloads: dl,
        models: { jarvis: wiskit, embed_provider: embed },
      })
      load(r)
      resetKeys()
      refreshAskOptions()                       // a key may have been added: Wiskit's missing-key line follows
      toast('Settings saved')
    } catch (e) { saveError = (e as Error).message } finally { busy = false }
  }
  const fromSetup = $derived(wins.some(w => w.id === 'setup' || w.id === 'welcome'))
  function backToSetup() {
    if (backupForm) { navigationBlocked = 'Finish or cancel the open backup form before changing sections.'; return }
    const setup = wins.find(w => w.id === 'setup' || w.id === 'welcome')
    if (!dirty.length) close()
    if (setup && topWin()?.n !== setup.n) { wins.splice(wins.indexOf(setup), 1); wins.push(setup) }
    void tick().then(() => requestAnimationFrame(() => document.getElementById('setup-stage')?.focus()))
  }
  // Settings > AI models > Refresh model lists (projects/model-lists/PLAN.md): only the lists change,
  // never the Wiskit choice on screen, which may not be saved yet.
  const PROVIDER_NAMES: [string, string][] = [['anthropic', 'Anthropic'], ['openai', 'OpenAI']]
  interface RefreshResult { results: Record<string, { ok: boolean; count: number; error: string }>; models: ModelView }
  async function refreshModels() {
    if (refreshing || !v) return
    refreshing = true; refreshed = ''; refreshError = ''
    try {
      const r = await api.post<RefreshResult>('/api/settings/models/refresh', {})
      if (v) v = { ...v, models: { ...v.models, models: r.models.models, found_at: r.models.found_at } }
      refreshAskOptions()
      refreshed = PROVIDER_NAMES.map(([p, n]) => { const x = r.results[p]; return `${n}: ${x?.ok ? `${x.count} models found.` : x?.error || 'Skipped.'}` }).join(' ')
    } catch (e) { refreshError = (e as Error).message } finally { refreshing = false }
  }
  const foundLine = $derived.by(() => {
    const at = v?.models.found_at ?? {}
    const parts = PROVIDER_NAMES.filter(([p]) => at[p]).map(([p, n]) => `${n} ${at[p].slice(0, 10)}`)
    return parts.length ? `Last checked: ${parts.join(', ')}.` : 'Not checked yet: the lists show the built-in models.'
  })
  // Escape answers an open question first, and asks before unsaved edits are dropped; otherwise the window's
  // usual Escape closes it. Find's own Escape (clear the field) runs while it has text.
  let askingClose = false
  function beforeClose(): boolean {
    if (!dirty.length) return true
    if (!askingClose) {
      askingClose = true
      void confirmWin({ title: 'Close Settings', msg: `Not saved yet: ${dirtyNames.join(', ')}. Close without saving?`, detail: 'Cancel keeps your edits so you can Save them.', ok: 'Discard and close', danger: true })
        .then(ok => { askingClose = false; if (ok) { discard(); close() } })
    }
    return false
  }
  function escKey(e: KeyboardEvent) {
    if (topWin()?.id !== 'settings') return
    if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !(e.target as HTMLElement | null)?.closest('input, textarea, select, [contenteditable="true"]')) {
      const field = document.getElementById(window.innerWidth <= 760 ? 'set-find-m' : 'set-find')
      if (field) { e.preventDefault(); field.focus() }
      return
    }
    if (e.key !== 'Escape') return
    if (find) { e.preventDefault(); e.stopPropagation(); find = ''; return }
    const stop = () => { e.preventDefault(); e.stopPropagation() }
    if ((cur === 'backup' || cur === 'phones') && backupForm) { stop(); cancelRequest = { serial: cancelRequest.serial + 1 }; return }
    const replacement = (e.target as HTMLElement | null)?.closest<HTMLElement>('[data-key-replacement]')?.dataset.keyReplacement
    if (replacement && replacing[replacement]) { stop(); cancelKeyReplacement(replacement); return }
    if (!dirty.length) return
    stop()
    close()
  }
  function tabKey(e: KeyboardEvent) {
    const i = TABS.findIndex(t => t.id === cur)
    let next: number
    if (e.key === 'Home') next = 0
    else if (e.key === 'End') next = TABS.length - 1
    else if (e.key === 'ArrowDown' || e.key === 'ArrowRight') next = (i + 1) % TABS.length
    else if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') next = (i + TABS.length - 1) % TABS.length
    else return
    e.preventDefault()
    if (!selectTab(TABS[next].id)) return
    document.getElementById(`set-t${cur}`)?.focus()
  }
</script>

<!-- the sections that match Find a setting: each opens its tab at that section -->
{#snippet results(id: string)}
  <ul class="set-found" id={id} aria-label="Matching settings">
    {#each found as f (f.s.id)}
      <li><button class="set-tab set-hit" type="button" onclick={() => jump(f.s)} onkeydown={e => {
        if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
        const buttons = [...e.currentTarget.closest('ul')!.querySelectorAll<HTMLButtonElement>('button')]
        const index = buttons.indexOf(e.currentTarget)
        e.preventDefault(); buttons[(index + (e.key === 'ArrowDown' ? 1 : buttons.length - 1)) % buttons.length].focus()
      }}>{f.s.title}<small>{f.t.label}</small></button></li>
    {:else}
      <li><Hint>No setting matches. Try a word such as key, phone or update.</Hint></li>
    {/each}
  </ul>
  <p class="sr" role="status">{found.length ? `${found.length} matching ${found.length === 1 ? 'section' : 'sections'}` : 'No setting matches'}</p>
{/snippet}

{#snippet importGroups(video: Snippet, browser: Snippet, videoAdvanced: Snippet, browserAdvanced: Snippet)}
  <section aria-labelledby="set-import-tools">
    <h3 class="set-section-title" id="set-import-tools">Import tools</h3>
    <div class="set-tool-rows">
      {@render video()}
      <div class="set-anchor" id="set-s-tools-browser" tabindex="-1">{@render browser()}</div>
    </div>
  </section>
  <div class="set-calm">
      <h3 class="set-section-title">Sources</h3>
      <SiteSessions titleId="set-s-dl-logins" onadding={on => { addingLogin = on }} />
      {#if v && (dl.yt_dlp_cookies || dl.instagram_cookies)}
        <Hint>This library still points at cookie files from an earlier version. Save a protected copy above, or press Forget saved access to stop using them. The files themselves are not deleted.</Hint>
      {/if}
      {#if v}
        <GroupBox aria-label="Scraper imports">
          <Label for="d-sc" id="set-s-dl-watch" tabindex={-1}>Watch folder{#if !same(dl.scrape_watch_dir, v.downloads.scrape_watch_dir)}<small class="set-draft">Unsaved</small>{/if}<Hint as="span">The Scrapers window imports new files here while it watches. Leave empty to use Downloads.</Hint></Label>
          <div><div class="frow"><input class="inp" id="d-sc" bind:value={dl.scrape_watch_dir} placeholder={v.default_watch_dir} autocomplete="off" spellcheck="false" />{#if isDesktop()}<Button size="sm" onclick={() => browse('scrape_watch_dir', 'folder')}>Browse</Button>{/if}</div></div>
        </GroupBox>
      {:else}{@render settingsLoading()}{/if}
  </div>
  <Disclosure class="set-fold" summary="Tool folders and removal">
    {@render videoAdvanced()}
    {@render browserAdvanced()}
  </Disclosure>
{/snippet}

<!-- one API key row of a group: the field, Save key, Get an API key, Remove key, then its state -->
{#snippet keyField(k: string, label: string)}
  {@const compact = (k === 'openai' || k === 'anthropic') && !!v?.keys[k] && !replacing[k]}
  {#snippet keyHint()}
    {#if keyEdited(k)}<small class="set-draft">Unsaved</small>{/if}
    {#if k === 'openai'}<Hint as="span">Used for Wiskit, search by meaning and voice transcription.</Hint>
    {:else if k === 'anthropic'}<Hint as="span">Optional. Use Claude for Wiskit answers and summaries.</Hint>{/if}
  {/snippet}
  <div class="set-field">
    {#if compact}<Label as="span" id={`set-s-keys-${k}`} tabindex={-1}>{label}{@render keyHint()}</Label>
    {:else}<Label for={`k-${k}`} id={`set-s-keys-${k}`} tabindex={-1}>{label}{@render keyHint()}</Label>{/if}
    <div data-key-replacement={replacing[k] ? k : undefined}>
      {#if compact}
        <Status id={`k-${k}-st`} on={!clear[k]} aria-live="polite">{keyState(k)}</Status>
        <div class="frow">
          {#if clear[k]}
            <Button size="sm" disabled={busy} onclick={() => saveKey(k)}>Confirm removal</Button><TextButton disabled={busy} onclick={() => { clear[k] = false; keyResult[k] = {} }}>Keep key</TextButton>
          {:else}
            <TextButton id={`replace-${k}`} disabled={busy} onclick={() => { replacing[k] = true; keyResult[k] = {}; void tick().then(() => document.getElementById(`k-${k}`)?.focus()) }}>Replace…</TextButton>
            <TextButton disabled={busy} onclick={() => { clear[k] = true; keyResult[k] = {} }}>Remove key</TextButton>
          {/if}
        </div>
      {:else}
        <div class="frow set-key-entry">
          <input class="inp" id={`k-${k}`} type="password" bind:value={keyIn[k]} disabled={busy && (!keySaving || keySaving === k)} oninput={() => { keyResult[k] = {} }} placeholder={v?.keys[k] ? 'Saved on this PC. Paste a new one to replace it' : k === 'local' ? 'Optional' : `${KEY_NAMES[k]} API key`} autocomplete="off" spellcheck="false" aria-describedby={`k-${k}-st`} />
          <Button variant={primaryKey === k ? 'pri' : 'default'} keep size="sm" disabled={busy || !keyEdited(k)} onclick={() => saveKey(k)}>{keySaving === k ? 'Saving…' : clear[k] && !keyIn[k]?.trim() ? 'Confirm removal' : `Save ${KEY_NAMES[k]} key`}</Button>
          {#if k === 'anthropic' || k === 'openai'}<Button size="sm" aria-label={`Get an ${KEY_NAMES[k]} API key`} onclick={() => openKeyPage(k)}>Get an API key</Button>{/if}
          {#if replacing[k]}<TextButton disabled={busy} onclick={() => cancelKeyReplacement(k)}>Cancel</TextButton>
          {:else if v?.keys[k]}<TextButton disabled={busy && (!keySaving || keySaving === k)} aria-pressed={!!clear[k]} onclick={() => { clear[k] = !clear[k]; keyResult[k] = {} }}>{clear[k] ? 'Keep key' : 'Remove key'}</TextButton>{/if}
        </div>
        <Status id={`k-${k}-st`} on={!!v?.keys[k] && !(clear[k] && !keyIn[k]?.trim())} aria-live="polite">{keyState(k)}</Status>
      {/if}
      {#if k === 'local'}<Hint>Optional. Ollama accepts any word here, such as local.</Hint>{/if}
      {#if keyResult[k]?.error}<Hint tone="error" role="alert">{keyResult[k].error}</Hint>
      {:else if keyResult[k]?.saved}<Hint role="status">{v?.keys[k] ? 'Saved on this PC. Provider access has not been tested.' : 'Key removed from this PC.'}</Hint>{/if}
    </div>
  </div>
{/snippet}

{#snippet settingsLoading()}
  {#if loadError}<Hint tone="error" role="alert">Could not load these settings: {loadError}</Hint><div class="frow"><Button size="sm" onclick={loadSettings}>Retry</Button></div>
  {:else}<Hint role="status">Loading settings…</Hint>{/if}
{/snippet}

<svelte:window onkeydowncapture={escKey} onpointerdowncapture={e => { if (!overviewTaskNode?.contains(e.target as Node)) overviewTaskFocused = false }} />
<div class="set-layout">
  <div class="set-nav">
    <strong class="set-nav-title"><span class="set-nav-mark" aria-hidden="true"><svg class="set-icon" viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16M8 3v6M15 9v6M10 15v6" /></svg></span>Settings</strong>
    <div class="set-find">
      <Label for="set-find">Find a setting</Label><kbd aria-hidden="true">/</kbd>
      <input class="inp" id="set-find" type="search" bind:value={find} onkeydown={findKey} placeholder="cookies, update…" autocomplete="off" spellcheck="false" aria-controls="set-found" />
    </div>
    <div role="tablist" aria-label="Settings sections" aria-orientation="vertical" hidden={!!find.trim()}>
      {#each TABS as t, i (t.id)}
        {#if t.id !== 'about' && (i === 0 || TABS[i - 1].group !== t.group)}<span class="set-group" aria-hidden="true">{t.group}</span>{/if}
        {#if t.id === 'about'}<span class="set-nav-footer" aria-hidden="true"></span>{/if}
        {@const note = navNote(t.id)}
        <button class="set-tab" class:dirty={dirty.includes(t.id)} type="button" role="tab" id={`set-t${t.id}`} aria-controls="set-panel" aria-selected={cur === t.id}
          tabindex={cur === t.id ? 0 : -1} onclick={() => selectTab(t.id)} onkeydown={tabKey}><svg class="set-icon" viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[t.id]} /></svg><span>{t.label}</span>
          {#if note}<span class="sr">{note}</span>{#if note !== 'Not saved yet'}<span class="set-nav-status" class:working={note === 'Working'} aria-hidden="true">{note === 'Working' ? '…' : '!'}</span>{/if}{/if}
        </button>
      {/each}
    </div>
  </div>
  <div class="set-content">
    <div class="set-picker">
      <div>
        <Label class="sr" for="set-find-m">Find a setting</Label>
        <input class="inp" id="set-find-m" type="search" bind:value={find} onkeydown={findKey} placeholder="Find a setting" autocomplete="off" spellcheck="false" aria-controls="set-found" />
      </div>
      <div>
        <Label class="sr" for="set-section">Section</Label>
        <select class="inp" id="set-section" value={cur} onchange={e => { if (!selectTab((e.currentTarget as HTMLSelectElement).value as Page)) (e.currentTarget as HTMLSelectElement).value = cur }}>
          {#each GROUPS as g (g)}
            <optgroup label={g}>{#each TABS.filter(t => t.group === g) as t (t.id)}<option value={t.id}>{t.label}{navNote(t.id) ? ` (${navNote(t.id)})` : ''}</option>{/each}</optgroup>
          {/each}
        </select>
      </div>
    </div>
<WinBody bind:ref={body}>
  {#if find.trim()}
    <header class="set-heading"><h2>Search settings</h2><Hint>Choose a result to open the setting.</Hint></header>
    {@render results('set-found')}
  {/if}
  <div hidden={!!find.trim()}>
  <header class="set-heading">
    <small class="set-group">{current.group}</small>
    <h2 tabindex="-1" data-autofocus bind:this={heading}>{cur === 'overview' ? 'Workspace overview' : current.label}</h2>
    <Hint>{current.help}</Hint>
    {#if navigationBlocked}<Hint role="status">{navigationBlocked}</Hint>{/if}
  </header>

  <div role="tabpanel" id="set-panel" aria-labelledby={`set-t${cur}`} tabindex="0">
    <!-- tab:overview -->
    <div hidden={cur !== 'overview'}><div class="set-calm">
      <SettingsBackupHero state={backupView} last={cloud?.last_publish ? when(cloud.last_publish) : ''} onaction={backupAction} onsettings={() => jumpTo('set-s-sync-status')} reason={cloudBusy ? 'Waiting for this backup action to finish.' : ''} />
      {#if cloudError}<div><Hint tone="error" role="alert">Could not load the cloud settings: {cloudError}</Hint><Button size="sm" onclick={() => loadCloud()}>Retry</Button></div>{/if}
      {#if cloudErr?.where === 'backup'}<Hint tone="error" role="alert">{cloudErr.msg}</Hint>{/if}
      <div class="set-home-grid">
        <section><h3>Library tools</h3><div class="set-home-list">
          {#each [{ label: 'Wiskit & AI', icon: 'ai' as const, choice: aiChoice }, { label: 'Imports & downloads', icon: 'imports' as const, choice: importsChoice }, { label: 'Obsidian & map', icon: 'obsidian' as const, choice: obsidianChoice }] as row (row.label)}
            <button type="button" class="set-home-row" onclick={() => jumpTo(row.choice.id)}>
              <span class={`set-tile ${row.icon}`}>
                {#if row.icon === 'ai'}<svg viewBox="23 26 52 30" aria-hidden="true">
                  <defs><filter id="set-tile-wiskit" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -3 4 -4 0 6" /></filter></defs>
                  <image href="/wiskit/sheet.png" width="672" height="392" filter="url(#set-tile-wiskit)" style="image-rendering:pixelated"/>
                </svg>
                {:else}<svg viewBox="0 0 30 30" aria-hidden="true" stroke="#393a34" stroke-width="1.25" stroke-linejoin="round">
                  {#if row.icon === 'imports'}
                    <path d="M4 7h13l3 3h7v13H4z" fill="#7f9f9c"/><path d="M3 11h23l-4 13H2z" fill="#aecfca"/><path d="M12 3h5v9h4l-7 6-6-6h4z" fill="#f7edd2"/>
                  {:else}
                    <path d="m14 2 10 7-2 12-7 7-9-7-2-10z" fill="#a18bc9"/><path d="m14 2 1 12 9-5-2 12-7 7-4-12z" fill="#725e95"/><path d="m14 2-3 14-7-5z" fill="#c6b5dc"/>
                  {/if}
                </svg>{/if}
              </span>
              <span class="set-home-copy"><b>{row.label}</b><small>{row.choice.line.text}</small></span><span aria-hidden="true">&rarr;</span>
            </button>
          {/each}
        </div></section>
        <section><h3>This PC</h3><div class="set-home-list readout">
          {#each [{ label: 'Library folder', icon: 'library' as const, detail: appv?.data_dir ?? 'Checking…', id: 'set-s-app-folder' }, { label: 'Paired phones', icon: 'phones' as const, detail: backupView.rows.phones.text, id: 'set-s-sync-pair' }, { label: 'Desktop updates', icon: 'about' as const, detail: updatesStatus.text, id: 'set-s-app-updates' }] as row (row.id)}
            <button type="button" class="set-home-row" onclick={() => jumpTo(row.id)}><svg class="set-icon" viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[row.icon]} /></svg><span class="set-home-copy"><b>{row.label}</b><small>{row.detail}</small></span><span aria-hidden="true">&rarr;</span></button>
          {/each}
        </div></section>
      </div>
      {#if backupView.task}<div bind:this={overviewTaskNode} onfocusin={() => { overviewTaskFocused = true }} onfocusout={e => { if (e.relatedTarget && !overviewTaskNode?.contains(e.relatedTarget as Node)) overviewTaskFocused = false }}><BackupTaskPanel task={backupView.task} source={cloud?.task ?? null} onaction={backupAction} allowPrimary={!dirty.length && !backupForm} /></div>{/if}
    </div></div>
    <!-- /tab:overview -->
    <!-- tab:general -->
    <div hidden={!['desktop', 'library', 'about'].includes(cur)}>{#if visited.desktop || visited.library || visited.about}<div class="set-calm">
      {#if appv}
        <div hidden={cur !== 'desktop'} class="set-calm set-desktop">
        <section aria-labelledby="set-s-app-startup">
          <h3 class="set-section-title" id="set-s-app-startup" tabindex="-1">Startup and window</h3>
          <div class="set-rows">
            <ToggleRow id="a-auto" note="Starts Brainamon in the background when you sign in to Windows." label="Start with Windows" checked={appv.autostart} disabled={appBusy} onchange={setAutostart} />
            <ToggleRow id="a-widget" note="Keeps Wiskit on top of your desktop to capture something or ask a question. With Start with Windows on, he appears at sign-in." label="Show Wiskit on the desktop" checked={appv.widget} disabled={appBusy} onchange={setWidget} />
            <ToggleRow id="a-tray" note="Closing or minimizing keeps Brainamon in the notification area, with Wiskit if he is on the desktop. Click either to reopen; quit from their menus." label="Keep Brainamon in the system tray" checked={appv.tray} disabled={appBusy} onchange={setTray} />
            <ToggleRow id="a-warm" label="Reopen instantly" note={appv.tray ? 'Keeps about 400 MB in memory for a faster return.' : 'Turn on the system tray above to use this.'} checked={appv.warm} disabled={appBusy || !appv.tray} onchange={setWarm} />
            <ToggleRow id="a-notice" label="Show a tray reminder" note={appv.tray ? "Says where Brainamon went each time it goes to the tray. The first time always says it; the tray menu has the same switch." : "Turn on the system tray above to use this."} checked={appv.notice} disabled={appBusy || !appv.tray} onchange={setNotice} />
          </div>
        </section>

        <section aria-labelledby="set-s-app-notify">
          <h3 class="set-section-title" id="set-s-app-notify" tabindex="-1">Notifications</h3>
          <div class="set-rows">
            <ToggleRow id="a-toasts" label="Windows notifications" note="Show notifications while Brainamon is in the background." checked={appv.toasts.on} disabled={appBusy} onchange={on => setToasts({ on })} />
            {#each TOAST_KINDS as [key, label, note] (key)}
              <ToggleRow id={`a-toast-${key}`} {label} note={appv.toasts.on ? note : 'Turn on Windows notifications above to receive these alerts.'} checked={appv.toasts[key]} disabled={appBusy || !appv.toasts.on} onchange={on => setToasts({ [key]: on })} />
            {/each}
            <div class="set-row">
              <div><strong>Test notification</strong><Hint>Preview how a background alert looks.</Hint>
                {#if testLine}<Hint tone={testFailed ? 'error' : 'hint'} role={testFailed ? 'alert' : 'status'}>{testLine}</Hint>{/if}
              </div>
              <Button size="sm" disabled={testing} onclick={testToast}>{testing ? 'Sending…' : 'Send a test'}</Button>
            </div>
          </div>
        </section>

        <Disclosure id="set-s-app-quit" tabindex={-1} class="set-fold" summary="Quit the desktop app">
          <div class="set-row"><div><strong>Quit completely</strong><Hint id="set-quit-hint">{appv.can_quit ? 'Stop background jobs and close the tray widget.' : 'Quit is available from the installed desktop app.'}</Hint></div>
            <Button variant="danger" size="sm" disabled={appBusy || !appv.can_quit} aria-describedby="set-quit-hint" onclick={quitApp}>{quitting ? 'Quitting…' : 'Quit completely'}</Button>
          </div>
        </Disclosure>
        </div>
        <div hidden={cur !== 'about'} class="set-calm">
        <h3 class="set-section-title">Desktop updates</h3>
        <GroupBox active={!!upd?.newer && appv.frozen && !updLater} aria-label="Updates">
          <Label as="span" id="set-s-app-updates" tabindex={-1}>Desktop build<Hint as="span">Brainamon {appv.version} · {appv.frozen ? "installed" : "running from source"}</Hint></Label>
          <div>
            {#if upd && !updError}
              {#if upd.error}<Hint tone="error" role="alert">{upd.error}</Hint>
              {:else}<Status on={!upd.newer} role="status">{upd.newer ? `Version ${upd.latest} is available${upd.size ? ` (${Math.round(upd.size / 1048576)} MB)` : ''}.${appv.frozen ? updState === 'ready' ? ' Downloaded and checked: ready to install.' : '' : ' Running from source: update with git.'}` : `Up to date (${upd.current}).`}</Status>{/if}
              {#if upd.newer && upd.notes}<Disclosure summary={`What is new in ${upd.latest}`}><Hint as="pre" class="set-notes">{upd.notes}</Hint></Disclosure>{/if}
            {/if}
            {#if updState === 'checking'}<Progress label="Checking for updates" />
            {:else if updState === 'downloading'}<Progress label="Downloading the update" pct={updPct} />
            {:else if updState === 'installing'}<Progress label="Starting the installer" />{/if}
            {#if updError}<Hint tone="error" role="alert">{updError}</Hint>{/if}
            <div class="frow">
              {#if upd?.newer && appv.frozen}
                {#if updState === 'ready' || updState === 'installing'}
                  <Button variant={updLater ? 'default' : 'pri'} size="sm" disabled={updState === 'installing'} onclick={installUpdate}>{updState === 'installing' ? 'Installing…' : 'Install and restart'}</Button>
                  {#if !updLater}<Button size="sm" disabled={updState === 'installing'} onclick={() => (updLater = true)}>Later</Button>{/if}
                {:else}
                  <Button variant="pri" size="sm" disabled={updState !== ''} onclick={downloadUpdate}>{updState === 'downloading' ? `Downloading… ${updPct}%` : `Download ${upd.latest}`}</Button>
                {/if}
                <TextButton disabled={['checking', 'downloading', 'installing'].includes(updState)} onclick={checkUpdate}>{updState === 'checking' ? 'Checking…' : 'Check again'}</TextButton>
              {:else}
                <Button size="sm" disabled={['checking', 'downloading', 'installing'].includes(updState)} onclick={checkUpdate}>{updState === 'checking' ? 'Checking…' : 'Check for updates'}</Button>
              {/if}
            </div>
          </div>
        </GroupBox>
        {#if appv.frozen}
          <div class="set-rows">
            <ToggleRow id="set-auto-update" info="Brainamon verifies the download against its SHA-256 before installing." label="Automatic updates" note="Check daily. Downloaded updates install when you choose Install and restart." checked={appv.automatic_updates} disabled={appBusy} onchange={setAutomatic} />
          </div>
        {/if}

        </div>
        <div hidden={cur !== 'library'} class="set-calm">
        <section aria-labelledby="set-storage-title">
          <h3 class="set-section-title" id="set-storage-title">Storage on this PC</h3>
          <div class="set-rows">
            <div class="set-row" id="set-s-app-folder" tabindex="-1">
              <div><strong>Current library</strong><Hint>{appv.data_dir}</Hint></div>
              <Status on>In use</Status>
            </div>
            <div class="set-row">
              <div>
                <strong>Open another library</strong>
                {#if appv.data_dir_next !== appv.data_dir}<Hint role="status">Opens after a restart: {appv.data_dir_next}</Hint>
                {:else if !appv.frozen}<Hint>Running from source: the folder comes from CM_DATA_DIR.</Hint>
                {:else}<Hint>Choose an empty folder or one containing a Brainamon library. It opens after a restart.</Hint>{/if}
              </div>
              <div class="frow">
                {#if appv.data_dir_next !== appv.data_dir && appv.can_quit}<Button variant={changingFolder ? 'default' : 'pri'} size="sm" disabled={appBusy} onclick={restart}>{restarting ? 'Restarting…' : 'Restart now to open it'}</Button>{/if}
                {#if appv.frozen && !changingFolder}<Button size="sm" onclick={() => (changingFolder = true)}>Choose folder…</Button>{/if}
              </div>
            </div>
            {#if changingFolder && appv.frozen}
              <div class="set-row">
                <Label for="set-library-path">New library folder</Label>
                <div class="frow">
                  <input class="inp" id="set-library-path" bind:value={newData} autocomplete="off" spellcheck="false" />
                  {#if isDesktop()}<Button size="sm" onclick={browseData}>Browse</Button>{/if}
                  <Button variant="pri" size="sm" disabled={appBusy || !newData.trim()} onclick={async () => { await setDataDir(); if (!newData) changingFolder = false }}>Use it</Button>
                  <TextButton disabled={appBusy} onclick={() => { changingFolder = false; newData = '' }}>Cancel</TextButton>
                </div>
              </div>
            {/if}
          </div>
        </section>
        <Disclosure class="set-fold" summary="Moving a library">
          <div class="set-row"><div><strong>Keep your existing items</strong><Hint>Quit Brainamon, copy the entire library folder to its new location, then choose the copy here and restart. Choosing a folder leaves the files where they are.</Hint></div></div>
        </Disclosure>

        </div>
        <div hidden={cur !== 'about'} class="set-calm">
        <h3 class="set-section-title">Help and support</h3>
        <GroupBox aria-label="About" class="set-fields">
          <div class="set-field">
            <Label as="span" id="set-s-app-diagnostics" tabindex={-1}>Export diagnostics<Hint as="span">Create a local support ZIP with logs, the version and a settings summary. API keys, email addresses and your user folder are removed.</Hint></Label>
            <div>
              {#if diagBusy}<Progress label="Exporting diagnostics" />{/if}
              {#if diag}<Status on role="status">Saved: {diag}</Status>{/if}
              {#if diagError}<Hint tone="error" role="alert">{diagError}</Hint>{/if}
              <div class="frow"><TextButton disabled={diagBusy} onclick={exportDiagnostics}>{diagBusy ? 'Exporting…' : 'Export diagnostics'}</TextButton>{#if diag}<TextButton onclick={revealDiag}>Open folder</TextButton>{/if}</div>
            </div>
          </div>
          <div class="set-field">
            <Label as="span" id="set-s-app-about" tabindex={-1}>Privacy and licenses<Hint as="span">Read how Brainamon handles local data and third-party software.</Hint></Label>
            <div class="frow"><TextButton onclick={() => runCmd('about')}>Privacy and licenses…</TextButton></div>
          </div>
          <div class="set-field">
            <Label as="span">Contact support</Label>
            <div><a href="mailto:me@fredtomas.com">me@fredtomas.com</a></div>
          </div>
        </GroupBox>
        <LicenseSettings />
        </div>
      {:else if appError}
        <Hint tone="error" role="alert">Could not load the app settings: {appError}</Hint><div class="frow"><Button size="sm" onclick={loadApp}>Retry</Button></div>
      {:else}
        <Hint role="status">Loading the app settings…</Hint>
      {/if}
    </div>{/if}</div>
    <!-- /tab:general -->
    <!-- tab:ai -->
    <div hidden={cur !== 'ai'}>{#if visited.ai}<div class="set-calm">
      {#if v}
        {@const wiskitLabel = v.models.providers.find(p => p.id === wiskit.provider)?.label ?? wiskit.provider}
        {@const embedLabel = v.models.embed_providers.find(p => p.id === embed)?.label ?? embed}
        <h3 class="set-section-title" id="set-s-keys-main" tabindex="-1">Provider keys</h3>
        <GroupBox class="set-fields" active={!v.keys.openai && !v.keys.anthropic} aria-label="API keys">
          {@render keyField('openai', 'OpenAI')}
          {@render keyField('anthropic', 'Anthropic')}
          {#if linkError}<Hint tone="error" role="alert">Could not open the key page: {linkError}</Hint>{/if}
        </GroupBox>

        <h3 class="set-section-title">Assistant and search</h3>
        <GroupBox aria-label="Wiskit" class="set-fields">
          <WiskitModelPicker catalog={v.models} bind:choice={wiskit} saved={v.models.jarvis}>
            <InfoTip label="What AI sends, and to whom"><span>Wiskit sends prompts, relevant library text, notes, chat context and, for image features, pictures or video frames to the provider you choose. Search sends library and query text for embeddings; transcription sends audio to OpenAI. A provider marked "no key" needs one in <a href="#set-s-keys-main" onclick={e => { e.preventDefault(); jumpTo('set-s-keys-main') }}>API keys</a>.</span><span>Configured endpoints or proxies receive these requests too and may forward them. Provider charges apply separately; the provider's terms and retention apply. Saving a key does not test it.</span></InfoTip>
            <Hint as="span">Prompts, relevant library content and images go to {wiskitLabel}. The provider's terms and charges apply.</Hint>
          </WiskitModelPicker>
          <div class="set-field">
            <Label as="span">Available models<Hint as="span">Check providers for their current model lists.</Hint></Label>
            <div>
              {#if !wiskitOn}
                <div class="frow"><Button variant={keyTyped || dirty.length ? 'default' : 'pri'} size="sm" onclick={() => openWiskitKey(v?.models.jarvis.provider)}>Turn on Wiskit</Button></div>
              {/if}
              <Disclosure id="set-s-model-refresh" tabindex={-1} summary="Refresh model lists">
                <Hint>{foundLine}</Hint><TextButton disabled={refreshing} onclick={refreshModels}>{refreshing ? 'Checking…' : 'Refresh model lists'}</TextButton>
              </Disclosure>
              {#if refreshing}<Progress label="Asking the providers for their model lists" />{/if}
              {#if refreshed}<Hint role="status">{refreshed}</Hint>{/if}
              {#if refreshError}<Hint tone="error" role="alert">{refreshError}</Hint>{/if}
            </div>
          </div>
          <div class="set-field">
            <Label for="m-emb" id="set-s-models-search" tabindex={-1}>Search by meaning{#if embed !== v.models.embed_provider}<small class="set-draft">Unsaved</small>{/if}<Hint as="span">Library and query text go to {embedLabel} for embeddings. Switching keeps your search index.</Hint></Label>
            <div>
              <select class="inp" id="m-emb" bind:value={embed}>{#each v.models.embed_providers.filter(p => p.id === 'openai' || p.id === 'freellmapi') as p (p.id)}<option value={p.id}>{p.label}</option>{/each}</select>
            </div>
          </div>
          <div class="set-field">
            <Label as="span" id="set-s-models-voice" tabindex={-1}>Voice transcription<Hint as="span">Audio is sent to OpenAI when you transcribe it.</Hint></Label>
            <div>
              {#if !v.keys.openai}<TextButton onclick={() => jumpTo('set-s-keys-main')}>Add an OpenAI key</TextButton>
              {:else if audioToolsError}<Hint tone="error" role="alert">Could not check audio tools: {audioToolsError}</Hint><TextButton onclick={loadAudioTools}>Check again</TextButton>
              {:else if !audioTools}<Hint role="status">Checking audio tools…</Hint>
              {:else if !audioReady}<TextButton onclick={() => jumpTo('set-s-tools-video')}>Set up video tools for audio conversion</TextButton>
              {:else}<Status on>OpenAI GPT-Transcribe · FFmpeg ready</Status>{/if}
            </div>
          </div>
        </GroupBox>

        <Disclosure id="set-s-ai-advanced" tabindex={-1} class="set-fold" summary="Local server and FreeLLMAPI" ontoggle={e => { advancedOpen = e.currentTarget.open }}>
          <div class="set-calm">
            <GroupBox aria-label="Local server" class="set-fields">
              <div class="set-field">
                <Label as="span" id="set-s-local" tabindex={-1}>Local server</Label>
                <div><Hint>Start Ollama, LM Studio or another OpenAI-compatible server first; Brainamon does not install or start it. Then choose Local (OpenAI-compatible) under SET in the Wiskit panel.</Hint></div>
              </div>
              <div class="set-field">
                <Label for="l-url">Server address{#if !same(plain.local_base, v.plain.local_base)}<small class="set-draft">Unsaved</small>{/if}</Label>
                <div>
                  <input class="inp" id="l-url" aria-label="Local server address" bind:value={plain.local_base} placeholder="http://localhost:11434/v1" autocomplete="off" spellcheck="false" />
                  <Hint>Prompts and context go to {plain.local_base || 'http://localhost:11434/v1'}. A remote address or forwarding server can send them off this PC; its terms and charges apply.</Hint>
                </div>
              </div>
              {@render keyField('local', 'API key')}
              <div class="set-field">
                <Label for="l-mod">Default model{#if !same(plain.local_model, v.plain.local_model)}<small class="set-draft">Unsaved</small>{/if}</Label>
                <div><input class="inp" id="l-mod" bind:value={plain.local_model} placeholder="Optional model id" autocomplete="off" spellcheck="false" /></div>
              </div>
            </GroupBox>
            <GroupBox aria-label="FreeLLMAPI" class="set-fields">
              <div class="set-field">
                <Label as="span" id="set-s-keys-free" tabindex={-1}>FreeLLMAPI</Label>
                <div><Hint>A shared free pool. Its server and upstream providers can receive your content; their own terms and charges apply.</Hint></div>
              </div>
              {@render keyField('freellmapi', 'FreeLLMAPI key')}
              <div class="set-field">
                <Label for="k-fu">Server address{#if !same(plain.freellmapi_base, v.plain.freellmapi_base)}<small class="set-draft">Unsaved</small>{/if}</Label>
                <div>
                  <input class="inp" id="k-fu" aria-label="FreeLLMAPI server address" bind:value={plain.freellmapi_base} placeholder={v.freellmapi_default_base} autocomplete="off" spellcheck="false" />
                  <Hint>Requests go to {plain.freellmapi_base || v.freellmapi_default_base}.</Hint>
                </div>
              </div>
            </GroupBox>
          </div>
        </Disclosure>
        <Disclosure class="set-fold" summary="Claude Code">
          {#if cc?.available}
          <GroupBox aria-label="Claude Code">
            <Label as="span" id="set-s-cc-program" tabindex={-1}>Claude Code</Label>
            <div>
              <Status on={ccState.on} role="status">{ccState.line}</Status>
              <Hint>Wiskit's third mode: your Claude plan instead of an API key. {ccPath.trim() ? 'Install Claude Code and log in first; Test checks the program and its login.' : 'Type or browse to claude.exe or claude.cmd, or press Find.'}</Hint>
              {#if !ccPath.trim()}<Hint>Claude Code is a separate program from Anthropic and needs a Claude plan. <a href="https://code.claude.com/docs/en/setup" target="_blank" rel="noopener noreferrer">Install Claude Code</a>{cc.winget ? ', or run winget install Anthropic.ClaudeCode in a terminal' : ''}, then press Find.</Hint>{/if}
              {#if ccPath.trim() && !ccPassed}<Hint>Sign in opens a terminal window for Claude Code's own sign-in. Finish it there, then press Test.</Hint>{/if}
            </div>
            <Label for="cc-path">Program</Label>
            <div>
              <div class="frow">
                <input class="inp" id="cc-path" bind:value={ccPath} oninput={() => (ccTest = null)} placeholder={cc.detected || 'claude.exe or claude.cmd'} autocomplete="off" spellcheck="false" />
                {#if isDesktop()}<Button size="sm" onclick={browseCc}>Browse</Button>{/if}
              </div>
              {#if ccTesting}<Progress label="Testing Claude Code" />{/if}
              {#if ccError && ccErrorAt === 'test'}<Hint tone="error" role="alert">{ccError}</Hint>{/if}
              <div class="frow">
                <Button size="sm" disabled={ccBusy || !ccPath.trim()} onclick={testCc}>{ccTesting ? 'Testing…' : 'Test'}</Button>
                {#if !ccPassed}<TextButton disabled={ccBusy} onclick={findCc}>Find</TextButton>{/if}
                {#if ccPath.trim() && !ccPassed}<TextButton disabled={ccBusy} onclick={loginCc}>Sign in…</TextButton>{/if}
              </div>
            </div>
            <Label as="span" id="set-s-cc-wiskit" tabindex={-1}>Wiskit mode<InfoTip label="What Claude Code can do here"><span>Adds Claude Code beside Quick and Deep, on your Claude plan instead of an API key. Prompts and library context it reads go through your Claude Code provider configuration, under that service's terms and charges. It cannot edit files or run commands.</span></InfoTip></Label>
            <div>
              <ToggleRow id="cc-on" label="Use in Wiskit" note={!cc.enabled && !ccPassed ? 'turns on after a passing Test' : ''} checked={cc.enabled} disabled={ccBusy || (!cc.enabled && !ccPassed)} onchange={enabled => setCc({ enabled })} />
            </div>
            <Label for="cc-model">Claude Code model</Label>
            <div>
              <select class="inp" id="cc-model" value={cc.model} disabled={ccBusy} onchange={e => setCc({ model: (e.currentTarget as HTMLSelectElement).value })}>
                {#each cc.models as m (m.id)}<option value={m.id}>{m.label}</option>{/each}
              </select>
            </div>
            <Label as="span" id="set-s-cc-approvals" tabindex={-1}>Approvals<InfoTip label="What runs without asking"><span>Off, a note or a job waits for your click. On, they go ahead at once, including replacing a personal note with no undo and running paid AI jobs; a job still waits while another runs. To follow what Claude Code does, turn on its <a href="#set-s-app-notify" onclick={e => { e.preventDefault(); jumpTo('set-s-app-notify') }}>notification</a>.</span></InfoTip></Label>
            <div>
              <ToggleRow id="cc-auto" label="Run requests without asking" note="off by default" checked={cc.auto_approve} disabled={ccBusy} onchange={auto_approve => setCc({ auto_approve })} />
              {#if ccError && ccErrorAt === 'set'}<Hint tone="error" role="alert">{ccError}</Hint>{/if}
              {#if appv && !appv.frozen}<Disclosure summary="Use Brainamon from Claude Code (MCP)"><Hint>Configure your MCP client to run <code>python -m mcp_local</code> from your Brainamon checkout. Read tools work with Brainamon closed. Job tools (describe, categorize, thumbnails) need Brainamon running, and a job or a note starts only after your click here, unless Run requests without asking is on. The server is local only, has no delete tool, and every write happens inside the app. Full steps: <code>docs/development/MCP.md</code>.</Hint></Disclosure>{/if}
            </div>
          </GroupBox>
          {:else}
          <GroupBox aria-label="Claude Code">
            <Label as="span" id="set-s-cc-program" tabindex={-1}>Claude Code</Label>
            <div><Hint>{cc ? 'Claude Code is not available in this build.' : 'Could not check Claude Code availability.'}</Hint>{#if !cc}<TextButton onclick={loadCc}>Check again</TextButton>{/if}</div>
          </GroupBox>
          {/if}
        </Disclosure>
      {:else}{@render settingsLoading()}{/if}
    </div>{/if}</div>
    <!-- /tab:ai -->
    <!-- tab:imports -->
    <div hidden={cur !== 'imports'}>{#if visited.imports}<div class="set-calm">
      {#if (!sectionOwned.video && videoPending) || (!sectionOwned.browser && browserPending)}
        <Hint role="status">Checking import tools…</Hint>
      {:else}
        <ToolsSettings titleId="set-s-tools-video" lead={!addingLogin} initial={videoTools ?? undefined} initialInstall={videoInstall ?? undefined} onstatus={receiveVideo} onready={ready => { onb.tools = ready }}>
          {#snippet layout(videoRow, videoAdvanced)}
            <ImportSetup section="browser" moreId="set-s-browser-more" lead={onb.tools && !addingLogin} initial={browserRuntime ?? undefined} onstatus={receiveBrowser} onready={ready => { onb.browser = ready }}>
              {#snippet layout(browserRow, browserAdvanced)}
                {@render importGroups(videoRow, browserRow, videoAdvanced, browserAdvanced)}
              {/snippet}
            </ImportSetup>
          {/snippet}
        </ToolsSettings>
      {/if}
    </div>{/if}</div>
    <!-- /tab:imports -->
    <!-- tab:obsidian -->
    <div hidden={cur !== 'obsidian'}>{#if visited.obsidian}
      {#if !sectionOwned.obsidian && obsidianPending}<Hint role="status">Checking the vault and knowledge map…</Hint>
      {:else if !sectionOwned.obsidian && obsidianError}<Hint tone="error" role="alert">{obsidianError}</Hint><Button size="sm" onclick={() => loadObsidian()}>Retry vault and map</Button>
      {:else}<ObsidianSettings initial={obsidianView ?? undefined} onstatus={receiveObsidian}>
        {#snippet phoneSync()}
          <h3 class="set-section-title">Phone sync</h3>
          <GroupBox active={!!cloud && (cloud.vault_state === 'starting' || cloud.vault_state === 'syncing' || cloud.vault_state === 'brake')} aria-label="Vault sync with phone">
            <Label as="span" id="set-s-sync-vault" tabindex={-1}>Vault sync with phone<InfoTip label="Conflicts, deletions and skipped files"><span>In a Brainamon vault, the pages Brainamon generates go from PC to phone only; your own files, and anything you add inside the Brainamon folder, go both ways. A classic export's Content Manager folder only goes from PC to phone. If both sides change a file, the PC copy stays and a separate "phone conflict" copy is added. Deleted files go to .trash. Files over 50 MB, plugins, themes and workspace files are skipped.</span><span>A Brainamon vault syncs only while every phone runs the current app; the phone's Settings &gt; Obsidian shows its name. Drop forgets a phone you no longer use. Vault sync can stay off.</span></InfoTip></Label>
            {#if cloud}
              <div>
                <Status on={cloud.vault_running && !['stopping', 'brake', 'error'].includes(cloud.vault_state)} aria-live="polite">{vaultLine}</Status>
                {#if cloud.vault_state === 'starting' || cloud.vault_state === 'syncing'}<Progress label={cloud.vault_step || 'Obsidian vault sync'} pct={vaultPct} />{/if}
                {#if cloud.vault_state === 'brake'}
                  <div role="alert"><Hint tone="error">{cloud.vault_reason}</Hint><Hint>Sync is paused to prevent a large deletion. Read the reason before you continue.</Hint></div>
                {:else if cloud.vault_state === 'error' && cloud.vault_reason}<Hint tone="error" role="alert">{cloud.vault_reason}</Hint>{/if}
                {#if !cloud.vault.folder}<Hint>Syncs the vault with the Android app on the Google account in Backup & recovery. Choose a vault above first.</Hint>
                {:else}<Hint>Syncs {cloud.vault.folder} with the Android app on the Google account in Backup & recovery.{cloud.vault_last ? ` Last round ${when(cloud.vault_last)}${cloud.vault_summary ? ` · ${cloud.vault_summary}` : ''}.` : ''}</Hint>{/if}
                {#if !cloud.configured && !cloud.signed_in}<Hint>Needs Google sign-in, which is not set up in this build.</Hint>{/if}
                {#if vaultGate}<Hint id="set-vault-gate" role="status">{vaultGate}</Hint>{/if}
                {#if !cloud.vault_devices}<Hint>The phone check is incomplete. Remembered phones can still be dropped.</Hint>{/if}
                {#if cloud.vault_devices?.length || cloud.vault_members.length}
                  <ItemList items={cloud.vault_devices ?? cloud.vault_members.map(device => ({ device, ok: false }))} key={d => d.device} label="Phones">
                    {#snippet item(d)}<Status as="span" on={d.ok}>{d.device} · {!cloud?.vault_devices ? 'not checked' : d.ok ? 'current app' : 'needs the current Brainamon app'}</Status>{/snippet}
                    {#snippet actions(d)}<TextButton disabled={!cloud?.licensed || cloudBusy} aria-label={`Drop ${d.device}…`} onclick={() => dropDevice(d.device)}>Drop…</TextButton>{/snippet}
                  </ItemList>
                {:else if cloud.vault_devices}<Hint>No phone has synced this vault yet.</Hint>{/if}
              </div>
              <span></span>
              <div>
                {#if cloudErr?.where === 'vault'}<Hint tone="error" role="alert">{cloudErr.msg}</Hint>{/if}
                <div class="frow">
                  {#if cloud.vault_state === 'brake'}
                    <Button variant="danger" size="sm" disabled={!cloud.licensed || cloudBusy} onclick={() => cloudDo('/api/cloud/vault/confirm', undefined, { vault_state: 'starting', vault_reason: '' }, 'vault')}>Apply deletions anyway</Button>
                  {/if}
                  {#if cloud.vault_running}
                    <Button size="sm" disabled={!cloud.licensed || cloudBusy || vaultMoving || cloud.vault_state === 'syncing'} onclick={() => cloudDo('/api/cloud/vault/now', undefined, { vault_state: 'starting', vault_reason: '' }, 'vault')}>Sync now</Button>
                    <TextButton disabled={cloudBusy || cloud.vault_state === 'stopping' || cloud.state === 'disconnecting'} onclick={() => cloudDo('/api/cloud/vault/stop', undefined, { vault_state: 'stopping' }, 'vault')}>Turn off vault sync</TextButton>
                  {:else}
                    {#if cloud.state === 'signing-in' && cloud.vault_state === 'starting'}
                      <Button size="sm" disabled={cloudBusy} onclick={() => cloudDo('/api/cloud/cancel-sign-in', undefined, { state: 'off', vault_state: 'off', error: '' }, 'vault')}>Cancel sign-in</Button>
                    {/if}
                    <Button size="sm" disabled={!!vaultGate || !cloud.licensed || cloudBusy || vaultMoving || cloudMoving || (!cloud.configured && !cloud.signed_in)} aria-describedby={vaultGate ? 'set-vault-gate' : undefined} onclick={() => cloudDo('/api/cloud/vault/connect', undefined, { vault_state: 'starting', vault_reason: '', ...(cloud?.signed_in ? {} : { state: 'signing-in' as const, error: '' }) }, 'vault')}>Sync my Obsidian vault</Button>
                  {/if}
                </div>
              </div>
            {:else if cloudError}
              <div><Hint tone="error" role="alert">Could not load the cloud settings: {cloudError}</Hint><div class="frow"><Button size="sm" onclick={() => loadCloud()}>Retry</Button></div></div>
            {:else}
              <div><Hint role="status">Loading the cloud settings…</Hint></div>
            {/if}
          </GroupBox>
        {/snippet}
      </ObsidianSettings>{/if}
    {/if}</div>
    <!-- /tab:obsidian -->
    <!-- tab:backup -->
    <div hidden={cur !== 'backup' && cur !== 'phones'}>{#if visited.backup || visited.phones}
      {#if cloud}
        <BackupPhonesPage destination={cur === 'phones' ? 'phones' : 'backup'} {cloud} {sizes} {rec} {recError} {recPending} {actionRequest} {cancelRequest} onmodel={receiveBackupModel} loadRec={loadRecoveryStatus} err={cloudErr} run={cloudDo} setOption={cloudOpt} reload={loadCloud} onrecover={openRecover} onform={open => { backupForm = open; if (!open) navigationBlocked = '' }} />
      {:else if cloudError}
        <div class="set-calm"><Hint tone="error" role="alert">Could not load the cloud settings: {cloudError}</Hint><div class="frow"><Button size="sm" onclick={() => loadCloud()}>Retry</Button></div></div>
      {:else}
        <div class="set-calm"><Hint role="status">Loading the cloud settings…</Hint></div>
      {/if}
    {/if}</div>
    <!-- /tab:backup -->
  </div>
  </div>
</WinBody>
  </div>
</div>
{#if dirty.length || fromSetup || saveError}
<WinFoot>
  {#snippet start()}
    {#if dirty.length}<small class="set-foot-note" role="status">Not saved yet: {dirtyNames.join(', ')}.</small>
    {/if}
    {#if fromSetup}<Button disabled={busy} onclick={backToSetup}>Back to Setup</Button>{/if}
    {#if saveError}<Hint class="set-foot-err" tone="error" role="alert">Could not save: {saveError}</Hint>{/if}
  {/snippet}
  {#if dirty.length}
    <Button disabled={busy} onclick={discard}>Discard</Button>
    <Button variant={cur === 'ai' && primaryKey ? 'default' : 'pri'} keep disabled={busy} onclick={save}>{busy ? 'Saving…' : 'Save changes'}</Button>
  {/if}
</WinFoot>
{/if}
