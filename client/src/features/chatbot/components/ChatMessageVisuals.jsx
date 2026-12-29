import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { BookOpen, Check, Copy, FileText, Loader2 } from 'lucide-react';

function renderInlineTokens(text) {
  const parts = String(text || '').split(/(\*\*[^*]+\*\*|\[[^\]]{3,80}\])/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={i} className="font-semibold text-zinc-950">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('[') && part.endsWith(']') && part.length > 4) {
      return (
        <span
          key={i}
          className="mx-0.5 inline-flex items-center rounded-md bg-teal-50 px-1.5 py-0.5 text-[11.5px] font-medium text-teal-800 ring-1 ring-inset ring-teal-200/80"
        >
          {part.slice(1, -1)}
        </span>
      );
    }
    return part;
  });
}

export function FormattedBotText({ text }) {
  const lines = String(text || '').split('\n');
  return (
    <div className="space-y-1.5 text-[14px] leading-relaxed text-zinc-800">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} className="h-1" />;
        const bulletMatch = trimmed.match(/^[-•*]\s+(.+)$/);
        if (bulletMatch) {
          return (
            <div key={idx} className="flex items-start gap-2.5 pl-1">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600" />
              <span className="min-w-0 flex-1">{renderInlineTokens(bulletMatch[1])}</span>
            </div>
          );
        }
        return (
          <p key={idx} className="break-words">
            {renderInlineTokens(line)}
          </p>
        );
      })}
    </div>
  );
}

export function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = () => {
    navigator.clipboard?.writeText(text || '').then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    });
  };
  return (
    <button
      type="button"
      onClick={handleCopy}
      className="inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium text-zinc-400 transition-colors hover:bg-zinc-100 hover:text-zinc-700"
      title="Sao chép câu trả lời"
    >
      {copied ? (
        <>
          <Check className="h-3 w-3 text-teal-600" />
          <span className="text-teal-700">Đã chép</span>
        </>
      ) : (
        <>
          <Copy className="h-3 w-3" />
          <span>Chép</span>
        </>
      )}
    </button>
  );
}

export function AgentMascot({ size = 'md', mood = 'idle' }) {
  const reduce = useReducedMotion();
  const dims =
    size === 'xl'
      ? 'h-20 w-20 rounded-[24px]'
      : size === 'lg'
        ? 'h-14 w-14 rounded-2xl'
        : size === 'sm'
          ? 'h-9 w-9 rounded-xl'
          : 'h-10 w-10 rounded-xl';

  const animateProps = reduce
    ? undefined
    : mood === 'thinking'
      ? {
          y: [0, -5, 0, -2, 0],
          rotate: [-7, 7, -5, 5, -7],
          scale: [1, 1.07, 1, 1.04, 1],
          transition: { duration: 1.15, repeat: Infinity, ease: 'easeInOut' },
        }
      : mood === 'celebrate'
        ? {
            y: [0, -9, 0, -4, 0],
            rotate: [0, -10, 8, -4, 0],
            scale: [1, 1.14, 0.96, 1.06, 1],
            transition: { duration: 0.65, ease: [0.22, 1, 0.36, 1] },
          }
        : mood === 'welcome'
          ? {
              y: [0, -7, 0],
              rotate: [-3.5, 3.5, -3.5],
              transition: { duration: 3.1, repeat: Infinity, ease: 'easeInOut' },
            }
          : mood === 'header'
            ? {
                y: [0, -2.5, 0],
                rotate: [-2.2, 2.2, -2.2],
                transition: { duration: 3.6, repeat: Infinity, ease: 'easeInOut' },
              }
            : { scale: 1, rotate: 0 };

  return (
    <div className="relative shrink-0">
      {/* Vòng sóng radar đôi khi agent đang suy nghĩ / truy vấn */}
      {mood === 'thinking' && !reduce && (
        <>
          <motion.span
            aria-hidden="true"
            initial={{ scale: 0.95, opacity: 0.6 }}
            animate={{ scale: 1.5, opacity: 0 }}
            transition={{ duration: 1.4, repeat: Infinity, ease: 'easeOut' }}
            className={`pointer-events-none absolute inset-0 border-2 border-teal-500/60 ${dims}`}
          />
          <motion.span
            aria-hidden="true"
            initial={{ scale: 0.95, opacity: 0.5 }}
            animate={{ scale: 1.35, opacity: 0 }}
            transition={{ duration: 1.4, delay: 0.45, repeat: Infinity, ease: 'easeOut' }}
            className={`pointer-events-none absolute inset-0 border border-zinc-900/25 ${dims}`}
          />
        </>
      )}

      {/* Hào quang ấm rất nhẹ ở màn chào mừng */}
      {mood === 'welcome' && !reduce && (
        <motion.span
          aria-hidden="true"
          animate={{ scale: [1, 1.12, 1], opacity: [0.35, 0.6, 0.35] }}
          transition={{ duration: 3.2, repeat: Infinity, ease: 'easeInOut' }}
          className="pointer-events-none absolute -inset-2 rounded-[30px] bg-teal-500/15 blur-xl"
        />
      )}

      <motion.div
        initial={reduce ? false : { scale: 0.82, rotate: -6, opacity: 0 }}
        animate={{ scale: 1, opacity: 1, ...animateProps }}
        whileHover={reduce ? undefined : { scale: 1.09, rotate: 5, y: -2 }}
        whileTap={reduce ? undefined : { scale: 0.94 }}
        transition={{ type: 'spring', stiffness: 400, damping: 20 }}
        className={`relative shrink-0 overflow-hidden bg-[#FFF9F2] shadow-card ring-1 ring-zinc-200/90 ${dims}`}
      >
        <img
          src="/logo.jpg"
          alt="Trợ lý Kora"
          className="h-full w-full object-cover"
        />
        {mood === 'thinking' && (
          <span
            className="absolute right-1 top-1 h-2.5 w-2.5 rounded-full bg-teal-500 ring-2 ring-white"
            aria-hidden="true"
          >
            <span className="absolute inset-0 animate-ping rounded-full bg-teal-400 opacity-75" />
          </span>
        )}
        {mood === 'celebrate' && !reduce && (
          <motion.span
            aria-hidden="true"
            initial={{ scale: 0, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0, opacity: 0 }}
            className="absolute -right-0.5 -top-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-teal-600 text-white ring-2 ring-white"
          >
            <Check className="h-2.5 w-2.5" />
          </motion.span>
        )}
      </motion.div>
    </div>
  );
}

const AGENT_STEPS = [
  'Phân tích ý định & phạm vi phân quyền RBAC',
  'Truy vấn PostgreSQL / Kho tri thức RAG Cache',
  'Tổng hợp số liệu & đối chiếu nguồn trích dẫn',
];

export function AgentThinkingSteps() {
  const reduce = useReducedMotion();
  const [step, setStep] = useState(0);
  const [elapsed, setElapsed] = useState(0.1);

  useEffect(() => {
    const t1 = setTimeout(() => setStep(1), 350);
    const t2 = setTimeout(() => setStep(2), 950);
    const timer = setInterval(() => setElapsed((e) => Number((e + 0.1).toFixed(1))), 100);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearInterval(timer);
    };
  }, []);

  return (
    <div className="min-w-[270px] space-y-2.5 py-0.5" role="status" aria-label="Kora đang xử lý">
      <div className="flex items-center justify-between gap-4">
        <span className="inline-flex items-center gap-2 text-xs font-semibold text-zinc-900">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-teal-700" />
          <AnimatePresence mode="wait">
            <motion.span
              key={step}
              initial={reduce ? false : { opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={reduce ? undefined : { opacity: 0, y: -4 }}
              transition={{ duration: 0.18 }}
            >
              {step === 0 ? 'Đang hiểu câu hỏi...' : step === 1 ? 'Đang truy vấn dữ liệu...' : 'Đang tổng hợp phản hồi...'}
            </motion.span>
          </AnimatePresence>
        </span>
        <span className="rounded-md bg-zinc-100 px-1.5 py-0.5 font-mono text-[10.5px] tabular-nums text-zinc-500">
          {elapsed.toFixed(1)}s
        </span>
      </div>
      <div className="relative h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
        <motion.div
          className="relative h-full overflow-hidden rounded-full bg-gradient-to-r from-zinc-900 via-teal-700 to-teal-500"
          initial={{ width: '14%' }}
          animate={{ width: step === 0 ? '36%' : step === 1 ? '74%' : '94%' }}
          transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
        >
          {!reduce && (
            <motion.span
              aria-hidden="true"
              className="absolute inset-y-0 w-16 bg-gradient-to-r from-transparent via-white/45 to-transparent"
              animate={{ x: [-64, 300] }}
              transition={{ duration: 1.15, repeat: Infinity, ease: 'linear' }}
            />
          )}
        </motion.div>
      </div>
      <div className="space-y-1.5">
        {AGENT_STEPS.map((label, idx) => {
          const done = idx < step;
          const active = idx === step;
          return (
            <motion.div
              key={label}
              initial={reduce ? false : { opacity: 0, x: -6 }}
              animate={{ opacity: idx <= step ? 1 : 0.38, x: 0 }}
              transition={{ duration: 0.22, delay: idx * 0.04 }}
              className="flex items-center gap-2 text-[11.5px]"
            >
              <span
                className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full transition-colors duration-200 ${
                  done
                    ? 'bg-teal-700 text-white'
                    : active
                      ? 'bg-zinc-900 text-white'
                      : 'bg-zinc-200 text-zinc-400'
                }`}
              >
                <AnimatePresence mode="wait">
                  {done ? (
                    <motion.span
                      key="check"
                      initial={{ scale: 0, rotate: -45 }}
                      animate={{ scale: 1, rotate: 0 }}
                      exit={{ scale: 0 }}
                      transition={{ type: 'spring', stiffness: 520, damping: 24 }}
                    >
                      <Check className="h-2.5 w-2.5" />
                    </motion.span>
                  ) : (
                    <motion.span
                      key="dot"
                      initial={{ scale: 0 }}
                      animate={{ scale: 1 }}
                      exit={{ scale: 0 }}
                      className={`h-1.5 w-1.5 rounded-full bg-current ${
                        active ? 'animate-pulse' : ''
                      }`}
                    />
                  )}
                </AnimatePresence>
              </span>
              <span
                className={
                  done
                    ? 'text-zinc-400 line-through'
                    : active
                      ? 'font-medium text-zinc-900'
                      : 'text-zinc-400'
                }
              >
                {label}
              </span>
            </motion.div>
          );
        })}
      </div>
    </div>
  );
}

export function RevealBotText({ text, isFresh }) {
  const reduce = useReducedMotion();
  const full = String(text || '');
  const [shownLen, setShownLen] = useState(isFresh && !reduce ? Math.min(24, full.length) : full.length);

  useEffect(() => {
    if (!isFresh || reduce || shownLen >= full.length) return;
    // Tự điều chỉnh tốc độ để tin nhắn dài vẫn hiện xong trong ~0.9s (không bắt chờ)
    const stepSize = Math.max(6, Math.ceil(full.length / 26));
    const timer = setTimeout(() => {
      setShownLen((prev) => Math.min(full.length, prev + stepSize));
    }, 24);
    return () => clearTimeout(timer);
  }, [isFresh, reduce, shownLen, full.length]);

  const done = shownLen >= full.length;
  return (
    <div className="relative">
      <FormattedBotText text={done ? full : full.slice(0, shownLen)} />
      {!done && (
        <span
          aria-hidden="true"
          className="ml-0.5 inline-block h-3.5 w-1.5 translate-y-0.5 animate-pulse rounded-sm bg-teal-600"
        />
      )}
    </div>
  );
}

// AgentReportCard được tách sang ../components/AgentReportCard.jsx (Recharts + Xuất Excel/CSV/Word/PDF/JSON)

export function CitationList({ sources }) {
  const [expandedKey, setExpandedKey] = useState(null);
  if (!sources || sources.length === 0) return null;

  const activeSource = sources.find((s) => s.key === expandedKey) || null;

  const scoreTone = (pct) => {
    if (pct >= 75) return 'bg-emerald-50 text-emerald-700 ring-emerald-200';
    if (pct >= 60) return 'bg-teal-50 text-teal-800 ring-teal-200';
    return 'bg-zinc-100 text-zinc-600 ring-zinc-200';
  };

  return (
    <div className="mt-3.5 border-t border-zinc-100 pt-3">
      <div className="mb-2 flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
        <span className="inline-flex items-center gap-1.5">
          <BookOpen className="h-3.5 w-3.5 text-teal-700" />
          <span>Nguồn trích dẫn ({sources.length})</span>
        </span>
        {sources.some((s) => s.excerpt) && (
          <span className="font-normal normal-case text-zinc-400">Bấm để đối chiếu đoạn trích</span>
        )}
      </div>
      <div className="flex flex-wrap gap-1.5">
        {sources.map((s) => {
          const isOpen = expandedKey === s.key;
          const pct =
            s.score != null && s.score > 0 && s.score <= 1 ? Math.round(s.score * 100) : null;
          return (
            <button
              key={s.key}
              type="button"
              onClick={() => setExpandedKey(isOpen ? null : s.key)}
              disabled={!s.excerpt}
              className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium ring-1 ring-inset transition-all ${
                isOpen
                  ? 'bg-zinc-900 text-white ring-zinc-900 shadow-card'
                  : 'bg-zinc-50 text-zinc-700 ring-zinc-200 hover:bg-zinc-100 hover:text-zinc-950'
              } disabled:cursor-default`}
            >
              <FileText className="h-3.5 w-3.5 shrink-0" />
              <span className="max-w-[220px] truncate">{s.title}</span>
              {s.page != null && s.page !== '' && (
                <span className={isOpen ? 'text-zinc-300' : 'text-zinc-400'}>tr.{s.page}</span>
              )}
              {pct != null && (
                <span
                  className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold tabular-nums ring-1 ring-inset ${
                    isOpen ? 'bg-white/15 text-white ring-white/20' : scoreTone(pct)
                  }`}
                >
                  {pct}%
                </span>
              )}
            </button>
          );
        })}
      </div>
      <AnimatePresence initial={false}>
        {activeSource?.excerpt && (
          <motion.div
            key={activeSource.key}
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <div className="mt-2.5 rounded-xl border border-zinc-200 bg-zinc-50/90 p-3.5 text-xs">
              <div className="mb-2 flex items-center justify-between gap-2 border-b border-zinc-200/80 pb-2">
                <div className="flex min-w-0 items-center gap-2">
                  <FileText className="h-3.5 w-3.5 shrink-0 text-teal-700" />
                  <span className="truncate font-semibold text-zinc-900">
                    {activeSource.title}
                    {activeSource.page ? ` · Trang ${activeSource.page}` : ''}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => setExpandedKey(null)}
                  className="shrink-0 text-[11px] font-semibold text-zinc-500 hover:text-zinc-950"
                >
                  Đóng
                </button>
              </div>
              <div className="whitespace-pre-wrap break-words border-l-2 border-teal-700 pl-3 leading-relaxed text-zinc-700">
                {activeSource.excerpt}
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/* ============================================================================
   Main Flagship Kora AI Workspace
   ============================================================================ */

