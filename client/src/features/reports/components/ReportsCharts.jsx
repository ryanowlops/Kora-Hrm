import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { formatVND } from '../../../lib/format';

const EDITORIAL_COLORS = [
  '#18181B',
  '#0F766E',
  '#52525B',
  '#B45309',
  '#047857',
  '#A1A1AA',
];

function HeadcountTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-xs shadow-lift">
      <div className="font-medium text-zinc-500">{label}</div>
      <div className="mt-1 text-sm font-semibold tabular-nums text-zinc-950">
        {payload[0].value} nhân viên
      </div>
    </div>
  );
}

function PayrollTooltip({ active, payload, total }) {
  if (!active || !payload?.length) return null;
  const entry = payload[0];
  const value = Number(entry.value || 0);
  const pct = total > 0 ? Math.round((value / total) * 100) : 0;
  return (
    <div className="rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-xs shadow-lift">
      <div className="font-medium text-zinc-500">{entry.name}</div>
      <div className="mt-1 flex items-baseline gap-1.5">
        <span className="text-sm font-semibold tabular-nums text-zinc-950">
          {formatVND(value)}
        </span>
        <span className="text-[11px] text-zinc-400">({pct}%)</span>
      </div>
    </div>
  );
}

export function HeadcountChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={data} margin={{ top: 12, right: 16, left: -10, bottom: 4 }}>
        <CartesianGrid stroke="#ECECE8" strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="departmentName"
          tick={{ fontSize: 12, fill: '#52525B', fontWeight: 500 }}
          axisLine={{ stroke: '#E5E5E0' }}
          tickLine={false}
        />
        <YAxis
          allowDecimals={false}
          tick={{ fontSize: 12, fill: '#71717A' }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip cursor={{ fill: 'rgba(24,24,27,0.04)' }} content={<HeadcountTooltip />} />
        <Bar
          dataKey="employeeCount"
          name="Số nhân viên"
          fill="#18181B"
          radius={[6, 6, 0, 0]}
          maxBarSize={44}
          isAnimationActive
          animationDuration={400}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function PayrollPieChart({ data, colors }) {
  const palette = colors?.length ? colors : EDITORIAL_COLORS;
  const total = (data || []).reduce((acc, item) => acc + (Number(item.totalCost) || 0), 0);

  return (
    <div className="flex flex-col gap-3">
      <div className="relative h-[240px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="totalCost"
              nameKey="departmentName"
              innerRadius={64}
              outerRadius={98}
              paddingAngle={2}
              stroke="#FFFFFF"
              strokeWidth={2}
              isAnimationActive
              animationDuration={400}
            >
              {data.map((entry, index) => (
                <Cell
                  key={entry.departmentId ?? entry.departmentName}
                  fill={palette[index % palette.length]}
                />
              ))}
            </Pie>
            <Tooltip content={<PayrollTooltip total={total} />} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center px-4 text-center">
          <span className="text-[11px] font-medium text-zinc-400">Tổng quỹ lương</span>
          <span className="mt-0.5 text-sm font-semibold tabular-nums text-zinc-950">
            {formatVND(total)}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-1.5 border-t border-zinc-100 pt-3 text-xs sm:grid-cols-2">
        {data.map((entry, idx) => {
          const pct = total > 0 ? Math.round((Number(entry.totalCost || 0) / total) * 100) : 0;
          return (
            <div
              key={entry.departmentId ?? entry.departmentName}
              className="flex items-center justify-between gap-2 rounded-lg bg-zinc-50 px-2.5 py-1.5"
            >
              <span className="flex min-w-0 items-center gap-2">
                <span
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: palette[idx % palette.length] }}
                />
                <span className="truncate text-zinc-600">{entry.departmentName}</span>
              </span>
              <span className="shrink-0 font-semibold tabular-nums text-zinc-900">{pct}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
