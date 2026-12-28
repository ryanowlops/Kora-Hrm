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

/* Bảng màu Editorial tối giản (Linear / Mercury / Ramp): không gradient chói */
const ATTENDANCE_COLORS = {
  'Đúng giờ': '#18181B', // Matte Charcoal
  'Đi muộn': '#D97706',  // Warm Ochre
  'Nghỉ phép': '#0F766E', // Deep Forest Teal
  Vắng: '#D4D4D8',       // Muted Zinc
};

const DEPARTMENT_COLORS = [
  '#18181B', // Charcoal
  '#0F766E', // Deep Teal
  '#52525B', // Graphite
  '#B45309', // Warm Amber
  '#047857', // Forest Emerald
  '#A1A1AA', // Neutral Silver
];

function ModernTooltip({ active, payload, label, total, unit }) {
  if (!active || !payload?.length) return null;
  const entry = payload[0];
  const value = Number(entry.value || 0);
  const pct = total > 0 ? Math.round((value / total) * 100) : 0;
  const title = label || entry.name;
  const color = ATTENDANCE_COLORS[title] || entry.payload?.fill || '#18181B';

  return (
    <div className="rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-xs shadow-lift">
      <div className="flex items-center gap-2 font-medium text-zinc-600">
        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: color }} />
        <span>{title}</span>
      </div>
      <div className="mt-1 flex items-baseline gap-1.5">
        <span className="text-sm font-semibold tabular-nums text-zinc-950">
          {value} {unit}
        </span>
        <span className="text-[11px] text-zinc-400">({pct}%)</span>
      </div>
    </div>
  );
}

export function AttendanceChart({ data }) {
  const total = (data || []).reduce((acc, item) => acc + (Number(item.value) || 0), 0);

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 10, right: 8, left: -18, bottom: 2 }}>
            <CartesianGrid stroke="#ECECE8" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="name"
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
            <Tooltip
              cursor={{ fill: 'rgba(24, 24, 27, 0.04)' }}
              content={<ModernTooltip total={total} unit="người" />}
            />
            <Bar
              dataKey="value"
              radius={[6, 6, 0, 0]}
              maxBarSize={48}
              isAnimationActive
              animationDuration={400}
            >
              {data.map((entry) => (
                <Cell key={entry.name} fill={ATTENDANCE_COLORS[entry.name] || '#18181B'} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex flex-wrap items-center justify-center gap-x-5 gap-y-1.5 border-t border-zinc-100 pt-2.5 text-xs">
        {data.map((entry) => (
          <div key={entry.name} className="flex items-center gap-1.5 text-zinc-500">
            <span
              className="h-2 w-2 rounded-full"
              style={{ backgroundColor: ATTENDANCE_COLORS[entry.name] || '#18181B' }}
            />
            <span>{entry.name}</span>
            <span className="font-semibold tabular-nums text-zinc-900">{entry.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function DepartmentChart({ data }) {
  const total = (data || []).reduce((acc, item) => acc + (Number(item.value) || 0), 0);

  return (
    <div className="flex h-full flex-col justify-between gap-2">
      <div className="relative h-[185px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius={58}
              outerRadius={82}
              paddingAngle={2}
              stroke="#FFFFFF"
              strokeWidth={2}
              isAnimationActive
              animationDuration={400}
            >
              {data.map((entry, index) => (
                <Cell
                  key={entry.name}
                  fill={DEPARTMENT_COLORS[index % DEPARTMENT_COLORS.length]}
                />
              ))}
            </Pie>
            <Tooltip content={<ModernTooltip total={total} unit="nhân viên" />} />
          </PieChart>
        </ResponsiveContainer>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-semibold leading-none tabular-nums text-zinc-950">
            {total}
          </span>
          <span className="mt-1 text-[11px] font-medium text-zinc-500">Nhân sự</span>
        </div>
      </div>

      <div className="nice-scroll max-h-[82px] space-y-1.5 overflow-y-auto pr-1 text-xs">
        {data.map((entry, idx) => {
          const color = DEPARTMENT_COLORS[idx % DEPARTMENT_COLORS.length];
          const pct = total > 0 ? Math.round((Number(entry.value || 0) / total) * 100) : 0;
          return (
            <div key={entry.name} className="flex items-center justify-between gap-2">
              <span className="flex min-w-0 items-center gap-2">
                <span
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: color }}
                />
                <span className="truncate text-zinc-600">{entry.name}</span>
              </span>
              <span className="shrink-0 tabular-nums text-zinc-500">
                <strong className="font-semibold text-zinc-900">{entry.value}</strong> · {pct}%
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
