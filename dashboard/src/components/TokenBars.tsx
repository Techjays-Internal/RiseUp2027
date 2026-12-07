// Recharts lives only in lazily loaded chunks (M10-Q5): this file is imported with React.lazy.
import { Bar, BarChart, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatInt } from "../format";
import { AXIS_TICK, GRID, SERIES, TEXT_2, TOOLTIP_STYLE } from "../theme";

export interface TokenBar {
  name: string;
  input: number;
  output: number;
  cache: number;
}

export default function TokenBars({ data, height }: { data: TokenBar[]; height: number }) {
  return (
    <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 640, height }}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, bottom: 4, left: 8 }}>
        <XAxis
          type="number"
          allowDecimals={false}
          tick={AXIS_TICK}
          stroke={GRID}
          tickFormatter={(v) => formatInt(Number(v))}
        />
        <YAxis
          type="category"
          dataKey="name"
          width={190}
          tickLine={false}
          axisLine={false}
          tick={AXIS_TICK}
        />
        <Tooltip
          cursor={{ fill: GRID }}
          {...TOOLTIP_STYLE}
          formatter={(value, name) => [formatInt(Number(value)), String(name)]}
        />
        <Legend wrapperStyle={{ fontSize: 12, color: TEXT_2 }} />
        <Bar dataKey="input" name="Input" stackId="t" fill={SERIES[0]} isAnimationActive={false} />
        <Bar
          dataKey="output"
          name="Output"
          stackId="t"
          fill={SERIES[1]}
          isAnimationActive={false}
        />
        <Bar dataKey="cache" name="Cache" stackId="t" fill={TEXT_2} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
