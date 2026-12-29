import { Fragment, cloneElement, isValidElement, useId } from 'react';

const BASE_CLS =
  'w-full rounded-xl border border-zinc-200/90 bg-white px-3 text-[13.5px] text-zinc-900 shadow-[0_1px_2px_rgba(24,24,27,0.03)] transition-all placeholder:text-zinc-400 hover:border-zinc-300 focus:border-teal-700 focus:outline-none focus:ring-4 focus:ring-teal-700/15 disabled:cursor-not-allowed disabled:bg-zinc-50 disabled:text-zinc-400';

const ERROR_CLS =
  'border-rose-500 hover:border-rose-500 focus:border-rose-500 focus:ring-rose-500/15';

const CHEVRON_STYLE = {
  appearance: 'none',
  WebkitAppearance: 'none',
  MozAppearance: 'none',
  backgroundImage:
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='%2371717A' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")",
  backgroundRepeat: 'no-repeat',
  backgroundPosition: 'right 0.7rem center',
  backgroundSize: '15px 15px',
};

export function FormField({ label, error, hint, children, className = '' }) {
  const autoId = useId();
  const singleChild =
    isValidElement(children) && children.type !== Fragment ? children : null;
  const fieldId = singleChild ? singleChild.props.id || autoId : undefined;
  const content =
    singleChild && !singleChild.props.id ? cloneElement(singleChild, { id: fieldId }) : children;
  return (
    <div className={className}>
      {label && (
        <label htmlFor={fieldId} className="mb-1.5 block text-xs font-semibold text-zinc-700">
          {label}
        </label>
      )}
      {content}
      {hint && !error && <p className="mt-1 text-xs leading-relaxed text-zinc-500">{hint}</p>}
      {error && <p className="mt-1 text-xs font-medium text-rose-700">{error}</p>}
    </div>
  );
}

export function Input({ className = '', error, ...props }) {
  return <input className={`h-9 ${BASE_CLS} ${error ? ERROR_CLS : ''} ${className}`} {...props} />;
}

export function Select({ className = '', error, style, children, ...props }) {
  return (
    <select
      className={`h-9 pr-7 ${BASE_CLS} ${error ? ERROR_CLS : ''} ${className}`}
      style={style}
      {...props}
    >
      {children}
    </select>
  );
}

export function Textarea({ className = '', error, rows = 3, ...props }) {
  return (
    <textarea
      rows={rows}
      className={`resize-y py-2 leading-relaxed ${BASE_CLS} ${error ? ERROR_CLS : ''} ${className}`}
      {...props}
    />
  );
}
