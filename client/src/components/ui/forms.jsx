import { Fragment, cloneElement, isValidElement, useId } from 'react';

const BASE_CLS =
  'w-full rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-[13.5px] text-[color:var(--text-primary)] shadow-[var(--shadow-card)] transition-colors duration-150 placeholder:text-[color:var(--text-placeholder)] hover:border-[color:var(--border-strong)] focus:border-[color:var(--accent)] focus:outline-none focus:ring-2 focus:ring-teal-600/20 disabled:cursor-not-allowed disabled:bg-[var(--bg-subtle)] disabled:text-[color:var(--text-muted)]';

const ERROR_CLS =
  'border-rose-500 hover:border-rose-500 focus:border-rose-500 focus:ring-rose-500/20';

export function FormField({ label, error, hint, children, className = '' }) {
  const autoId = useId();
  const singleChild =
    isValidElement(children) && children.type !== Fragment ? children : null;
  const fieldId = singleChild ? singleChild.props.id || autoId : undefined;
  const errorId = error && fieldId ? `${fieldId}-error` : undefined;
  const content =
    singleChild
      ? cloneElement(singleChild, {
          ...(singleChild.props.id ? {} : { id: fieldId }),
          ...(error ? { 'aria-invalid': true, 'aria-describedby': errorId } : {}),
        })
      : children;
  return (
    <div className={className}>
      {label && (
        <label htmlFor={fieldId} className="mb-1.5 block text-xs font-medium text-[color:var(--text-secondary)]">
          {label}
        </label>
      )}
      {content}
      {hint && !error && (
        <p className="mt-1 text-xs leading-relaxed text-[color:var(--text-muted)]">{hint}</p>
      )}
      {error && (
        <p id={errorId} role="alert" className="mt-1 text-xs font-medium text-rose-600 dark:text-rose-400">
          {error}
        </p>
      )}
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
