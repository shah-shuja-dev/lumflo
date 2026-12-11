import { useRef } from 'react'
import {
  Play, ChevronDown, Square, Save, Menu, Upload, Download, Sun, Moon,
  ChevronLeft, ChevronRight, X,
} from 'lucide-react'
import { useFlow } from '../store'

export default function TopBar({ onRun, onStop, onSave, onImport, onExport }: {
  onRun: () => void; onStop: () => void; onSave: () => void; onImport: (g: unknown) => void; onExport: () => void
}) {
  const wfName = useFlow((s) => s.wfName)
  const theme = useFlow((s) => s.theme)
  const toggleTheme = useFlow((s) => s.toggleTheme)
  const file = useRef<HTMLInputElement>(null)

  const pick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    if (!f) return
    f.text().then((t) => onImport(JSON.parse(t))).catch(() => alert('not valid workflow JSON'))
    e.target.value = ''
  }

  return (
    <>
      <div id="topbar">
        <div id="logo">
          <svg width="40" height="40" viewBox="0 0 48 48" fill="none">
            <circle cx="24" cy="24" r="17" stroke="var(--text)" strokeWidth="3" opacity=".9" />
            <path d="M10 30 C18 30,20 18,27 18 S38 24,40 18" stroke="var(--text)" strokeWidth="3" strokeLinecap="round" fill="none" />
            <circle cx="43.5" cy="19.5" r="4.6" fill="var(--logo-dot)" />
          </svg>
          <b>LumFlo</b>
        </div>
        <div id="tabs">
          <button className="btn">Workflow</button>
          <button className="btn">Edit</button>
          <button className="btn">Help</button>
        </div>
        <div className="runsplit">
          <button className="btn run" onClick={onRun}><Play size={16} /> Run</button>
          <button className="btn" aria-label="run options"><ChevronDown size={16} /></button>
        </div>
        <button className="btn icon" aria-label="stop" onClick={onStop}><Square size={16} /></button>
        <button className="btn icon" aria-label="save" onClick={onSave}><Save size={16} /></button>
        <button className="btn icon" aria-label="import" onClick={() => file.current?.click()}><Upload size={16} /></button>
        <button className="btn icon" aria-label="export" onClick={onExport}><Download size={16} /></button>
        <button className="btn icon" aria-label="toggle theme" onClick={toggleTheme}>
          {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
        </button>
        <button className="btn icon" aria-label="menu"><Menu size={16} /></button>
        <input ref={file} type="file" accept="application/json,.json" hidden onChange={pick} />
      </div>
      <div id="wfname">
        <ChevronLeft size={14} />
        <b>{wfName || 'untitled'}</b>
        <X size={14} />
        <ChevronRight size={14} />
      </div>
    </>
  )
}
