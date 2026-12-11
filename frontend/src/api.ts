// Thin REST client. The Vite dev proxy routes /api -> Django :8000 (same origin,
// so no CSRF token needed: DRF default auth leaves these requests unauthenticated
// and AllowAny permits them).
import type { NodeSpec, PortType } from './types'

async function j(path: string, init?: RequestInit) {
  const r = await fetch(path, init && { headers: { 'Content-Type': 'application/json' }, ...init })
  if (!r.ok) throw new Error(`${init?.method ?? 'GET'} ${path} -> ${r.status}: ${await r.text()}`)
  return r.json()
}

export interface Catalogue { nodes: NodeSpec[]; port_colors: Record<PortType, string> }
export const fetchCatalogue = (): Promise<Catalogue> => j('/api/nodes/')
export const listWorkflows = () => j('/api/workflows/')
export const saveWorkflow = (name: string, graph: unknown) =>
  j('/api/workflows/', { method: 'POST', body: JSON.stringify({ name, graph }) })
export const validateGraph = (graph: unknown) =>
  fetch('/api/workflows/validate/', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph }),
  }).then(async (r) => ({ ok: r.ok, body: await r.json() }))

export const updateWorkflow = (id: number, name: string, graph: unknown) =>
  j(`/api/workflows/${id}/`, { method: 'PUT', body: JSON.stringify({ name, graph }) })

export const createRun = (wfId: number, source_kind: string, source: string, params: object) =>
  j(`/api/workflows/${wfId}/runs/`, { method: 'POST', body: JSON.stringify({ source_kind, source, params }) })

export const stopRun = (runId: number) =>
  j(`/api/runs/${runId}/stop/`, { method: 'POST', body: JSON.stringify({}) })
