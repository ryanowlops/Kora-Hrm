import AnimatedNumber from '../motion/AnimatedNumber.jsx';

const TONE_ICON = {
  teal: 'bg-teal-50 text-teal-700 ring-teal-200/70 dark:bg-teal-500/15 dark:text-teal-300 dark:ring-teal-400/25',
  blue: 'bg-blue-50 text-blue-700 ring-blue-200/70 dark:bg-blue-500/15 dark:text-blue-300 dark:ring-blue-400/25',
  green: 'bg-emerald-50 text-emerald-700 ring-emerald-200/70 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-400/25',
  amber: 'bg-amber-50 text-amber-700 ring-amber-200/70 dark:bg-amber-500/15 dark:text-amber-300 dark:ring-amber-400/25',
  red: 'bg-rose-50 text-rose-700 ring-rose-200/70 dark:bg-rose-500/15 dark:text-rose-300 dark:ring-rose-400/25',
  rose: 'bg-rose-50 text-rose-700 ring-rose-200/70 dark:bg-rose-500/15 dark:text-rose-300 dark:ring-rose-400/25',
  violet: 'bg-[var(--bg-subtle)] text-[color:var(--text-secondary)] ring-[color:var(--border-subtle)]',
  slate: 'bg-[var(--bg-subtle)] text-[color:var(--text-secondary)] ring-[color:var(--border-subtle)]',
};

export default function StatCard({ icon, label, value, sub, tone = 'slate', className = '' }) {
  const iconCls = TONE_ICON[tone] || TONE_ICON.slate;
  return (
    <div
      className={`ui-card ui-card-hover group relative overflow-hidden px-4 py-3.5 ${className}`}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-xs font-medium text-[color:var(--text-muted)]">{label}</p>
        {icon && (
          <div
            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ring-1 ring-inset transition-colors duration-150 [&>svg]:h-4 [&>svg]:w-4 ${iconCls}`}
          >
            {icon}
          </div>
        )}
      </div>
      <p className="mt-2 text-xl font-semibold leading-none tracking-[-0.025em] text-[color:var(--text-primary)] tabular-nums sm:text-[22px]">
        {typeof value === 'number' ? <AnimatedNumber value={value} /> : value}
      </p>
      {sub && (
        <p className="mt-1.5 truncate text-[11.5px] leading-snug text-[color:var(--text-muted)]">
          {sub}
        </p>
      )}
    </div>
  );
}
