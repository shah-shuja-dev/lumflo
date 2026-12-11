// Right rail: live preview + results. Both are placeholders in the scaffold —
// they fill once the Run websocket (next Phase 3 slice) streams frame/record
// events. Kept visible so the layout matches the approved screen.
export default function SideRail() {
  return (
    <div id="rail">
      <div>
        <div className="label">Live preview <em>— idle</em></div>
        <div className="video">preview appears here on Run</div>
      </div>
      <div>
        <div className="label">Results <em>JSON</em></div>
        <div className="tr h"><span>#</span><span>label</span><span>score</span></div>
        <div className="tr"><span>—</span><span>no run yet</span><span></span></div>
      </div>
    </div>
  )
}
