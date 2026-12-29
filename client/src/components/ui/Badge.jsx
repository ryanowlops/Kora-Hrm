const TONES = {
  slate: { chip: 'bg-zinc-100 text-zinc-700 ring-zinc-200/90', dot: 'bg-zinc-500' },
  blue: { chip: 'bg-teal-50 text-teal-800 ring-teal-200/80', dot: 'bg-teal-600' },
  green: { chip: 'bg-emerald-50 text-emerald-800 ring-emerald-200/80', dot: 'bg-emerald-600' },
  amber: { chip: 'bg-amber-50 text-amber-800 ring-amber-200/80', dot: 'bg-amber-500' },
  red: { chip: 'bg-rose-50 text-rose-800 ring-rose-200/80', dot: 'bg-rose-600' },
  violet: { chip: 'bg-violet-50 text-violet-800 ring-violet-200/80', dot: 'bg-violet-600' },
  teal: { chip: 'bg-teal-50 text-teal-800 ring-teal-200/80', dot: 'bg-teal-600' },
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
