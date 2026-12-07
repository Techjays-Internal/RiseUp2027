// Recharts lives only in lazily loaded chunks (M10-Q5): this file is imported with React.lazy.
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatInt } from "../format";
import { ACCENT, AXIS_TICK, GRID, TEXT, TOOLTIP_STYLE } from "../theme";

export interface SensorBar {
  sensor: string;
  name: string;
  count: number;
}

export default function SensorBars({ data, height }: { data: SensorBar[]; height: number }) {
  return (
    <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 480, height }}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 32, bottom: 4, left: 8 }}>
        <XAxis type="number" allowDecimals={false} hide />
        <YAxis
          type="category"
          dataKey="name"
          width={150}
          tickLine={false}
          axisLine={false}
          tick={AXIS_TICK}
        />
        <Tooltip
          cursor={{ fill: GRID }}
          {...TOOLTIP_STYLE}
          formatter={(value) => [formatInt(Number(value)), "Findings"]}
        />
        <Bar
          dataKey="count"
          fill={ACCENT}
          barSize={18}
          radius={[0, 4, 4, 0]}
          label={{ position: "right", fill: TEXT, fontSize: 12 }}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
