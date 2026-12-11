import { create } from 'zustand'
import {
  applyNodeChanges, applyEdgeChanges, addEdge,
  type Node, type Edge, type Connection, type NodeChange, type EdgeChange,
} from '@xyflow/react'
import { graphToFlow, flowToGraph, resolveSourceType, canConnect } from './graph.js'
import { fetchCatalogue, saveWorkflow, updateWorkflow, createRun, stopRun as apiStopRun } from './api'
import type { Catalog, LumfloNodeData, NodeSpec, PortType } from './types'
import { PORT_VAR } from './types'

type LNode = Node<LumfloNodeData>

export interface RunLive {
  fps: number; e2e: number; dropped: number; rss: number; frames: number
  detectMs?: number; classifyMs?: number
}

// Live-run websocket, kept out of state (it isn't serialisable).
let liveWs: WebSocket | null = null

// Harness closures let the pure graph.js rules read the live flow graph.
function harness(nodes: LNode[], edges: Edge[]) {
  return {
    typeOf: (id: string) => nodes.find((n) => n.id === id)?.data.nodeType ?? '',
    incomingOf: (id: string, port: string): [string, string] | null => {
      const e = edges.find((x) => x.target === id && x.targetHandle === port)
      return e && e.sourceHandle ? [e.source, e.sourceHandle] : null
    },
    hasEdgeInto: (id: string, port: string) =>
      edges.some((x) => x.target === id && x.targetHandle === port),
  }
}

// Colour each edge by its source port's resolved type (filter passthrough and
// all) so a chained filter still carries the right colour.
function colourEdges(cat: Catalog, nodes: LNode[], edges: Edge[]): Edge[] {
  const h = harness(nodes, edges)
  return edges.map((e) => {
    const pt = e.sourceHandle
      ? (resolveSourceType(cat, h.typeOf, h.incomingOf, e.source, e.sourceHandle) as PortType | undefined)
      : undefined
    return pt ? { ...e, style: { ...e.style, stroke: `var(${PORT_VAR[pt]})`, strokeWidth: 1.6 } } : e
  })
}

interface FlowState {
  nodes: LNode[]
  edges: Edge[]
  catalog: Catalog
  wfName: string
  schema: number
  theme: 'dark' | 'light'
  error: string | null
  workflowId: number | null
  runId: number | null
  runState: 'idle' | 'running' | 'done' | 'error'
  preview: string | null
  records: any[]
  live: RunLive
  startRun: () => Promise<void>
  stopRun: () => Promise<void>
  onRunEvent: (msg: { event: string; data: any }) => void
  loadCatalogue: () => Promise<void>
  importGraph: (g: any) => void
  exportGraph: () => any
  onNodesChange: (c: NodeChange<LNode>[]) => void
  onEdgesChange: (c: EdgeChange[]) => void
  onConnect: (c: Connection) => void
  isValidConnection: (c: Connection | Edge) => boolean
  toggleTheme: () => void
  addNode: (nodeType: string) => void
  saveCurrent: () => Promise<{ ok: boolean; text: string }>
  spec: (nodeType: string) => NodeSpec | undefined
}

export const useFlow = create<FlowState>((set, get) => ({
  nodes: [],
  edges: [],
  catalog: {},
  wfName: '',
  schema: 1,
  theme: (localStorage.getItem('lumflo-theme') as 'dark' | 'light') || 'dark',
  error: null,
  workflowId: null,
  runId: null,
  runState: 'idle',
  preview: null,
  records: [],
  live: { fps: 0, e2e: 0, dropped: 0, rss: 0, frames: 0 },

  spec: (t) => get().catalog[t],

  loadCatalogue: async () => {
    try {
      const { nodes } = await fetchCatalogue()
      const cat: Catalog = {}
      for (const s of nodes) cat[s.type] = s
      set({ catalog: cat, error: null, edges: colourEdges(cat, get().nodes, get().edges) })
    } catch (e) {
      set({ error: `could not load node catalogue (is the backend running?) — ${String(e)}` })
    }
  },

  importGraph: (g) => {
    const flow = graphToFlow(g)
    set({
      nodes: flow.nodes as LNode[],
      edges: colourEdges(get().catalog, flow.nodes as LNode[], flow.edges),
      wfName: flow.meta.name,
      schema: flow.meta.schema,
      workflowId: null,
      runState: 'idle',
      preview: null,
      records: [],
    })
  },

  exportGraph: () =>
    flowToGraph({ nodes: get().nodes, edges: get().edges }, { schema: get().schema, name: get().wfName }),

  onNodesChange: (c) => set({ nodes: applyNodeChanges(c, get().nodes) }),
  onEdgesChange: (c) => set({ edges: applyEdgeChanges(c, get().edges) }),

  onConnect: (c) => {
    if (!get().isValidConnection(c)) return
    const { catalog, nodes } = get()
    set({ edges: colourEdges(catalog, nodes, addEdge(c, get().edges)) })
  },

  isValidConnection: (c) => {
    const { catalog, nodes, edges } = get()
    const h = harness(nodes, edges)
    return canConnect(catalog, h.typeOf, h.incomingOf, h.hasEdgeInto, c as Connection)
  },

  addNode: (nodeType) => {
    const n = get().nodes.length
    const id = `${nodeType.replace(/[^a-z]/g, '')}-${Date.now().toString(36).slice(-4)}`
    const node: LNode = {
      id,
      type: 'lumflo',
      position: { x: 220 + (n % 6) * 46, y: 230 + (n % 6) * 46 },
      data: { nodeType, params: {} },
    }
    set({ nodes: [...get().nodes, node] })
  },

  saveCurrent: async () => {
    try {
      const g = get().exportGraph()
      const id = get().workflowId
      const res = id
        ? await updateWorkflow(id, g.name || 'untitled', g)
        : await saveWorkflow(g.name || 'untitled', g)
      set({ workflowId: res.id })
      return { ok: true, text: id ? 'updated on backend' : 'saved to backend' }
    } catch (e) {
      return { ok: false, text: String(e) }
    }
  },

  startRun: async () => {
    let id = get().workflowId
    if (!id) {
      await get().saveCurrent()
      id = get().workflowId
      if (!id) { set({ error: 'could not save workflow before run', runState: 'error' }); return }
    }
    // Source comes from the first source.* node; file sources fall back to the
    // shipped demo clip until the Sources screen exists. ponytail: demo default.
    const srcNode = get().nodes.find((n) => n.data.nodeType.startsWith('source.'))
    const kind = srcNode ? srcNode.data.nodeType.split('.')[1] : 'file'
    const path = (srcNode?.data.params as any)?.path
    const source = path || 'tests/fixtures/vtest.avi'
    try {
      const run = await createRun(id, kind, source, { max_frames: 80 })
      set({
        runId: run.id, runState: 'running', records: [], preview: null, error: null,
        live: { fps: 0, e2e: 0, dropped: 0, rss: 0, frames: 0 },
      })
      liveWs = new WebSocket(`ws://${location.host}/ws/runs/${run.id}/`)
      liveWs.onmessage = (ev) => get().onRunEvent(JSON.parse(ev.data))
      liveWs.onerror = () => {}
    } catch (e) {
      set({ runState: 'error', error: String(e) })
    }
  },

  stopRun: async () => {
    const id = get().runId
    if (id) { try { await apiStopRun(id) } catch { /* ignore */ } }
    if (liveWs) { liveWs.close(); liveWs = null }
    set({ runState: 'idle' })
  },

  onRunEvent: ({ event, data }) => {
    if (event === 'frame') {
      set({ preview: `data:image/jpeg;base64,${data.jpeg}` })
    } else if (event === 'stats') {
      const nodes = get().nodes
      const msOf = (t: string) => {
        const n = nodes.find((x) => x.data.nodeType === t)
        return n ? data.nodes?.[n.id] : undefined
      }
      set({
        live: {
          fps: data.fps ?? 0, e2e: data.e2e_ms ?? 0, dropped: data.dropped ?? 0,
          rss: data.rss_mb ?? 0, frames: data.frame_id ?? 0,
          detectMs: msOf('detect'), classifyMs: msOf('classify'),
        },
      })
    } else if (event === 'record') {
      set({ records: [...get().records, data].slice(-50) })
    } else if (event === 'done') {
      if (liveWs) { liveWs.close(); liveWs = null }
      set({
        runState: data.status === 'error' ? 'error' : 'done',
        error: data.error || get().error,
        live: { ...get().live, dropped: data.dropped ?? get().live.dropped, frames: data.frames ?? get().live.frames },
      })
    }
  },

  toggleTheme: () => {
    const theme = get().theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('lumflo-theme', theme)
    document.documentElement.setAttribute('data-theme', theme)
    set({ theme })
  },
}))
