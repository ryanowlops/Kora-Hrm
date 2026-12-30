export function Card({ className = '', hover = false, children, ...props }) {
  return (
    <section
      className={`ui-card ${hover ? 'ui-card-hover' : ''} ${className}`}
      {...props}
    >
      {children}
    </section>
  );
}

export function CardHeader({ title, subtitle, actions, className = '' }) {
  return (
    <header
      className={`flex flex-wrap items-center justify-between gap-2.5 border-b border-[color:var(--border-subtle)] bg-[var(--bg-header)] px-4 py-3 ${className}`}
    >
      <div className="min-w-0">
        <h3 className="truncate text-[13.5px] font-semibold tracking-[-0.015em] text-[color:var(--text-primary)]">
          {title}
        </h3>
        {subtitle && (
          <p className="mt-0.5 text-[11.5px] leading-snug text-[color:var(--text-muted)]">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export function CardBody({ className = '', children }) {
  return <div className={`px-4 py-3.5 ${className}`}>{children}</div>;
}

export default Card;
