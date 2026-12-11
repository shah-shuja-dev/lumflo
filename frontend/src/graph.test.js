// Round-trip check: load the two shipped demo graphs, convert to React Flow and
// back, and assert the structure survives. Run: `npm test` (node --test).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { graphToFlow, flowToGraph } from './graph.js'

const here = dirname(fileURLToPath(import.meta.url))
const wf = (name) => JSON.parse(readFileSync(join(here, '..', '..', 'workflows', name), 'utf8'))

// Edges compared as a set of "from->to" strings (order is not significant).
const edgeKeys = (g) => g.edges.map((e) => `${e.from[0]}.${e.from[1]}->${e.to[0]}.${e.to[1]}`).sort()

for (const name of ['people-count.json', 'vehicle-type.json']) {
  test(`round-trips ${name}`, () => {
    const g = wf(name)
    const flow = graphToFlow(g)
    const back = flowToGraph(flow, flow.meta)

    assert.equal(back.schema, g.schema)
    assert.equal(back.name, g.name)
    assert.equal(back.nodes.length, g.nodes.length)
    assert.deepEqual(edgeKeys(back), edgeKeys(g))
    // these demos carry pos, so node ids, types and positions survive exactly
    for (const orig of g.nodes) {
      const got = back.nodes.find((n) => n.id === orig.id)
      assert.ok(got, `node ${orig.id} missing after round-trip`)
      assert.equal(got.type, orig.type)
      assert.deepEqual(got.pos, orig.pos)
    }
  })
}

test('lays out nodes that arrive without a pos', () => {
  const g = { schema: 1, name: 't', nodes: [{ id: 'a', type: 'source.file' }, { id: 'b', type: 'preview' }], edges: [{ from: ['a', 'frame'], to: ['b', 'frame'] }] }
  const flow = graphToFlow(g)
  assert.equal(flow.nodes.length, 2)
  for (const n of flow.nodes) assert.ok(Number.isFinite(n.position.x) && Number.isFinite(n.position.y))
})

// ---- connection validity (filter polymorphism) ----------------------------
import { resolveSourceType, canConnect } from './graph.js'

const CAT = {
  'source.file': { inputs: {}, outputs: { frame: 'frame' }, passthrough: [] },
  detect: { inputs: { frame: 'frame' }, outputs: { detections: 'detections' }, passthrough: [] },
  crop: { inputs: { frame: 'frame', detections: 'detections' }, outputs: { crops: 'crops' }, passthrough: [] },
  classify: { inputs: { crops: 'crops' }, outputs: { labels: 'labels' }, passthrough: [] },
  filter: { inputs: { in: 'detections' }, outputs: { out: 'detections' }, passthrough: ['in', 'out'] },
  serialize: { inputs: { labels: 'labels', detections: 'detections', masks: 'masks' }, outputs: { records: 'records' }, passthrough: [] },
}

// nodes: { id: type }. edges: { source, sourceHandle, target, targetHandle }.
function harness(nodes, edges) {
  return {
    typeOf: (id) => nodes[id],
    incomingOf: (id, port) => {
      const e = edges.find((x) => x.target === id && x.targetHandle === port)
      return e ? [e.source, e.sourceHandle] : null
    },
    hasEdgeInto: (id, port) => edges.some((x) => x.target === id && x.targetHandle === port),
  }
}

test('filter fed labels resolves its out port to labels', () => {
  const nodes = { cls: 'classify', flt: 'filter' }
  const edges = [{ source: 'cls', sourceHandle: 'labels', target: 'flt', targetHandle: 'in' }]
  const h = harness(nodes, edges)
  assert.equal(resolveSourceType(CAT, h.typeOf, h.incomingOf, 'flt', 'out'), 'labels')
})

test('filter out (resolved to labels) connects to serialize.labels', () => {
  const nodes = { cls: 'classify', flt: 'filter', ser: 'serialize' }
  const edges = [{ source: 'cls', sourceHandle: 'labels', target: 'flt', targetHandle: 'in' }]
  const h = harness(nodes, edges)
  assert.equal(canConnect(CAT, h.typeOf, h.incomingOf, h.hasEdgeInto,
    { source: 'flt', sourceHandle: 'out', target: 'ser', targetHandle: 'labels' }), true)
})

test('frame -> filter.in is refused (filter takes detections or labels)', () => {
  const nodes = { src: 'source.file', flt: 'filter' }
  const h = harness(nodes, [])
  assert.equal(canConnect(CAT, h.typeOf, h.incomingOf, h.hasEdgeInto,
    { source: 'src', sourceHandle: 'frame', target: 'flt', targetHandle: 'in' }), false)
})

test('frame -> classify.crops is refused (type mismatch)', () => {
  const nodes = { src: 'source.file', cls: 'classify' }
  const h = harness(nodes, [])
  assert.equal(canConnect(CAT, h.typeOf, h.incomingOf, h.hasEdgeInto,
    { source: 'src', sourceHandle: 'frame', target: 'cls', targetHandle: 'crops' }), false)
})

test('a second edge into an already-wired input is refused', () => {
  const nodes = { det: 'detect', crop: 'crop', det2: 'detect' }
  const edges = [{ source: 'det', sourceHandle: 'detections', target: 'crop', targetHandle: 'detections' }]
  const h = harness(nodes, edges)
  assert.equal(canConnect(CAT, h.typeOf, h.incomingOf, h.hasEdgeInto,
    { source: 'det2', sourceHandle: 'detections', target: 'crop', targetHandle: 'detections' }), false)
})
