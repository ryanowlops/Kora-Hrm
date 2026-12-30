import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'motion/react';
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
import {
  ArrowUpRight,
  BarChart3,
  PieChart as PieChartIcon,
  Sparkles,
} from 'lucide-react';

const CHART_PALETTE = [
  '#0F766E', // Deep Forest Teal
  '#18181B', // Charcoal
  '#0D9488', // Teal 600
  '#475569', // Slate 600
  '#B45309', // Ochre
  '#115E59', // Deep Teal 800
  '#64748B', // Slate 500
];

function parseNumeric(bar) {
  if (typeof bar?.count === 'number' && !Number.isNaN(bar.count)) return bar.count;
  const raw = String(bar?.value ?? '').replace(/[^0-9.]/g, '');
  const n = Number(raw);
  return Number.isFinite(n) && n > 0 ? n : (Number(bar?.pct) || 0);
}


export default function AgentReportCard({ widget }) {
  const [chartMode, setChartMode] = useState('bar'); // 'bar' | 'pie' | 'list'

  if (!widget || widget.kind !== 'analytics') return null;
  const metrics = Array.isArray(widget.metrics) ? widget.metrics : [];
  const bars = Array.isArray(widget.bars) ? widget.bars : [];
  const insights = Array.isArray(widget.insights) ? widget.insights : [];
  const table = widget.table;

  const chartData = useMemo(
    () =>
      bars.map((b, idx) => ({
        name: b.label,
        shortName: b.label.length > 14 ? `${b.label.slice(0, 13)}…` : b.label,
        value: parseNumeric(b),
        display: b.value,
        pct: Number(b.pct) || 0,
        fill: CHART_PALETTE[idx % CHART_PALETTE.length],
      })),
    [bars],
  );


  return (
    <motion.div
      initial={{ opacity: 0, y: 10, scale: 0.985 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
      className="mt-2.5 overflow-hidden rounded-2xl border border-zinc-200/90 bg-white shadow-lift"
    >
      {/* Header thẻ thống kê */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 bg-[#FAF9F6] px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-zinc-900 text-teal-300 shadow-card">
            <BarChart3 className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <div className="truncate text-[13.5px] font-semibold tracking-tight text-zinc-950">
              {widget.title}
            </div>
            {widget.subtitle && (
              <div className="truncate text-[11px] text-zinc-500">{widget.subtitle}</div>
            )}
          </div>
        </div>
        {widget.link?.to && (
          <Link
            to={widget.link.to}
            className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-[11.5px] font-semibold text-zinc-700 shadow-card transition-all hover:border-zinc-900 hover:bg-zinc-900 hover:text-white"
          >
            {widget.link.label}
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        )}
      </div>

      <div className="space-y-4 p-4">
        {/* 1. Lưới KPI */}
        {metrics.length > 0 && (
          <div
            className={`grid gap-2.5 ${
              metrics.length >= 4 ? 'grid-cols-2 sm:grid-cols-4' : metrics.length === 3 ? 'grid-cols-3' : 'grid-cols-2'
            }`}
          >
            {metrics.map((m, idx) => (
              <motion.div
                key={idx}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, delay: idx * 0.05 }}
                className="rounded-xl border border-zinc-200/80 bg-zinc-50/70 px-3 py-2.5 transition-colors hover:border-zinc-300 hover:bg-white"
              >
                <div className="text-[11px] font-medium text-zinc-500">{m.label}</div>
                <div className="mt-1 text-lg font-bold leading-tight tracking-[-0.02em] tabular-nums text-zinc-950 sm:text-xl">
                  {m.value}
                </div>
                {m.sub && (
                  <div className="mt-0.5 truncate text-[10.5px] text-zinc-400">{m.sub}</div>
                )}
              </motion.div>
            ))}
          </div>
        )}

        {/* 2. Nhận định phân tích tự động (Executive Insights) */}
        {insights.length > 0 && (
          <div className="rounded-xl border border-teal-200/70 bg-teal-50/55 px-3.5 py-2.5">
            <div className="mb-1 flex items-center gap-1.5 text-[10.5px] font-bold uppercase tracking-wider text-teal-800">
              <Sparkles className="h-3.5 w-3.5" />
              Nhận định nhanh từ dữ liệu
            </div>
            <ul className="space-y-1 text-xs leading-relaxed text-zinc-700">
              {insights.map((line, i) => (
                <li key={i} className="flex items-start gap-1.5">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600" />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* 3. Biểu đồ tương tác Recharts (Cột / Tròn / Thanh ngang) */}
        {chartData.length > 0 && (
          <div className="rounded-xl border border-zinc-200/80 bg-zinc-50/40 p-3">
            <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
                {widget.barsTitle || 'Biểu đồ phân bổ'}
              </span>
              <div className="inline-flex rounded-lg border border-zinc-200 bg-white p-0.5 text-[11px]">
                {[
                  { id: 'bar', label: 'Cột', Icon: BarChart3 },
                  { id: 'pie', label: 'Tròn', Icon: PieChartIcon },
                  { id: 'list', label: 'Thanh', Icon: null },
                ].map(({ id, label, Icon }) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => setChartMode(id)}
                    className={`inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium transition-colors ${
                      chartMode === id
                        ? 'bg-zinc-900 text-white'
                        : 'text-zinc-600 hover:text-zinc-950'
                    }`}
                  >
                    {Icon && <Icon className="h-3 w-3" />}
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {chartMode === 'bar' && (
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 12, left: -16, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E4E4E7" vertical={false} />
                    <XAxis
                      dataKey="shortName"
                      tick={{ fontSize: 11, fill: '#52525B' }}
                      axisLine={{ stroke: '#E4E4E7' }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: '#71717A' }}
                      axisLine={false}
                      tickLine={false}
                      allowDecimals={false}
                    />
                    <Tooltip
                      cursor={{ fill: '#F4F4F5' }}
                      contentStyle={{
                        borderRadius: 10,
                        border: '1px solid #E4E4E7',
                        fontSize: 12,
                        boxShadow: '0 8px 20px rgba(0,0,0,0.08)',
                      }}
                      formatter={(val, _name, item) => [
                        `${item?.payload?.display || val} (${item?.payload?.pct ?? 0}%)`,
                        item?.payload?.name || '',
                      ]}
                    />
                    <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={42}>
                      {chartData.map((entry, idx) => (
                        <Cell key={idx} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            {chartMode === 'pie' && (
              <div className="grid items-center gap-3 sm:grid-cols-2">
                <div className="h-48 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={chartData}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={44}
                        outerRadius={74}
                        paddingAngle={2}
                      >
                        {chartData.map((entry, idx) => (
                          <Cell key={idx} fill={entry.fill} />
                        ))}
                      </Pie>
                      <Tooltip
                        contentStyle={{
                          borderRadius: 10,
                          border: '1px solid #E4E4E7',
                          fontSize: 12,
                        }}
                        formatter={(val, _name, item) => [
                          `${item?.payload?.display || val} (${item?.payload?.pct ?? 0}%)`,
                          item?.payload?.name || '',
                        ]}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="space-y-1.5 text-xs">
                  {chartData.map((d, idx) => (
                    <div key={idx} className="flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-2 text-zinc-700">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ backgroundColor: d.fill }} />
                        <span className="truncate">{d.name}</span>
                      </span>
                      <span className="shrink-0 font-semibold tabular-nums text-zinc-900">
                        {d.display} <span className="font-normal text-zinc-400">({d.pct}%)</span>
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {chartMode === 'list' && (
              <div className="space-y-2.5 pt-1">
                {bars.map((b, idx) => (
                  <div key={b.label} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="truncate font-medium text-zinc-700">{b.label}</span>
                      <span className="shrink-0 tabular-nums text-zinc-500">
                        <strong className="font-semibold text-zinc-950">{b.value}</strong> · {b.pct}%
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-200/70">
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${Math.max(b.pct, 2)}%` }}
                        transition={{ duration: 0.55, delay: idx * 0.06, ease: [0.22, 1, 0.36, 1] }}
                        className="h-full rounded-full"
                        style={{ backgroundColor: CHART_PALETTE[idx % CHART_PALETTE.length] }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* 4. Bảng dữ liệu rút gọn */}
        {table?.rows?.length > 0 && (
          <div>
            {widget.tableTitle && (
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                {widget.tableTitle}
              </div>
            )}
            <div className="nice-scroll overflow-x-auto rounded-xl border border-zinc-200/85">
              <table className="w-full min-w-[620px] border-collapse text-left text-[12.5px]">
                <thead className="border-b border-zinc-200/80 bg-[#FAF9F6] text-[10.5px] font-semibold uppercase tracking-[0.05em] text-zinc-500">
                  <tr>
                    {table.columns.map((col) => (
                      <th key={col} className="whitespace-nowrap px-3 py-2.5">{col}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 bg-white">
                  {table.rows.map((row, ri) => (
                    <tr key={ri} className="transition-colors hover:bg-[#FAF9F6]">
                      {row.map((cell, ci) => (
                        <td
                          key={ci}
                          className={`whitespace-nowrap px-3 py-2.5 ${
                            ci === 0
                              ? 'font-mono text-[11.5px] font-semibold text-zinc-500'
                              : ci === 1
                                ? 'font-semibold text-zinc-950'
                                : 'text-zinc-700'
                          }`}
                        >
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

    </motion.div>
  );
}
