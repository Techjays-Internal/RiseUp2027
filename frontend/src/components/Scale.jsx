import { scalePositions, signed } from "../format.js";

// One value of the answer: the raw forecast as a hollow tick, the corrected value as a
// filled marker, and the shift between them as a band.
export default function Scale({ label, raw, corrected, unit, kind }) {
  const pos = scalePositions(raw, corrected, kind);
  const left = Math.min(pos.raw, pos.corrected);
  const width = Math.abs(pos.corrected - pos.raw);
  const shift = signed(corrected - raw, unit);
  return (
    <div className="scale" role="group" aria-label={`${label}: ${corrected} ${unit}, forecast ${raw} ${unit}, ${shift}`}>
      <div className="scale-head">
        <span className="scale-label">{label}</span>
        <span className="scale-value">
          {corrected.toFixed(1)}
          <small>{unit}</small>
        </span>
      </div>
      <div className="track" aria-hidden="true">
        <span className="band" style={{ left: `${left}%`, width: `${width}%` }} />
        <span className="tick raw" style={{ left: `${pos.raw}%` }} />
        <span className="tick corrected" style={{ left: `${pos.corrected}%` }} />
      </div>
      <p className="scale-foot">
        Forecast said {raw.toFixed(1)} {unit}, {shift === "no change" ? "kept as it is" : shift}
      </p>
    </div>
  );
}
