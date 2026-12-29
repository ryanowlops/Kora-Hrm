export function Card({ className = '', hover = false, children, ...props }) {
  return (
    <section
      className={`rounded-2xl border border-zinc-200/85 bg-white shadow-[0_1px_2px_rgba(24,24,27,0.04)] ${
        hover ? 'transition-all duration-150 hover:border-zinc-300 hover:shadow-[0_8px_24px_-8px_rgba(24,24,27,0.1)]' : ''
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
      className={`flex flex-wrap items-center justify-between gap-2.5 border-b border-zinc-200/70 bg-[#FAF9F6]/75 px-4 py-3 ${className}`}
    >
      <div className="min-w-0">
        <h3 className="truncate text-[13.5px] font-semibold tracking-[-0.015em] text-zinc-950">
          {title}
        </h3>
        {subtitle && (
          <p className="mt-0.5 text-[11.5px] leading-snug text-zinc-500">{subtitle}</p>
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
