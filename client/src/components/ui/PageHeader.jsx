export default function PageHeader({ eyebrow, title, subtitle, actions, className = '' }) {
  return (
    <div
      className={`mb-4 flex flex-wrap items-end justify-between gap-2.5 border-b border-zinc-200/80 pb-3 ${className}`}
    >
      <div className="min-w-0">
        {eyebrow && (
          <div className="mb-1 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-teal-700">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-600" />
            {eyebrow}
          </div>
        )}
        <h1 className="text-lg font-semibold leading-7 tracking-[-0.02em] text-zinc-950 sm:text-xl">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-0.5 max-w-2xl text-[12.5px] leading-relaxed text-zinc-500">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
