import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  ArrowUp,
  ArrowUpRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronDown,
  FileText,
  Loader2,
  Maximize2,
  Plus,
  Sparkles,
  X,
} from 'lucide-react';
import { Alert, Badge, Button, Skeleton } from '../../../components/ui';
import {
  formatChatTime,
  ROLE_QUICK_CHIPS,
  useKoraChat,
  resolveRetryQuestion,
  isActionExpired,
  getActionExpiry,
} from '../useKoraChat.js';
import {
  AgentThinkingSteps,
  ChatRetryButton,
  ProvenanceFooter,
  ActionConsequence,
  useNowTick,
} from './ChatMessageVisuals.jsx';

function renderInline(text) {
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
          className="mx-0.5 inline-flex items-center rounded bg-teal-50 px-1 py-0.5 text-[10.5px] font-medium text-teal-800 ring-1 ring-inset ring-teal-200/80"
        >
          {part.slice(1, -1)}
        </span>
      );
    }
    return part;
  });
}

function PopupBotText({ text }) {
  const lines = String(text || '').split('\n');
  return (
    <div className="space-y-1 text-[13px] leading-relaxed text-zinc-800">
      {lines.map((line, idx) => {
        const trimmed = line.trim();
        if (!trimmed) return <div key={idx} className="h-0.5" />;
        const bullet = trimmed.match(/^[-•*]\s+(.+)$/);
        if (bullet) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-0.5">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-teal-600" />
              <span className="min-w-0 flex-1">{renderInline(bullet[1])}</span>
            </div>
          );
        }
        return (
          <p key={idx} className="break-words">
            {renderInline(line)}
          </p>
        );
      })}
    </div>
  );
}

function PopupWidget({ widget, onNavigate }) {
  if (!widget || widget.kind !== 'analytics') return null;
  const metrics = Array.isArray(widget.metrics) ? widget.metrics.slice(0, 4) : [];
  const bars = Array.isArray(widget.bars) ? widget.bars.slice(0, 4) : [];

  return (
    <div className="mt-2 overflow-hidden rounded-xl border border-zinc-200/90 bg-white shadow-card">
      <div className="flex items-center justify-between gap-2 border-b border-zinc-100 bg-[#FAF9F6] px-3 py-2">
        <span className="flex min-w-0 items-center gap-1.5 text-xs font-semibold text-zinc-950">
          <BarChart3 className="h-3.5 w-3.5 shrink-0 text-teal-700" />
          <span className="truncate">{widget.title}</span>
        </span>
        {widget.link?.to && (
          <Link
            to={widget.link.to}
            onClick={onNavigate}
            className="inline-flex shrink-0 items-center gap-0.5 text-[10.5px] font-semibold text-teal-700 hover:underline"
          >
            Xem
            <ArrowUpRight className="h-3 w-3" />
          </Link>
        )}
      </div>
      <div className="space-y-2.5 p-2.5">
        {metrics.length > 0 && (
          <div className="grid grid-cols-2 gap-1.5">
            {metrics.map((m, i) => (
              <div key={i} className="rounded-lg border border-zinc-100 bg-zinc-50/70 px-2.5 py-1.5">
                <div className="truncate text-[10px] text-zinc-500">{m.label}</div>
                <div className="text-sm font-semibold tabular-nums text-zinc-950">{m.value}</div>
              </div>
            ))}
          </div>
        )}
        {bars.length > 0 && (
          <div className="space-y-1.5">
            {bars.map((b, i) => (
              <div key={b.label} className="space-y-0.5">
                <div className="flex justify-between text-[10.5px]">
                  <span className="truncate text-zinc-600">{b.label}</span>
                  <span className="tabular-nums font-medium text-zinc-900">
                    {b.value} · {b.pct}%
                  </span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-zinc-100">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${Math.max(b.pct, 3)}%` }}
                    transition={{ duration: 0.45, delay: i * 0.05 }}
                    className={`h-full rounded-full ${i === 0 ? 'bg-zinc-900' : 'bg-teal-700'}`}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function KoraChatPopup({ open, onClose }) {
  const navigate = useNavigate();
  const reduce = useReducedMotion();
  const {
    user,
    messages,
    historyLoading,
    sending,
    models,
    efforts,
    configuredModel,
    selectedModel,
    setSelectedModel,
    selectedEffort,
    setSelectedEffort,
    sendQuestion,
    retryMessage,
    confirmAction,
    cancelAction,
  } = useKoraChat({ enabled: open });

  const [popupFile, setPopupFile] = useState(null);
  const [popupModelOpen, setPopupModelOpen] = useState(false);
  const popupFileRef = useRef(null);
  const activeModelObj = models.find((m) => m.id === selectedModel);
  const effortSuffix = selectedEffort === 'high' ? ' · Cao' : selectedEffort === 'low' ? ' · Thấp' : '';
  const activeModelLabel = `${activeModelObj ? activeModelObj.label : (configuredModel || 'Auto')}${effortSuffix}`;

  const hasPendingExpiry = messages.some(
    (m) => m.action && m.actionState === 'pending' && getActionExpiry(m.action),
  );
  const nowMs = useNowTick(hasPendingExpiry);

  const [input, setInput] = useState('');
  const scrollRef = useRef(null);
  const inputRef = useRef(null);

  const role = String(user?.role || 'employee').toLowerCase();
  const quickChips = (ROLE_QUICK_CHIPS[role] || ROLE_QUICK_CHIPS.employee).slice(0, 4);
  const myInitial = (user?.fullName || user?.email || 'B').trim().charAt(0).toUpperCase();
  const firstName = (user?.fullName || '').trim().split(/\s+/).slice(-1)[0] || 'bạn';

  useEffect(() => {
    if (!open) return;
    const t = setTimeout(() => inputRef.current?.focus(), 140);
    return () => clearTimeout(t);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => {
      if (e.key === 'Escape') onClose?.();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    const raf = requestAnimationFrame(() => {
      const el = scrollRef.current;
      if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    });
    const t = setTimeout(() => {
      const el = scrollRef.current;
      if (el) el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }, 120);
    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(t);
    };
  }, [open, messages, sending]);

  const handleSubmit = async (raw) => {
    const fileToSend = raw == null ? popupFile : null;
    const q = (raw ?? input).trim();
    if ((!q && !fileToSend) || sending) return;
    setInput('');
    if (fileToSend) setPopupFile(null);
    setPopupModelOpen(false);
    await sendQuestion(q, fileToSend ? { file: fileToSend } : undefined);
  };

  const handleExpand = () => {
    onClose?.();
    navigate('/chatbot');
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.section
          key="kora-popup"
          role="dialog"
          aria-label="Trò chuyện nhanh với Kora AI"
          initial={reduce ? { opacity: 0 } : { opacity: 0, y: 18, scale: 0.94 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={reduce ? { opacity: 0 } : { opacity: 0, y: 14, scale: 0.95 }}
          transition={{ type: 'spring', stiffness: 420, damping: 32 }}
          style={{ transformOrigin: 'bottom right' }}
          className="fixed bottom-20 right-4 z-40 flex h-[min(560px,calc(100dvh-7.5rem))] w-[min(392px,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-zinc-200/90 bg-white shadow-pop sm:right-5"
        >
          {/* Header */}
          <header className="flex shrink-0 items-center justify-between gap-2 border-b border-zinc-200/80 bg-[#FAF9F6] px-3.5 py-2.5">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="relative shrink-0">
                <motion.img
                  src="/logo.jpg"
                  alt="Kora AI"
                  animate={
                    reduce
                      ? undefined
                      : sending
                        ? { y: [0, -3, 0], rotate: [-6, 6, -6] }
                        : { y: [0, -1.5, 0], rotate: [-2, 2, -2] }
                  }
                  transition={{ duration: sending ? 0.9 : 3.4, repeat: Infinity, ease: 'easeInOut' }}
                  className="h-9 w-9 rounded-xl object-cover ring-1 ring-zinc-200/90"
                />
                <span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full bg-teal-500 ring-2 ring-[#FAF9F6]">
                  {sending && (
                    <span className="absolute inset-0 animate-ping rounded-full bg-teal-400 opacity-75" />
                  )}
                </span>
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <h2 className="truncate text-[13.5px] font-bold tracking-[-0.015em] text-zinc-950">
                    Kora AI
                  </h2>
                  <span className="rounded-full bg-teal-50 px-1.5 py-0.5 text-[9.5px] font-semibold text-teal-800 ring-1 ring-inset ring-teal-200/80">
                    Đồng bộ
                  </span>
                </div>
                <p className="truncate text-[10.5px] text-zinc-500">
                  {sending ? 'Đang xử lý yêu cầu...' : 'Tự động đồng bộ với trang Kora AI'}
                </p>
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-1">
              <button
                type="button"
                onClick={handleExpand}
                title="Mở toàn màn hình (/chatbot)"
                aria-label="Mở toàn màn hình"
                className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 transition-colors hover:bg-zinc-200/70 hover:text-zinc-950"
              >
                <Maximize2 className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={onClose}
                title="Thu gọn"
                aria-label="Đóng cửa sổ chat"
                className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 transition-colors hover:bg-zinc-200/70 hover:text-zinc-950"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </header>

          {/* Messages */}
          <div
            ref={scrollRef}
            className="nice-scroll flex-1 space-y-3 overflow-y-auto bg-[#F8F8F6] px-3.5 py-3"
          >
            {historyLoading ? (
              <div className="space-y-2.5">
                <Skeleton className="h-12 w-3/4 rounded-xl" />
                <Skeleton className="ml-auto h-10 w-1/2 rounded-xl" />
                <Skeleton className="h-14 w-4/5 rounded-xl" />
              </div>
            ) : messages.length === 0 ? (
              <div className="flex h-full flex-col items-center justify-center px-4 text-center">
                <motion.img
                  src="/logo.jpg"
                  alt="Kora AI"
                  animate={reduce ? undefined : { y: [0, -5, 0], rotate: [-3, 3, -3] }}
                  transition={{ duration: 3, repeat: Infinity, ease: 'easeInOut' }}
                  className="h-16 w-16 rounded-2xl object-cover shadow-card ring-1 ring-zinc-200/90"
                />
                <p className="mt-3 text-sm font-semibold text-zinc-950">
                  Chào {firstName}!
                </p>
                <p className="mt-1 text-xs leading-relaxed text-zinc-500">
                  Hỏi nhanh quy chế, thống kê DB hoặc chấm công ngay tại đây — tin nhắn luôn đồng bộ với trang Kora AI.
                </p>
              </div>
            ) : (
              messages.map((m, msgIndex) =>
                m.role === 'user' ? (
                  <motion.div
                    key={m.id}
                    initial={reduce ? false : { opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="flex flex-row-reverse items-end gap-2"
                  >
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-[10px] font-semibold text-white">
                      {myInitial}
                    </span>
                    <div className="max-w-[80%]">
                      <div className="whitespace-pre-wrap break-words rounded-2xl rounded-br-sm bg-zinc-900 px-3 py-2 text-[13px] leading-relaxed text-white shadow-card">
                        {m.text}
                      </div>
                      <div className="mt-0.5 text-right text-[10px] text-zinc-400">
                        {formatChatTime(m.createdAt)}
                      </div>
                    </div>
                  </motion.div>
                ) : (
                  <motion.div
                    key={m.id}
                    initial={reduce ? false : { opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="flex items-start gap-2"
                  >
                    <img
                      src="/logo.jpg"
                      alt=""
                      className="mt-0.5 h-6 w-6 shrink-0 rounded-lg object-cover ring-1 ring-zinc-200/80"
                    />
                    <div className="min-w-0 flex-1 max-w-[88%]">
                      <div
                        className={`rounded-2xl rounded-tl-sm px-3 py-2.5 shadow-card ${
                          m.error
                            ? 'border border-red-200 bg-[#FEF3F2] text-[#B42318]'
                            : 'border border-zinc-200/90 bg-white text-zinc-800'
                        }`}
                      >
                        {m.typing ? (
                          <AgentThinkingSteps startedAt={m.createdAt} compact />
                        ) : m.widget ? (
                          <p className="text-xs font-medium text-zinc-600">
                            Báo cáo trực tiếp từ DB theo quyền của bạn:
                          </p>
                        ) : (
                          <PopupBotText text={m.text} />
                        )}

                        {!m.typing && Array.isArray(m.sources) && m.sources.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1 border-t border-zinc-100 pt-2">
                            {m.sources.slice(0, 3).map((s) => (
                              <span
                                key={s.key}
                                className="inline-flex items-center gap-1 rounded-md bg-zinc-50 px-1.5 py-0.5 text-[10px] font-medium text-zinc-600 ring-1 ring-inset ring-zinc-200"
                              >
                                <BookOpen className="h-2.5 w-2.5 text-teal-700" />
                                <span className="max-w-[140px] truncate">{s.title}</span>
                              </span>
                            ))}
                          </div>
                        )}
                        {!m.typing && m.error && (
                          <ChatRetryButton
                            compact
                            question={resolveRetryQuestion(messages, msgIndex, m)}
                            disabled={sending}
                            onRetry={() =>
                              retryMessage({
                                ...m,
                                retryQuestion: resolveRetryQuestion(messages, msgIndex, m),
                              })
                            }
                          />
                        )}
                        {!m.typing && !m.error && <ProvenanceFooter message={m} compact />}
                      </div>

                      {!m.typing && m.widget && (
                        <PopupWidget widget={m.widget} onNavigate={onClose} />
                      )}

                      {!m.typing && m.action && (
                        <div className="mt-2 rounded-xl border border-zinc-200 bg-white p-3 shadow-card">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-xs font-semibold text-zinc-950">
                              {m.action.title}
                            </span>
                            {m.actionState === 'done' && (
                              <Badge tone="green">
                                <Check className="h-2.5 w-2.5" /> Đã xong
                              </Badge>
                            )}
                            {m.actionState === 'cancelled' && <Badge tone="slate">Đã huỷ</Badge>}
                            {(m.actionState === 'expired' ||
                              (m.actionState === 'pending' && isActionExpired(m.action, nowMs))) && (
                              <Badge tone="red">Đã hết hạn</Badge>
                            )}
                            {m.actionState === 'history' && <Badge tone="slate">Lịch sử</Badge>}
                          </div>
                          {m.action.summary && (
                            <p className="mt-1 text-[11.5px] text-zinc-600">{m.action.summary}</p>
                          )}
                          <ActionConsequence
                            action={m.action}
                            actionState={m.actionState}
                            nowMs={nowMs}
                            compact
                          />
                          {m.actionError && (
                            <Alert tone="error" className="mt-2">
                              {m.actionError}
                            </Alert>
                          )}
                          {(m.actionState === 'pending' || m.actionState === 'executing') && (
                            <div className="mt-2.5 flex gap-1.5">
                              <Button
                                type="button"
                                size="sm"
                                variant="primary"
                                loading={m.actionState === 'executing'}
                                disabled={isActionExpired(m.action, nowMs)}
                                onClick={() => confirmAction(m)}
                              >
                                {isActionExpired(m.action, nowMs) ? 'Đã hết hạn' : 'Xác nhận'}
                              </Button>
                              <Button
                                type="button"
                                size="sm"
                                variant="secondary"
                                disabled={m.actionState === 'executing'}
                                onClick={() => cancelAction(m.id)}
                              >
                                Huỷ
                              </Button>
                            </div>
                          )}
                        </div>
                      )}

                      {!m.typing && (
                        <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-zinc-400">
                          <span>{formatChatTime(m.createdAt)}</span>
                          {m.elapsedSec && (
                            <span className="font-mono text-[9.5px] tabular-nums text-zinc-500">
                              · {m.elapsedSec}s
                            </span>
                          )}
                          {!m.error && m.mode === 'live_data' && (
                            <span className="font-semibold text-teal-700">· Live DB</span>
                          )}
                        </div>
                      )}
                    </div>
                  </motion.div>
                ),
              )
            )}
          </div>

          {/* Quick chips + composer */}
          <div className="shrink-0 border-t border-zinc-200/80 bg-white px-3 pb-3 pt-2">
            <div className="mb-2 flex gap-1.5 overflow-x-auto pb-0.5">
              {quickChips.map((chip) => (
                <button
                  key={chip}
                  type="button"
                  disabled={sending}
                  onClick={() => handleSubmit(chip)}
                  className="shrink-0 rounded-full border border-zinc-200 bg-zinc-50 px-2.5 py-1 text-[11px] font-medium text-zinc-700 transition-colors hover:border-zinc-900 hover:bg-zinc-900 hover:text-white disabled:opacity-50"
                >
                  {chip}
                </button>
              ))}
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSubmit();
              }}
              className="relative rounded-xl border border-zinc-200/90 bg-[#FAF9F6] p-1.5 transition-all focus-within:border-zinc-900 focus-within:bg-white focus-within:ring-2 focus-within:ring-zinc-900/10"
            >
              <input
                ref={popupFileRef}
                type="file"
                accept=".pdf,.docx,.xlsx,.doc,.xls,.csv,.txt"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = '';
                  if (f) setPopupFile(f);
                }}
                className="hidden"
              />

              <AnimatePresence>
                {popupModelOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 6 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: 6 }}
                    transition={{ duration: 0.14 }}
                    className="absolute bottom-[calc(100%+6px)] right-0 z-30 w-56 overflow-hidden rounded-xl border border-zinc-200 bg-white p-1.5 shadow-lift"
                  >
                    {(models.length > 0
                      ? models
                      : [
                          { id: 'auto', label: configuredModel || 'Auto' },
                          { id: 'fast_path', label: 'Fast-Path' },
                        ]
                    ).map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setSelectedModel(m.id)}
                        className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-[11.5px] ${
                          selectedModel === m.id
                            ? 'bg-teal-50 font-semibold text-teal-900'
                            : 'text-zinc-700 hover:bg-zinc-50'
                        }`}
                      >
                        <span className="truncate">{m.label}</span>
                        {selectedModel === m.id && <Check className="h-3.5 w-3.5 shrink-0 text-teal-700" />}
                      </button>
                    ))}
                    <div className="my-1.5 border-t border-zinc-100" />
                    <div className="grid grid-cols-3 gap-0.5 rounded-lg bg-zinc-100 p-0.5">
                      {efforts.map((ef) => (
                        <button
                          key={ef.id}
                          type="button"
                          onClick={() => setSelectedEffort(ef.id)}
                          className={`rounded-md py-1 text-[10.5px] font-semibold ${
                            selectedEffort === ef.id
                              ? 'bg-zinc-900 text-white'
                              : 'text-zinc-600'
                          }`}
                        >
                          {ef.label}
                        </button>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {popupFile && (
                <div className="mb-1 flex items-center gap-1.5 px-1">
                  <span className="inline-flex max-w-full items-center gap-1 rounded-lg bg-teal-50 px-2 py-0.5 text-[10.5px] font-medium text-teal-900 ring-1 ring-inset ring-teal-200">
                    <FileText className="h-3 w-3 shrink-0 text-teal-700" />
                    <span className="truncate">{popupFile.name}</span>
                    <button
                      type="button"
                      onClick={() => setPopupFile(null)}
                      aria-label="Gỡ tệp"
                      className="text-teal-700 hover:text-teal-950"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                </div>
              )}

              <textarea
                ref={inputRef}
                rows={1}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSubmit();
                  }
                }}
                disabled={sending}
                placeholder={popupFile ? 'Hỏi về tệp đính kèm...' : 'Nhắn nhanh cho Kora AI...'}
                className="max-h-20 min-h-[32px] w-full resize-none bg-transparent px-2 py-1 text-[13px] text-zinc-950 placeholder:text-zinc-400 focus:outline-none disabled:opacity-60"
              />

              <div className="mt-0.5 flex items-center justify-between gap-1.5 px-0.5">
                <button
                  type="button"
                  onClick={() => popupFileRef.current?.click()}
                  title="Đính kèm tệp hỏi ngay"
                  aria-label="Đính kèm tệp"
                  className="flex h-7 w-7 items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-700 hover:border-zinc-400"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={() => setPopupModelOpen((v) => !v)}
                    className="inline-flex h-7 max-w-[160px] items-center gap-1 rounded-full border border-zinc-200 bg-white px-2 text-[10.5px] font-semibold text-zinc-700 hover:bg-zinc-50"
                    title="Đổi mô hình AI"
                  >
                    <Sparkles className="h-3 w-3 shrink-0 text-teal-700" />
                    <span className="truncate">{activeModelLabel}</span>
                    <ChevronDown className="h-3 w-3 shrink-0 text-zinc-400" />
                  </button>
                  <motion.button
                    type="submit"
                    whileTap={{ scale: 0.92 }}
                    disabled={sending || (!input.trim() && !popupFile)}
                    aria-label="Gửi tin nhắn"
                    className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-white transition-colors hover:bg-zinc-800 disabled:bg-zinc-200 disabled:text-zinc-400"
                  >
                    {sending ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <ArrowUp className="h-3.5 w-3.5" />
                    )}
                  </motion.button>
                </div>
              </div>
            </form>
          </div>
        </motion.section>
      )}
    </AnimatePresence>
  );
}
