// Recharts lives only in lazily loaded chunks (M10-Q5): this file is imported with React.lazy.
// Mark specs (dataviz): thin bars with a 2px surface gap between stacked segments, rounded data
// ends, recessive grid/axes, a legend for ≥ 2 series, text in text tokens, hover tooltips.
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { humanize } from "../../format";
import {
  AXIS_TICK,
  GRID,
  POSITION_COLOR,
  SERIES,
  SEVERITY_COLOR,
  SEVERITY_ORDER,
  SURFACE,
  TEXT_2,
  TOOLTIP_STYLE,
  sensorColor,
} from "../../theme";
import type { Row } from "./monitorData";

export type ChartKind = "overTime" | "sensorSeverity" | "activity" | "latency" | "tokens";

const legend = { wrapperStyle: { fontSize: 12, color: TEXT_2 }, itemSorter: null } as const;
const grid = <CartesianGrid stroke={GRID} strokeDasharray="2 4" vertical={false} />;
const gap = { stroke: SURFACE, strokeWidth: 2 } as const;

export default function MonitorChart({
  kind,
  data,
  series,
  height,
}: {
  kind: ChartKind;
  data: Row[];
  series?: string[];
  height: number;
}) {
  return (
    <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 560, height }}>
      {kind === "overTime" ? (
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          {grid}
          <XAxis dataKey="t" tick={AXIS_TICK} stroke={GRID} tickLine={false} />
          <YAxis allowDecimals={false} tick={AXIS_TICK} stroke={GRID} tickLine={false} />
          <Tooltip
            cursor={{ fill: GRID }}
            {...TOOLTIP_STYLE}
            formatter={(v, n) => [v, humanize(String(n))]}
          />
          <Legend {...legend} formatter={(v) => humanize(String(v))} />
          {(series ?? []).map((s, i, all) => (
            <Bar
              key={s}
              dataKey={s}
              stackId="f"
              fill={sensorColor(s)}
              {...gap}
              radius={i === all.length - 1 ? [4, 4, 0, 0] : 0}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      ) : kind === "sensorSeverity" ? (
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, bottom: 0, left: 8 }}>
          <CartesianGrid stroke={GRID} strokeDasharray="2 4" horizontal={false} />
          <XAxis type="number" allowDecimals={false} tick={AXIS_TICK} stroke={GRID} />
          <YAxis
            type="category"
            dataKey="name"
            width={150}
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            cursor={{ fill: GRID }}
            {...TOOLTIP_STYLE}
            formatter={(v, n) => [v, humanize(String(n))]}
          />
          <Legend {...legend} formatter={(v) => humanize(String(v))} />
          {SEVERITY_ORDER.map((sev, i) => (
            <Bar
              key={sev}
              dataKey={sev}
              stackId="s"
              fill={SEVERITY_COLOR[sev]}
              {...gap}
              radius={i === SEVERITY_ORDER.length - 1 ? [0, 4, 4, 0] : 0}
              barSize={18}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      ) : kind === "activity" ? (
        <BarChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -16 }}>
          {grid}
          <XAxis dataKey="t" tick={AXIS_TICK} stroke={GRID} tickLine={false} minTickGap={24} />
          <YAxis allowDecimals={false} tick={AXIS_TICK} stroke={GRID} tickLine={false} />
          <Tooltip
            cursor={{ fill: GRID }}
            {...TOOLTIP_STYLE}
            formatter={(v, n) => [v, n === "inlet" ? "Inlets" : "Outlets"]}
          />
          <Legend
            {...legend}
            formatter={(v) => (v === "inlet" ? "Inlets (data in)" : "Outlets (actions out)")}
          />
          <Bar
            dataKey="inlet"
            stackId="a"
            fill={POSITION_COLOR.inlet}
            {...gap}
            isAnimationActive={false}
          />
          <Bar
            dataKey="outlet"
            stackId="a"
            fill={POSITION_COLOR.outlet}
            {...gap}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      ) : kind === "latency" ? (
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
          {grid}
          <XAxis dataKey="bin" tick={AXIS_TICK} stroke={GRID} tickLine={false} interval={0} />
          <YAxis allowDecimals={false} tick={AXIS_TICK} stroke={GRID} tickLine={false} />
          <Tooltip cursor={{ fill: GRID }} {...TOOLTIP_STYLE} />
          <Bar
            dataKey="findings"
            name="Findings"
            fill={SERIES[0]}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      ) : (
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          {grid}
          <XAxis dataKey="step" tick={AXIS_TICK} stroke={GRID} tickLine={false} minTickGap={12} />
          <YAxis tick={AXIS_TICK} stroke={GRID} tickLine={false} width={48} />
          <Tooltip
            cursor={{ fill: GRID }}
            {...TOOLTIP_STYLE}
            labelFormatter={(l) => `Model call ${l}`}
            formatter={(v, n) => [v, humanize(String(n))]}
          />
          <Legend
            {...legend}
            formatter={(v) => (v === "estimated" ? "Estimated (≥ ≈)" : humanize(String(v)))}
          />
          <Bar dataKey="input" stackId="t" fill={SERIES[0]} {...gap} isAnimationActive={false} />
          <Bar dataKey="output" stackId="t" fill={SERIES[1]} {...gap} isAnimationActive={false} />
          <Bar
            dataKey="estimated"
            stackId="t"
            fill={SERIES[6]}
            {...gap}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      )}
    </ResponsiveContainer>
  );
}
