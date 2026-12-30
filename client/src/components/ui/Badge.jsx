const TONES = {
  slate: {
    chip: 'bg-[var(--bg-subtle)] text-[color:var(--text-secondary)] ring-[color:var(--border-subtle)]',
    dot: 'bg-zinc-500 dark:bg-zinc-400',
  },
  blue: {
    chip: 'bg-blue-50 text-blue-700 ring-blue-200/80 dark:bg-blue-500/15 dark:text-blue-300 dark:ring-blue-400/25',
    dot: 'bg-blue-600 dark:bg-blue-400',
  },
  green: {
    chip: 'bg-emerald-50 text-emerald-700 ring-emerald-200/80 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-400/25',
    dot: 'bg-emerald-600 dark:bg-emerald-400',
  },
  amber: {
    chip: 'bg-amber-50 text-amber-800 ring-amber-200/80 dark:bg-amber-500/15 dark:text-amber-300 dark:ring-amber-400/25',
    dot: 'bg-amber-500 dark:bg-amber-400',
  },
  red: {
    chip: 'bg-rose-50 text-rose-700 ring-rose-200/80 dark:bg-rose-500/15 dark:text-rose-300 dark:ring-rose-400/25',
    dot: 'bg-rose-600 dark:bg-rose-400',
  },
  violet: {
    chip: 'bg-violet-50 text-violet-700 ring-violet-200/80 dark:bg-violet-500/15 dark:text-violet-300 dark:ring-violet-400/25',
    dot: 'bg-violet-600 dark:bg-violet-400',
  },
  teal: {
    chip: 'bg-teal-50 text-teal-800 ring-teal-200/80 dark:bg-teal-500/15 dark:text-teal-300 dark:ring-teal-400/25',
    dot: 'bg-teal-600 dark:bg-teal-400',
  },
};

export default function Badge({ tone = 'slate', dot = false, className = '', children }) {
  const t = TONES[tone] || TONES.slate;
  return (
    <span className={`ui-badge ${t.chip} ${className}`}>
      {dot && <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${t.dot}`} />}
      {children}
    </span>
  );
}
