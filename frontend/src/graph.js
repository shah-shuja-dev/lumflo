// Converter between the engine workflow graph (plan.md section 5) and React
// Flow's node/edge shape. Kept as plain ESM .js so `node --test` runs it with
// no build step (CLAUDE.md: no new test framework). This is the one piece of
// real logic in the scaffold, so it carries the round-trip check in graph.test.js.

/**
 * @typedef {{id:string,type:string,params?:object,pos?:[number,number]}} GNode
 * @typedef {{from:[string,string],to:[string,string]}} GEdge
 * @typedef {{schema:number,name:string,nodes:GNode[],edges:GEdge[]}} Graph
 */

// Deterministic fallback layout for nodes that arrive without a `pos`
// (plan.md section 5's example omits positions). Staggered so edges are visible.
function layoutPos(i) {
  return [60 + (i % 4) * 300, 80 + Math.floor(i / 4) * 220 + (i % 2) * 90]
}

/**
 * Engine graph -> React Flow { nodes, edges }. Structural only: port names ride
 * on sourceHandle/targetHandle; port colour is resolved at render time from the
 * node catalogue (filter is polymorphic, so colour can't be decided here).
 * @param {Graph} g
 */
export function graphToFlow(g) {
  const nodes = (g.nodes || []).map((n, i) => {
    const [x, y] = n.pos && n.pos.length === 2 ? n.pos : layoutPos(i)
    return {
      id: n.id,
      type: 'lumflo',
      position: { x, y },
      data: { nodeType: n.type, params: n.params || {} },
    }
  })
  const edges = (g.edges || []).map((e) => {
    const [sn, sp] = e.from
    const [dn, dp] = e.to
    return {
      id: `${sn}.${sp}->${dn}.${dp}`,
      source: sn,
      sourceHandle: sp,
      target: dn,
      targetHandle: dp,
    }
  })
  return { nodes, edges, meta: { schema: g.schema ?? 1, name: g.name || '' } }
}

/**
 * React Flow { nodes, edges } -> engine graph. Inverse of graphToFlow; keeps
 * schema, name, params and position so a load/edit/save round-trips.
 * @param {{nodes:any[],edges:any[]}} flow
 * @param {{schema?:number,name?:string}} [meta]
 * @returns {Graph}
 */
export function flowToGraph(flow, meta = {}) {
  const nodes = flow.nodes.map((n) => {
    const out = { id: n.id, type: n.data.nodeType }
    if (n.data.params && Object.keys(n.data.params).length) out.params = n.data.params
    out.pos = [Math.round(n.position.x), Math.round(n.position.y)]
    return out
  })
  const edges = flow.edges.map((e) => ({
    from: [e.source, e.sourceHandle],
    to: [e.target, e.targetHandle],
  }))
  return { schema: meta.schema ?? 1, name: meta.name ?? '', nodes, edges }
}

// ---- connection validity (mirrors engine/graph.py _check_types) ------------
// filter is polymorphic: its 'out' type is whatever feeds its 'in'. Resolve it
// by following edges back, recursively, with a seen-set against cycles — the
// same resolution the server validator does in topological order.
/**
 * @param {object} catalog  type -> NodeSpec ({inputs,outputs,passthrough})
 * @param {(id:string)=>string} nodeTypeOf
 * @param {(id:string,port:string)=>[string,string]|null} incomingOf  edge into (id,port)
 * @returns {string|undefined} the port's payload type, or undefined if unknowable
 */
export function resolveSourceType(catalog, nodeTypeOf, incomingOf, nodeId, port, seen = new Set()) {
  const spec = catalog[nodeTypeOf(nodeId)]
  if (!spec) return undefined
  if (!spec.passthrough.includes(port)) return spec.outputs[port]
  if (seen.has(nodeId)) return undefined
  seen.add(nodeId)
  const inPort = spec.passthrough.find((p) => Object.prototype.hasOwnProperty.call(spec.inputs, p))
  const inc = inPort ? incomingOf(nodeId, inPort) : null
  if (!inc) return undefined // unwired filter: type not yet known
  return resolveSourceType(catalog, nodeTypeOf, incomingOf, inc[0], inc[1], seen)
}

/**
 * Can this connection be made? One edge per input port, and type match, with
 * filter's polymorphic in/out. When the source type can't be known yet (an
 * unwired filter), stay lenient and let the server validator decide on Run.
 * @param {(id:string,port:string)=>boolean} hasEdgeInto
 * @param {{source?:string,sourceHandle?:string|null,target?:string,targetHandle?:string|null}} c
 */
export function canConnect(catalog, nodeTypeOf, incomingOf, hasEdgeInto, c) {
  const { source, sourceHandle, target, targetHandle } = c
  if (!source || !target || !sourceHandle || !targetHandle) return false
  if (source === target) return false
  if (hasEdgeInto(target, targetHandle)) return false
  const dstSpec = catalog[nodeTypeOf(target)]
  if (!dstSpec) return false
  const st = resolveSourceType(catalog, nodeTypeOf, incomingOf, source, sourceHandle)
  if (dstSpec.passthrough.includes(targetHandle)) {
    return st === undefined || st === 'detections' || st === 'labels'
  }
  const dt = dstSpec.inputs[targetHandle]
  if (!dt) return false
  return st === undefined || st === dt
}
