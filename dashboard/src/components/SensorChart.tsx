import { lazy, Suspense } from "react";
import { humanize } from "../format";

// Recharts is loaded on demand so it stays out of the main bundle (M10-Q5).
const SensorBars = lazy(() => import("./SensorBars"));

interface Props {
  counts: Record<string, number>;
}

/** Findings by sensor: one series, one hue, sorted by count, with a table view for screen readers. */
export function SensorChart({ counts }: Props) {
  const data = Object.entries(counts)
    .filter(([, n]) => n > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([sensor, count]) => ({ sensor, name: humanize(sensor), count }));
  const height = Math.max(120, data.length * 36 + 24);
  return (
    <figure>
      <div aria-hidden="true" style={{ height }}>
        <Suspense fallback={null}>
          <SensorBars data={data} height={height} />
        </Suspense>
      </div>
      <table className="sr-only">
        <caption>Findings by sensor</caption>
        <thead>
          <tr>
            <th scope="col">Sensor</th>
            <th scope="col">Findings</th>
          </tr>
        </thead>
        <tbody>
          {data.map((row) => (
            <tr key={row.sensor}>
              <th scope="row">{row.name}</th>
              <td>{row.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
