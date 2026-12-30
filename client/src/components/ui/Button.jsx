import { motion, useReducedMotion } from 'motion/react';

// Button chuẩn design system v4 (bám Untitled UI / shadcn-admin):
// phẳng hoàn toàn — không shadow nổi/glow, không nâng khi hover.
// variant: primary | accent | secondary | ghost | danger | dark
// size: sm | md | lg — chiều cao 36–40px, rounded-lg, chữ 14px medium.
const VARIANTS = {
  primary:
    'bg-zinc-900 text-white shadow-card hover:bg-zinc-800 active:bg-zinc-950 focus-visible:ring-zinc-900/20 dark:bg-zinc-100 dark:text-zinc-950 dark:hover:bg-zinc-200 dark:active:bg-white dark:focus-visible:ring-zinc-100/25',
  accent:
    'bg-teal-700 text-white shadow-card hover:bg-teal-800 active:bg-teal-900 focus-visible:ring-teal-700/25 dark:bg-teal-600 dark:hover:bg-teal-500 dark:active:bg-teal-700',
  secondary:
    'bg-[var(--bg-surface)] text-[color:var(--text-primary)] border border-[color:var(--border-subtle)] shadow-card hover:bg-[var(--bg-hover)] hover:border-[color:var(--border-strong)] focus-visible:ring-teal-600/20',
  ghost:
    'bg-transparent text-[color:var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[color:var(--text-primary)] focus-visible:ring-teal-600/20',
  danger:
    'bg-red-600 text-white shadow-card hover:bg-red-700 active:bg-red-800 focus-visible:ring-red-600/25 dark:bg-red-600 dark:hover:bg-red-500',
  dark:
    'bg-zinc-950 text-white shadow-card hover:bg-zinc-800 active:bg-black focus-visible:ring-zinc-500/30 dark:bg-zinc-800 dark:hover:bg-zinc-700',
};

const SIZES = {
  sm: 'h-8 px-3 text-xs rounded-lg gap-1.5',
  md: 'h-9 px-3.5 text-[13px] rounded-lg gap-1.5',
  lg: 'h-10 px-4 text-sm rounded-lg gap-2',
};

export default function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  className = '',
  children,
  disabled,
  ...props
}) {
  const reduce = useReducedMotion();
  return (
    <motion.button
      whileTap={reduce || disabled || loading ? undefined : { scale: 0.98 }}
      transition={{ duration: 0.12 }}
      className={`inline-flex select-none items-center justify-center font-medium
        transition-colors duration-150 active:scale-[.98]
        focus:outline-none focus-visible:ring-4 disabled:pointer-events-none disabled:opacity-55
        ${VARIANTS[variant] || VARIANTS.primary} ${SIZES[size] || SIZES.md} ${className}`}
      disabled={disabled || loading}
      {...props}
    >
      {loading && (
        <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
          <path className="opacity-90" fill="currentColor" d="M4 12a8 8 0 0 1 8-8v4a4 4 0 0 0-4 4H4z" />
        </svg>
      )}
      {children}
    </motion.button>
  );
}
