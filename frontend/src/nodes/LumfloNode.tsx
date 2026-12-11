import { Handle, Position, type NodeProps, type Node } from '@xyflow/react'
import { useFlow } from '../store'
import type { LumfloNodeData, PortType } from '../types'

const TITLE: Record<string, string> = {
  'source.file': 'Source', 'source.image': 'Source', 'source.webcam': 'Source',
  'source.rtsp': 'Source', detect: 'Detect', crop: 'Crop', classify: 'Classify',
  filter: 'Filter', serialize: 'Serialize', preview: 'Live preview', results: 'Results',
}

// A port rendered inline (relative) so React Flow anchors the edge to its real
// position; the coloured dot is the base .react-flow__handle styling.
function Port({ kind, portType, id }: { kind: 'source' | 'target'; portType: PortType; id: string }) {
  return (
    <Handle
      type={kind}
      id={id}
      position={kind === 'source' ? Position.Right : Position.Left}
      className={`p-${portType}`}
      style={{ position: 'relative', transform: 'none', top: 'auto', left: 'auto', right: 'auto' }}
    />
  )
}

const FIELD_KEYS = ['model', 'camera', 'conf', 'confidence', 'padding', 'format', 'fps', 'topk']

export default function LumfloNode({ data, selected }: NodeProps<Node<LumfloNodeData>>) {
  const spec = useFlow((s) => s.catalog[data.nodeType])
  const inputs = spec ? Object.entries(spec.inputs) : []
  const outputs = spec ? Object.entries(spec.outputs) : []
  const fields = Object.entries(data.params).filter(([k]) => FIELD_KEYS.includes(k)).slice(0, 3)

  return (
    <div className={`lf-node${selected ? ' selected-node' : ''}`}>
      <div className="label">{TITLE[data.nodeType] ?? data.nodeType}</div>
      <div className="card">
        <div className="panel">
          {outputs.map(([name, t]) => (
            <div className="row out" key={`o-${name}`}>
              <span>{name}</span>
              <Port kind="source" portType={t} id={name} />
            </div>
          ))}
          {inputs.map(([name, t]) => (
            <div className="row" key={`i-${name}`}>
              <Port kind="target" portType={t} id={name} />
              <span>{name}</span>
            </div>
          ))}
          {fields.map(([k, v]) => (
            <div className="field" key={k}><small>{k}</small>{String(v)}</div>
          ))}
        </div>
      </div>
    </div>
  )
}
