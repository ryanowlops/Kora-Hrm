import AnimatedNumber from '../motion/AnimatedNumber.jsx';

const TONE_ICON = {
  teal: 'bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-200/70 group-hover:bg-teal-700 group-hover:text-white group-hover:ring-teal-700',
  blue: 'bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-200/70 group-hover:bg-zinc-900 group-hover:text-white group-hover:ring-zinc-900',
  green: 'bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200/70 group-hover:bg-emerald-700 group-hover:text-white',
  amber: 'bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-200/70 group-hover:bg-amber-700 group-hover:text-white',
  red: 'bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200/70 group-hover:bg-rose-700 group-hover:text-white',
  rose: 'bg-rose-50 text-rose-700 ring-1 ring-inset ring-rose-200/70 group-hover:bg-rose-700 group-hover:text-white',
  violet: 'bg-zinc-100 text-zinc-700 ring-1 ring-inset ring-zinc-200/80 group-hover:bg-zinc-900 group-hover:text-white',
  slate: 'bg-zinc-100 text-zinc-600 ring-1 ring-inset ring-zinc-200/80 group-hover:bg-zinc-900 group-hover:text-white',
};

export default function StatCard({ icon, label, value, sub, tone = 'slate', className = '' }) {
  const iconCls = TONE_ICON[tone] || TONE_ICON.slate;
  return (
    <div
      className={`group relative overflow-hidden rounded-2xl border border-zinc-200/85 bg-white px-4 py-3.5 shadow-[0_1px_2px_rgba(24,24,27,0.04)] transition-all duration-150 hover:border-zinc-300 hover:shadow-[0_8px_24px_-8px_rgba(24,24,27,0.09)] ${className}`}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-[11.5px] font-medium text-zinc-500">{label}</p>
        {icon && (
          <div className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg transition-all duration-150 [&>svg]:h-4 [&>svg]:w-4 ${iconCls}`}>
            {icon}
          </div>
        )}
      </div>
      <p className="mt-2 text-xl font-bold leading-none tracking-[-0.025em] text-zinc-950 tabular-nums sm:text-[22px]">
        {typeof value === 'number' ? <AnimatedNumber value={value} /> : value}
      </p>
      {sub && <p className="mt-1.5 truncate text-[11px] leading-snug text-zinc-500">{sub}</p>}
    </div>
  );
}
