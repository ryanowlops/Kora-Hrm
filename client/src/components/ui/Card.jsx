export function Card({ className = '', hover = false, children, ...props }) {
  return (
    <section
      className={`rounded-xl border border-zinc-200/80 bg-white shadow-card ${
        hover ? 'transition-all duration-150 hover:border-zinc-300 hover:shadow-lift' : ''
      } ${className}`}
      {...props}
    >
      {children}
    </section>
  );
}

export function CardHeader({ title, subtitle, actions, className = '' }) {
  return (
    <header
      className={`flex flex-wrap items-start justify-between gap-2.5 border-b border-zinc-100 px-4 py-3.5 ${className}`}
    >
      <div className="min-w-0">
        <h3 className="truncate text-sm font-semibold tracking-[-0.015em] text-zinc-950">
          {title}
        </h3>
        {subtitle && (
          <p className="mt-0.5 text-xs leading-relaxed text-zinc-500">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </header>
  );
}

export function CardBody({ className = '', children }) {
  return <div className={`px-4 py-3.5 ${className}`}>{children}</div>;
}

export default Card;
