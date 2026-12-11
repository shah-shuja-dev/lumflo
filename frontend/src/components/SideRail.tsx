// Right rail: live preview + results, both fed by run events from the store.
import { useFlow } from '../store'

export default function SideRail() {
  const preview = useFlow((s) => s.preview)
  const records = useFlow((s) => s.records)
  const runState = useFlow((s) => s.runState)

  return (
    <div id="rail">
      <div>
        <div className="label">Live preview <em>{runState === 'running' ? '— live' : '— idle'}</em></div>
        <div className="video">
          {preview
            ? <img src={preview} alt="live frame" style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            : 'preview appears here on Run'}
        </div>
      </div>
      <div>
        <div className="label">Results <em>{records.length ? `${records.length} rows` : 'JSON'}</em></div>
        <div className="tr h"><span>#</span><span>label</span><span>score</span></div>
        {records.length === 0 ? (
          <div className="tr"><span>—</span><span>no run yet</span><span /></div>
        ) : (
          records.slice(-8).map((r, i) => {
            const score = r.label_score ?? r.score
            return (
              <div className="tr" key={i}>
                <span>{r.id ?? i}</span>
                <span>{String(r.label ?? r.class_name ?? '—')}</span>
                <span className="sc">{typeof score === 'number' ? score.toFixed(2) : ''}</span>
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
