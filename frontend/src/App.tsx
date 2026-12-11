import { useEffect, useState } from 'react'
import { ReactFlow, ReactFlowProvider, useReactFlow } from '@xyflow/react'
import { Plus, Minus, Maximize, Map as MapCtl, History, Box, Video, Sun, Settings } from 'lucide-react'
import LumfloNode from './nodes/LumfloNode'
import TopBar from './components/TopBar'
import SideRail from './components/SideRail'
import { useFlow } from './store'
import { validateGraph } from './api'
import demo from '../../workflows/people-count.json'

const nodeTypes = { lumflo: LumfloNode }

function ToolRail() {
  const { zoomIn, zoomOut, fitView } = useReactFlow()
  return (
    <div id="tools">
      <button className="btn" aria-label="zoom in" onClick={() => zoomIn()}><Plus size={18} /></button>
      <button className="btn" aria-label="zoom out" onClick={() => zoomOut()}><Minus size={18} /></button>
      <button className="btn" aria-label="fit view" onClick={() => fitView({ padding: 0.2 })}><Maximize size={18} /></button>
      <button className="btn" aria-label="minimap"><MapCtl size={18} /></button>
    </div>
  )
}

function Dock() {
  const catalog = useFlow((s) => s.catalog)
  const addNode = useFlow((s) => s.addNode)
  const [open, setOpen] = useState(false)
  const types = Object.keys(catalog)
  return (
    <>
      {open && types.length > 0 && (
        <div id="palette" className="card">
          <div className="palette-grid">
            {types.map((t) => (
              <button key={t} className="chip" onClick={() => { addNode(t); setOpen(false) }}>{t}</button>
            ))}
          </div>
        </div>
      )}
      <div id="dock">
        <div className="status">
          <b>Idle</b>
          <div className="m"><span>00:00</span><span>— fps</span></div>
        </div>
        <div className="tabs">
          <button className={`btn${open ? ' on' : ''}`} aria-label="add node" onClick={() => setOpen((v) => !v)}><Plus size={18} /></button>
          <button className="btn" aria-label="history"><History size={18} /></button>
          <button className="btn" aria-label="models"><Box size={18} /></button>
          <button className="btn" aria-label="sources"><Video size={18} /></button>
          <button className="btn" aria-label="theme"><Sun size={18} /></button>
          <button className="btn" aria-label="settings"><Settings size={18} /></button>
        </div>
      </div>
    </>
  )
}

function Editor() {
  const { nodes, edges, onNodesChange, onEdgesChange, onConnect, isValidConnection,
    importGraph, exportGraph, loadCatalogue, saveCurrent, theme } = useFlow()
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    loadCatalogue().then(() => importGraph(demo))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const onRun = async () => {
    const { ok, body } = await validateGraph(exportGraph())
    setMsg({ ok, text: ok ? 'graph valid' : (body.error ?? 'invalid graph') })
  }
  const onSave = async () => setMsg(await saveCurrent())
  const onExport = () => {
    const blob = new Blob([JSON.stringify(exportGraph(), null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `${exportGraph().name || 'workflow'}.json`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  return (
    <div id="stage">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        isValidConnection={isValidConnection}
        style={{ width: 'calc(100% - 340px)' }}
        fitView
        fitViewOptions={{ padding: 0.25 }}
        minZoom={0.2}
      />
      <TopBar onRun={onRun} onSave={onSave} onImport={importGraph} onExport={onExport} />
      {msg && (
        <div className="stats l" role="status" style={{ top: 118, bottom: 'auto', color: msg.ok ? 'var(--run)' : 'var(--red)' }}>
          {msg.text}
        </div>
      )}
      <SideRail />
      <ToolRail />
      <Dock />
      <div className="stats l"><div>FPS<b>—</b></div><div>DETECT<b>—</b></div><div>CLASSIFY<b>—</b></div></div>
      <div className="stats r"><div>DROPPED<b>0</b></div><div>RAM<b>—</b></div><div>NODES<b>{nodes.length}</b></div></div>
    </div>
  )
}

export default function App() {
  return (
    <ReactFlowProvider>
      <Editor />
    </ReactFlowProvider>
  )
}
