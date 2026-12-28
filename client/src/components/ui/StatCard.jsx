import AnimatedNumber from '../motion/AnimatedNumber.jsx';

export default function StatCard({ icon, label, value, sub, tone: _tone = 'slate', className = '' }) {
  return (
    <div
      className={`group rounded-xl border border-zinc-200/80 bg-white px-4 py-3.5 shadow-card transition-all duration-150 hover:border-zinc-300 hover:shadow-lift ${className}`}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-[12px] font-medium text-zinc-500">{label}</p>
        {icon && (
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-zinc-100/90 text-zinc-600 transition-colors group-hover:bg-zinc-900 group-hover:text-white">
            {icon}
          </div>
        )}
      </div>
      <p className="mt-2 text-xl font-semibold leading-none tracking-[-0.025em] text-zinc-950 tabular-nums sm:text-[22px]">
        {typeof value === 'number' ? <AnimatedNumber value={value} /> : value}
      </p>
      {sub && <p className="mt-1.5 truncate text-[11.5px] leading-snug text-zinc-500">{sub}</p>}
    </div>
  );
}
