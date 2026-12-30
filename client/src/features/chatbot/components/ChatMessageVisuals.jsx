import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  AlertTriangle,
  BookOpen,
  Check,
  Clock,
  Copy,
  FileText,
  Loader2,
  RefreshCw,
} from 'lucide-react';
import {
  formatChatDateTime,
  getActionExpiry,
  getMessageProvenance,
  parseIsoDate,
} from '../useKoraChat.js';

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

/* ============================================================================
   Tiến trình chờ: pha theo THỜI GIAN CHỜ THẬT kể từ lúc gửi (startedAt),
   không nhảy bước cố định 350/950ms như trước. Nhãn pha là vùng aria-live
   để trình đọc màn hình nghe được chuyển pha; đồng hồ giây là aria-hidden
   để không đọc spam mỗi 0.1s.
   ============================================================================ */

const WAIT_PHASES = [
  { untilSec: 2.5, label: 'Đang hiểu câu hỏi', step: 'Hiểu câu hỏi & phạm vi phân quyền của bạn' },
  { untilSec: 9, label: 'Đang tra cứu dữ liệu', step: 'Tra cứu cơ sở dữ liệu / kho tri thức' },
  { untilSec: 20, label: 'Đang tổng hợp câu trả lời', step: 'Tổng hợp & đối chiếu nguồn trích dẫn' },
  { untilSec: Infinity, label: 'Máy chủ đang thức dậy, chờ chút', step: 'Máy chủ đang thức dậy sau thời gian nghỉ — vẫn đang xử lý, đừng gửi lại' },
];

export function waitPhaseFor(elapsedSec) {
  const idx = WAIT_PHASES.findIndex((p) => elapsedSec < p.untilSec);
  return idx === -1 ? WAIT_PHASES.length - 1 : idx;
}

export function AgentThinkingSteps({ startedAt, compact = false }) {
  const reduce = useReducedMotion();
  const [elapsed, setElapsed] = useState(() => {
    const start = parseIsoDate(startedAt);
    return start ? Math.max(0, (Date.now() - start.getTime()) / 1000) : 0;
  });

  useEffect(() => {
    const start = parseIsoDate(startedAt);
    const base = start ? start.getTime() : Date.now();
    const tick = () => setElapsed(Math.max(0, (Date.now() - base) / 1000));
    tick();
    const timer = setInterval(tick, 250);
    return () => clearInterval(timer);
  }, [startedAt]);

  const step = waitPhaseFor(elapsed);
  const phase = WAIT_PHASES[step];
  const longWait = elapsed >= 25;

  return (
    <div className={`${compact ? 'min-w-[220px]' : 'min-w-[270px]'} space-y-2.5 py-0.5`}>
      <div className="flex items-center justify-between gap-4">
        <span className="inline-flex items-center gap-2 text-xs font-semibold text-zinc-900">
          <Loader2 className="h-3.5 w-3.5 animate-spin text-teal-700" aria-hidden="true" />
          {/* Chỉ nhãn pha vào live region: đổi pha mới đọc, không đọc từng giây. */}
          <span role="status" aria-live="polite" aria-atomic="true">
            {phase.label}…
          </span>
        </span>
        <span
          aria-hidden="true"
          className="rounded-md bg-zinc-100 px-1.5 py-0.5 font-mono text-[10.5px] tabular-nums text-zinc-500"
        >
          {elapsed.toFixed(1)}s
        </span>
      </div>
      <div aria-hidden="true" className="relative h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
        <motion.div
          className="relative h-full overflow-hidden rounded-full bg-gradient-to-r from-zinc-900 via-teal-700 to-teal-500"
          initial={{ width: '14%' }}
          animate={{ width: step === 0 ? '30%' : step === 1 ? '60%' : step === 2 ? '85%' : '95%' }}
          transition={{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }}
        >
          {!reduce && (
            <motion.span
              className="absolute inset-y-0 w-16 bg-gradient-to-r from-transparent via-white/45 to-transparent"
              animate={{ x: [-64, 300] }}
              transition={{ duration: 1.15, repeat: Infinity, ease: 'linear' }}
            />
          )}
        </motion.div>
      </div>
      {!compact && (
        <ol className="space-y-1.5">
          {WAIT_PHASES.map((p, idx) => {
            const done = idx < step;
            const active = idx === step;
            return (
              <li
                key={p.label}
                aria-current={active ? 'step' : undefined}
                className="flex items-center gap-2 text-[11.5px]"
              >
                <span
                  aria-hidden="true"
                  className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full transition-colors duration-200 ${
                    done
                      ? 'bg-teal-700 text-white'
                      : active
                        ? 'bg-zinc-900 text-white'
                        : 'bg-zinc-200 text-zinc-400'
                  }`}
                >
                  {done ? (
                    <Check className="h-2.5 w-2.5" />
                  ) : (
                    <span className={`h-1.5 w-1.5 rounded-full bg-current ${active ? 'animate-pulse' : ''}`} />
                  )}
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
                  {p.step}
                </span>
              </li>
            );
          })}
        </ol>
      )}
      {longWait && (
        <p className="text-[11.5px] leading-relaxed text-zinc-500">
          Vẫn đang xử lý — câu hỏi phức tạp có thể lâu hơn bình thường. Vui lòng chờ thêm,
          đừng gửi lại để tránh trùng yêu cầu.
        </p>
      )}
    </div>
  );
}

/* ============================================================================
   Nút Thử lại cho tin nhắn lỗi: gửi lại đúng câu hỏi gốc, khoá khi đang chạy.
   ============================================================================ */

export function ChatRetryButton({ question, disabled = false, onRetry, compact = false }) {
  if (!question) {
    return (
      <p className={`${compact ? 'text-[11px]' : 'text-xs'} mt-2 text-[#B42318]/80`}>
        Không còn câu hỏi gốc để gửi lại tự động — vui lòng nhập lại câu hỏi ở ô bên dưới.
      </p>
    );
  }
  return (
    <div className="mt-2.5 flex flex-wrap items-center gap-2">
      <button
        type="button"
        disabled={disabled}
        onClick={onRetry}
        aria-label={`Thử lại: gửi lại câu hỏi “${question}”`}
        className={`inline-flex items-center gap-1.5 rounded-lg bg-[#B42318] font-semibold text-white shadow-card transition-colors hover:bg-[#912018] disabled:cursor-not-allowed disabled:opacity-50 ${
          compact ? 'px-2.5 py-1 text-[11px]' : 'px-3 py-1.5 text-xs'
        }`}
      >
        <RefreshCw className={`${compact ? 'h-3 w-3' : 'h-3.5 w-3.5'} ${disabled ? 'animate-spin' : ''}`} aria-hidden="true" />
        {disabled ? 'Đang gửi…' : 'Thử lại'}
      </button>
      <span className={`${compact ? 'text-[10.5px]' : 'text-[11px]'} text-[#B42318]/80`}>
        Gửi lại đúng câu hỏi trên
      </span>
    </div>
  );
}

/* ============================================================================
   Footer provenance: nguồn / thời điểm / phạm vi / giới hạn.
   Đọc từ m.provenance hoặc agent_meta.provenance; thiếu field nào ẩn field
   đó, thiếu hẳn thì không render (tương thích backend cũ).
   ============================================================================ */

function provenanceItems(prov) {
  if (!prov) return [];
  const asText = (v) =>
    Array.isArray(v) ? v.filter(Boolean).join('; ') : v != null && String(v).trim() ? String(v).trim() : '';
  const asOfRaw = prov.asOf || prov.as_of || prov.generatedAt || prov.generated_at || prov.timestamp;
  const asOf = asText(prov.asOfLabel || prov.as_of_label) || formatChatDateTime(asOfRaw);
  return [
    ['Nguồn', asText(prov.source || prov.sourceLabel || prov.source_label)],
    ['Thời điểm', asOf],
    ['Phạm vi', asText(prov.scope || prov.scopeLabel || prov.scope_label)],
    ['Giới hạn', asText(prov.limitations || prov.limitation || prov.limit || prov.caveat)],
  ].filter(([, value]) => value);
}

export function ProvenanceFooter({ message, compact = false }) {
  const items = provenanceItems(getMessageProvenance(message));
  if (items.length === 0) return null;
  return (
    <footer
      aria-label="Nguồn và phạm vi của câu trả lời"
      className={`mt-3 border-t border-zinc-100 pt-2.5 ${compact ? 'text-[10.5px]' : 'text-[11px]'} leading-relaxed text-zinc-500`}
    >
      <dl className="flex flex-wrap gap-x-3 gap-y-0.5">
        {items.map(([label, value]) => (
          <div key={label} className="flex min-w-0 gap-1">
            <dt className="shrink-0 font-semibold text-zinc-600">{label}:</dt>
            <dd className="min-w-0 break-words">{value}</dd>
          </div>
        ))}
      </dl>
    </footer>
  );
}

/* ============================================================================
   Hệ quả + thời hạn của thẻ xác nhận hành động.
   Hệ quả: ưu tiên action.consequence/effect/impact/warning nếu backend trả,
   không có thì suy ra từ title/summary + nguyên tắc chưa xác nhận = chưa
   thay đổi dữ liệu. Thời hạn: chỉ hiện khi có expires_at/expiresAt.
   ============================================================================ */

/** Tick mỗi 30s khi active (để trạng thái hết hạn tự cập nhật khi đang mở). */
export function useNowTick(active) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return undefined;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

function remainingLabel(expiry, nowMs) {
  const diffSec = Math.round((expiry.getTime() - nowMs) / 1000);
  if (diffSec <= 0) return 'đã hết hạn';
  if (diffSec < 60) return `còn ${diffSec} giây`;
  const mins = Math.round(diffSec / 60);
  if (mins < 60) return `còn khoảng ${mins} phút`;
  const hours = Math.floor(mins / 60);
  const rest = mins % 60;
  return `còn khoảng ${hours} giờ${rest ? ` ${rest} phút` : ''}`;
}

export function ActionConsequence({ action, actionState, nowMs, compact = false }) {
  if (!action) return null;
  const expiry = getActionExpiry(action);
  const now = nowMs ?? Date.now();
  const expired = Boolean(expiry && expiry.getTime() <= now);
  const pending = actionState === 'pending' || actionState === 'executing';
  const stated =
    action.consequence || action.effect || action.impact || action.warning || '';
  const consequence =
    String(stated || '').trim() ||
    (pending || expired
      ? `Khi bạn bấm “Xác nhận thực hiện”, hệ thống sẽ thực hiện ngay: ${action.title || 'hành động này'}${
          action.summary ? ` — ${action.summary}` : ''
        }. Chưa xác nhận (hoặc bấm Huỷ) thì chưa có dữ liệu nào bị thay đổi.`
      : '');

  if (!consequence && !expiry) return null;
  const textSize = compact ? 'text-[11px]' : 'text-xs';
  return (
    <div className={`mt-3 space-y-1.5 rounded-xl bg-amber-50/80 p-3 ring-1 ring-inset ring-amber-200/70 ${textSize} leading-relaxed text-amber-950`}>
      {consequence && (
        <p className="flex items-start gap-1.5">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-700" aria-hidden="true" />
          <span>
            <span className="font-semibold">Hệ quả: </span>
            {consequence}
          </span>
        </p>
      )}
      {expiry && (pending || expired || actionState === 'expired') && (
        <p
          role={expired ? 'alert' : undefined}
          className={`flex items-start gap-1.5 ${expired ? 'font-semibold text-[#B42318]' : 'text-amber-900'}`}
        >
          <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>
            {expired
              ? `Thẻ xác nhận đã hết hạn lúc ${formatChatDateTime(expiry.toISOString())} — hãy hỏi lại để Kora tạo thẻ mới.`
              : `Hạn xác nhận: ${formatChatDateTime(expiry.toISOString())} (${remainingLabel(expiry, now)}). Quá hạn, thẻ không còn thực hiện được.`}
          </span>
        </p>
      )}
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

// AgentReportCard được tách sang ../components/AgentReportCard.jsx (Recharts: KPI + biểu đồ + bảng)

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

