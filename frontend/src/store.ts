import { create } from 'zustand'
import {
  applyNodeChanges, applyEdgeChanges, addEdge,
  type Node, type Edge, type Connection, type NodeChange, type EdgeChange,
} from '@xyflow/react'
import { graphToFlow, flowToGraph } from './graph.js'
import { fetchCatalogue } from './api'
import type { Catalog, LumfloNodeData, NodeSpec, PortType } from './types'
import { PORT_VAR } from './types'

type LNode = Node<LumfloNodeData>

// Static output type of a port. filter is polymorphic (passthrough): its real
// type depends on what feeds its 'in' port, so we can't know it structurally.
// ponytail: approximate passthrough as 'detections' for edge colour only; the
// demos have no filter, and the server validator remains the source of truth.
function outType(cat: Catalog, nodeType: string, port: string): PortType | undefined {
  const spec = cat[nodeType]
  if (!spec) return undefined
  if (spec.passthrough.includes(port)) return 'detections'
  return spec.outputs[port]
}

function colourEdges(cat: Catalog, nodes: LNode[], edges: Edge[]): Edge[] {
  const typeOf = (id: string) => nodes.find((n) => n.id === id)?.data.nodeType
  return edges.map((e) => {
    const nt = e.source ? typeOf(e.source) : undefined
    const pt = nt && e.sourceHandle ? outType(cat, nt, e.sourceHandle) : undefined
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
  loadCatalogue: () => Promise<void>
  importGraph: (g: any) => void
  exportGraph: () => any
  onNodesChange: (c: NodeChange<LNode>[]) => void
  onEdgesChange: (c: EdgeChange[]) => void
  onConnect: (c: Connection) => void
  isValidConnection: (c: Connection | Edge) => boolean
  toggleTheme: () => void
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
    })
  },

  exportGraph: () =>
    flowToGraph({ nodes: get().nodes, edges: get().edges }, { schema: get().schema, name: get().wfName }),

  onNodesChange: (c) => set({ nodes: applyNodeChanges(c, get().nodes) }),
  onEdgesChange: (c) => set({ edges: applyEdgeChanges(c, get().edges) }),

  onConnect: (c) => {
    if (!get().isValidConnection(c)) return
    const { catalog, nodes } = get()
    const next = addEdge(c, get().edges)
    set({ edges: colourEdges(catalog, nodes, next) })
  },

  // Mirror the server validator's edge rules (engine/graph.py _check_types):
  // one edge per input port, and type match — with filter's polymorphic in/out.
  isValidConnection: (c) => {
    const { source, sourceHandle, target, targetHandle } = c as Connection
    if (!source || !target || !sourceHandle || !targetHandle) return false
    if (source === target) return false
    const { catalog, edges, nodes } = get()
    if (edges.some((e) => e.target === target && e.targetHandle === targetHandle)) return false
    const srcType = catalog[nodes.find((n) => n.id === source)?.data.nodeType ?? '']
    const dstSpec = catalog[nodes.find((n) => n.id === target)?.data.nodeType ?? '']
    if (!srcType || !dstSpec) return false
    const st = srcType.passthrough.includes(sourceHandle) ? 'detections' : srcType.outputs[sourceHandle]
    if (!st) return false
    if (dstSpec.passthrough.includes(targetHandle)) return st === 'detections' || st === 'labels'
    return st === dstSpec.inputs[targetHandle]
  },

  toggleTheme: () => {
    const theme = get().theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('lumflo-theme', theme)
    document.documentElement.setAttribute('data-theme', theme)
    set({ theme })
  },
}))
