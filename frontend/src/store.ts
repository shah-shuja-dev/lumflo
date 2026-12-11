import { create } from 'zustand'
import {
  applyNodeChanges, applyEdgeChanges, addEdge,
  type Node, type Edge, type Connection, type NodeChange, type EdgeChange,
} from '@xyflow/react'
import { graphToFlow, flowToGraph, resolveSourceType, canConnect } from './graph.js'
import { fetchCatalogue } from './api'
import type { Catalog, LumfloNodeData, NodeSpec, PortType } from './types'
import { PORT_VAR } from './types'

type LNode = Node<LumfloNodeData>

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
    set({ edges: colourEdges(catalog, nodes, addEdge(c, get().edges)) })
  },

  isValidConnection: (c) => {
    const { catalog, nodes, edges } = get()
    const h = harness(nodes, edges)
    return canConnect(catalog, h.typeOf, h.incomingOf, h.hasEdgeInto, c as Connection)
  },

  toggleTheme: () => {
    const theme = get().theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('lumflo-theme', theme)
    document.documentElement.setAttribute('data-theme', theme)
    set({ theme })
  },
}))
