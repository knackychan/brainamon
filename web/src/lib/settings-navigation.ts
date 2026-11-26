export type Page = 'overview' | 'desktop' | 'library' | 'ai' | 'imports' | 'obsidian' | 'backup' | 'phones' | 'about'
export type SettingsTab = Page | 'general' | 'phone' | 'keys' | 'models' | 'local' | 'claude-code' | 'downloads' | 'tools' | 'sync' | 'app' | 'license'
export interface TabDef { id: Page; label: string; group: string; help: string }
export const TABS: TabDef[] = [
  { id: 'overview', label: 'Overview', group: 'Workspace', help: 'Your library and the tools that look after it.' },
  { id: 'desktop', label: 'Desktop behavior', group: 'Workspace', help: 'Choose how Brainamon starts and works on this PC.' },
  { id: 'library', label: 'Library folder', group: 'Workspace', help: 'Where your library lives on this PC.' },
  { id: 'ai', label: 'Wiskit & AI', group: 'Library tools', help: 'Manage providers, models and AI tools.' },
  { id: 'imports', label: 'Imports & downloads', group: 'Library tools', help: 'Tools and sources for bringing content into your library.' },
  { id: 'obsidian', label: 'Obsidian & map', group: 'Library tools', help: 'Your vault, knowledge map and phone sync.' },
  { id: 'backup', label: 'Backup & recovery', group: 'Backup & devices', help: 'Protect and recover your library with Google Drive.' },
  { id: 'phones', label: 'Paired phones', group: 'Backup & devices', help: 'Connect and manage phones that read your library.' },
  { id: 'about', label: 'Updates & support', group: 'Updates & support', help: 'Updates, diagnostics and support for Brainamon.' },
]
export interface Sec { tab: Page; id: string; title: string; words: string }
export const SECTIONS: Sec[] = [
    { tab: 'ai', id: 'set-s-models-wiskit', title: 'Wiskit', words: 'wiskit model provider anthropic claude openai gpt freellmapi turn on describe sort summaries video analysis' },
    { tab: 'ai', id: 'set-s-models-provider', title: 'Wiskit provider', words: 'openai anthropic provider assistant' },
    { tab: 'ai', id: 'set-s-models-model', title: 'Wiskit model', words: 'choose model assistant' },
    { tab: 'ai', id: 'set-s-model-refresh', title: 'Refresh model lists', words: 'refresh model lists providers reload' },
    { tab: 'ai', id: 'set-s-models-search', title: 'Search by meaning', words: 'search embeddings meaning semantic index provider' },
    { tab: 'ai', id: 'set-s-models-voice', title: 'Voice transcription', words: 'voice transcription audio speech whisper ffmpeg openai' },
    { tab: 'ai', id: 'set-s-keys-main', title: 'API keys', words: 'api key anthropic claude openai gpt get a key paste remove replace' },
    { tab: 'ai', id: 'set-s-keys-openai', title: 'OpenAI key', words: 'openai api key gpt transcription' },
    { tab: 'ai', id: 'set-s-keys-anthropic', title: 'Anthropic key', words: 'anthropic api key claude' },
    { tab: 'ai', id: 'set-s-ai-advanced', title: 'Other ways to use AI', words: 'advanced alternatives local freellmapi' },
    { tab: 'ai', id: 'set-s-keys-free', title: 'FreeLLMAPI', words: 'freellmapi free pool docker server address url api key' },
    { tab: 'ai', id: 'set-s-local', title: 'Local server', words: 'ollama lm studio local server address url api key model offline' },
    { tab: 'ai', id: 'set-s-cc-program', title: 'Claude Code program', words: 'claude code cli program path test login' },
    { tab: 'ai', id: 'set-s-cc-wiskit', title: 'Wiskit mode', words: 'use in wiskit claude code model' },
    { tab: 'ai', id: 'set-s-cc-approvals', title: 'Approvals', words: 'run requests without asking approve approval mcp tools' },
    { tab: 'backup', id: 'set-s-sync-status', title: 'Backup status', words: 'backup status progress overview safe' },
    { tab: 'backup', id: 'set-s-sync-task', title: 'Task', words: 'task queue progress saved work' },
    { tab: 'backup', id: 'set-s-sync-account', title: 'Google account', words: 'google drive account sign in again connect disconnect switch account change account storage back up' },
    { tab: 'backup', id: 'set-s-sync-account-more', title: 'Switch account or disconnect', words: 'google drive switch account disconnect change account' },
    { tab: 'backup', id: 'set-s-sync-uploads', title: 'Backup', words: 'backup upload status files videos canvases favourites pause resume reset turn on turn off' },
    { tab: 'backup', id: 'set-s-sync-backup-more', title: 'Reset backup', words: 'reset erase backup' },
    { tab: 'backup', id: 'set-s-sync-recovery', title: 'Recovery', words: 'recovery passphrase recovery file kit restore recover a library backup lost stolen formatted replacement pc keep this folder missing key wrong key lost key same folder' },
    { tab: 'backup', id: 'set-s-sync-recovery-more', title: 'Change passphrase or save another copy', words: 'change passphrase another copy forgot passphrase recovery file' },
    { tab: 'obsidian', id: 'set-s-sync-vault', title: 'Vault sync with phone', words: 'obsidian vault notes sync phone conflicts deletions folder drop' },
    { tab: 'phones', id: 'set-s-sync-pair', title: 'Phones', words: 'phones add a phone pair qr code encryption key phone page remove all phones unpair lost stolen new key rotate license phone sync' },
    { tab: 'phones', id: 'set-s-sync-phones-more', title: 'Remove all phones or phone page address', words: 'remove all phones unpair phone page address' },
    { tab: 'imports', id: 'set-s-tools-video', title: 'Video tools', words: 'ffmpeg ffprobe yt-dlp deno youtube ejs install winget video download analysis tools folder' },
    { tab: 'imports', id: 'set-s-tools-more', title: 'Tool folders', words: 'tools folder path install by hand manual' },
    { tab: 'imports', id: 'set-s-tools-browser', title: 'Browser tools', words: 'browser tools playwright python scrapers saved posts facebook instagram reddit import' },
    { tab: 'imports', id: 'set-s-browser-more', title: 'Remove browser tools', words: 'remove browser tools environment python folder install' },
    { tab: 'obsidian', id: 'set-s-obsidian-vault', title: 'Obsidian vault', words: 'obsidian vault create new vault existing vault knowledge graph open in obsidian move fredorama adopted reset reclaim take over pictures' },
    { tab: 'obsidian', id: 'set-s-obsidian-more', title: 'Change vault', words: 'vault copy path change folder adopted pages' },
    { tab: 'obsidian', id: 'set-s-obsidian-map', title: 'Knowledge map', words: 'knowledge map topics refresh map rebuild stale summaries index coverage wiskit' },
    { tab: 'imports', id: 'set-s-dl-logins', title: 'Site logins', words: 'site logins cookies cookies.txt sign in private posts facebook instagram reddit youtube forget test link' },
    { tab: 'imports', id: 'set-s-dl-watch', title: 'Watch folder', words: 'watch folder scraper csv downloads import' },
    { tab: 'library', id: 'set-s-app-folder', title: 'Library folder', words: 'version library folder data folder location move restart' },
    { tab: 'desktop', id: 'set-s-app-startup', title: 'Startup', words: 'start with windows startup wiskit desktop widget tray minimize reopen notice' },
    { tab: 'desktop', id: 'a-tray', title: 'Keep Brainamon in the system tray', words: 'tray background minimize notification area' },
    { tab: 'desktop', id: 'a-warm', title: 'Reopen instantly', words: 'warm memory 400 mb reopen resume window' },
    { tab: 'desktop', id: 'a-notice', title: 'Show a tray reminder', words: 'tray notice reminder closes window' },
    { tab: 'desktop', id: 'set-s-app-notify', title: 'Notifications', words: 'windows notifications toasts test alerts' },
    { tab: 'about', id: 'set-s-app-updates', title: 'Updates', words: 'updates update download install automatic' },
    { tab: 'about', id: 'set-s-app-about', title: 'About', words: 'about version privacy legal software license eula notices support contact' },
    { tab: 'about', id: 'set-s-app-diagnostics', title: 'Export diagnostics', words: 'diagnostics support logs zip export' },
    { tab: 'desktop', id: 'set-s-app-quit', title: 'Quit completely', words: 'quit stop exit background server' },
    { tab: 'about', id: 'set-s-license', title: 'Support & older receipts', words: 'support donate free license key activate remove replace sync gumroad receipt ko-fi' },
  ]

const defaults: Partial<Record<SettingsTab, string>> = {
  keys: 'set-s-keys-main', models: 'set-s-models-wiskit', local: 'set-s-local',
  'claude-code': 'set-s-cc-program', tools: 'set-s-tools-video', downloads: 'set-s-dl-logins',
  sync: 'set-s-sync-account', app: 'set-s-app-folder', license: 'set-s-license', phone: 'set-s-sync-pair',
}
export function resolveSettings(tab: SettingsTab, section = ''): { page: Page; target: string } {
  const target = section || defaults[tab] || ''
  const owner = SECTIONS.find(s => s.id === target)?.tab
    ?? (target === 'set-s-sync-board' ? 'backup' : undefined)
  const alias = tab === 'general' ? 'desktop' : tab === 'phone' ? 'phones' : tab
  return { page: owner ?? (TABS.some(t => t.id === alias) ? alias as Page : 'overview'), target }
}

export const ICONS: Record<Page, string> = {
  overview: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  desktop: 'M3 4h18v13H3zM12 17v4m-5 0h10', library: 'M3 6h6l2 2h10v12H3z',
  ai: 'm12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z',
  imports: 'M12 3v11m-4-4 4 4 4-4M4 14v6h16v-6',
  obsidian: 'm12 2 7 5-2 11-5 4-6-4L4 8zM12 2l-3 10 3 10m-3-10 8 6',
  backup: 'M6.5 18a4.5 4.5 0 0 1-.3-9A6 6 0 0 1 17.6 8a5 5 0 0 1 .4 10z',
  phones: 'M8 2h8l2 2v16l-2 2H8l-2-2V4zM10 5h4m-3 14h2',
  about: 'M12 2a10 10 0 1 0 .01 0M12 11v6m0-10v.1',
}
