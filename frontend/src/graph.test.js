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
