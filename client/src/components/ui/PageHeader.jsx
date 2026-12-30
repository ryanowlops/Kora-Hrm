export default function PageHeader({ eyebrow, title, subtitle, actions, className = '' }) {
  return (
    <div
      className={`mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-[color:var(--border-subtle)] pb-3.5 ${className}`}
    >
      <div className="min-w-0">
        {eyebrow && (
          <div className="mb-1 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-[color:var(--accent-text)]">
            <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
            {eyebrow}
          </div>
        )}
        <h1 className="text-lg font-semibold leading-7 tracking-[-0.02em] text-[color:var(--text-primary)] sm:text-xl">
          {title}
        </h1>
        {subtitle && (
          <p className="mt-0.5 max-w-2xl text-[13px] leading-relaxed text-[color:var(--text-muted)]">
            {subtitle}
          </p>
        )}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
