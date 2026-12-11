export type PortType = 'frame' | 'detections' | 'crops' | 'labels' | 'masks' | 'records'

export interface NodeSpec {
  type: string
  inputs: Record<string, PortType>
  outputs: Record<string, PortType>
  required_params: string[]
  required_inputs: string[]
  is_source: boolean
  passthrough: string[]
}

export type Catalog = Record<string, NodeSpec>

// React Flow node data must be an index signature; keep nodeType + params on it.
export interface LumfloNodeData extends Record<string, unknown> {
  nodeType: string
  params: Record<string, unknown>
}

// Port type -> CSS colour variable (mirrors engine PORT_COLORS / plan 5.1).
export const PORT_VAR: Record<PortType, string> = {
  frame: '--blue', detections: '--yellow', crops: '--violet',
  labels: '--green', masks: '--pink', records: '--white',
}
