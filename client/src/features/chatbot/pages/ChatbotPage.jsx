import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ArrowUpRight,
  Award,
  BarChart3,
  BookOpen,
  Calendar,
  Check,
  Clock,
  Copy,
  Database,
  Eye,
  FileText,
  GraduationCap,
  Laptop,
  LayoutGrid,
  Loader2,
  PanelRightClose,
  PanelRightOpen,
  Pencil,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  UploadCloud,
  Users,
  Wand2,
  Zap,
} from 'lucide-react';
import { useAuth } from '../../../app/AuthContext.jsx';
import {
  listKbDocuments,
  uploadKbDocument,
  updateKbDocument,
  deleteKbDocument,
  reindexKbDocument,
  embedMissingKbChunks,
  getKbDocumentContent,
  friendlyError,
} from '../services';
import {
  useKoraChat,
  parseIsoDate,
  formatChatTime as formatTime,
  formatChatDateTime as formatDateTime,
  RETRIEVAL_MODE_LABELS,
} from '../useKoraChat.js';
import {
  Alert,
  Badge,
  Button,
  ConfirmDialog,
  EmptyState,
  Input,
  Modal,
  Skeleton,
  Textarea,
} from '../../../components/ui';
import { AnimatedNumber } from '../../../components/motion';
import AgentReportCard from '../components/AgentReportCard.jsx';
import AgentTraceBar from '../components/AgentTraceBar.jsx';

/* ============================================================================
   Role-Specific Starter Cards & Quick Prompts (RBAC-aligned)
   ============================================================================ */

import { ROLE_STARTERS, ROLE_QUICK_CHIPS, getCapabilitiesForRole } from '../config/rolePresets.js';
import {
  FormattedBotText,
  CopyButton,
  AgentMascot,
  AgentThinkingSteps,
  RevealBotText,
  CitationList,
} from '../components/ChatMessageVisuals.jsx';

const KB_MAX_SIZE_MB = 10;

/* ============================================================================
   Sub-components: Formatter, Animated Mascot, Thinking Steps, Report Card
   ============================================================================ */

export default function ChatbotPage() {
  const { user } = useAuth();
  const role = String(user?.role || 'employee').toLowerCase();
  const canManageKbByRole = role === 'admin' || role === 'hr';
  const myInitial = (user?.fullName || user?.email || 'B').trim().charAt(0).toUpperCase();
  const firstName = (user?.fullName || '').trim().split(/\s+/).slice(-1)[0] || 'bạn';

  const {
    messages,
    historyLoading,
    sending,
    sendQuestion: sendChatQuestion,
    confirmAction: handleActionConfirm,
    cancelAction: handleActionCancel,
  } = useKoraChat({ enabled: true });
  const [input, setInput] = useState('');
  const [showScrollBtn, setShowScrollBtn] = useState(false);
  const [capMenuOpen, setCapMenuOpen] = useState(false);

  const [kbVisible, setKbVisible] = useState(canManageKbByRole);
  const [kbPanelOpen, setKbPanelOpen] = useState(canManageKbByRole);
  const [kbDocs, setKbDocs] = useState([]);
  const [kbSearch, setKbSearch] = useState('');
  const [kbLoading, setKbLoading] = useState(false);
  const [kbTitle, setKbTitle] = useState('');
  const [kbFile, setKbFile] = useState(null);
  const [kbDragging, setKbDragging] = useState(false);
  const [kbUploading, setKbUploading] = useState(false);
  const [kbBusyId, setKbBusyId] = useState(null);
  const [kbError, setKbError] = useState('');
  const [kbNotice, setKbNotice] = useState('');
  const [kbDeleteTarget, setKbDeleteTarget] = useState(null);
  const [kbView, setKbView] = useState(null);
  const [kbEdit, setKbEdit] = useState(null);

  const scrollRef = useRef(null);
  const fileInputRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    setKbVisible(canManageKbByRole);
    setKbPanelOpen(canManageKbByRole);
  }, [canManageKbByRole]);

  const starters = ROLE_STARTERS[role] || ROLE_STARTERS.employee;
  const quickChips = ROLE_QUICK_CHIPS[role] || ROLE_QUICK_CHIPS.employee;
  const capabilities = useMemo(() => getCapabilitiesForRole(role), [role]);

  const triggerCapability = (item) => {
    setCapMenuOpen(false);
    if (item.instant) {
      sendQuestion(item.prompt);
    } else {
      setInput(item.prompt);
      setTimeout(() => inputRef.current?.focus(), 40);
    }
  };

  /* ------------------------------ Lịch sử chat (đồng bộ qua useKoraChat) -- */

  const scrollToBottom = useCallback((behavior = 'smooth') => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior });
  }, []);

  useEffect(() => {
    scrollToBottom('smooth');
  }, [messages, sending, scrollToBottom]);

  const handleScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const dist = el.scrollHeight - el.scrollTop - el.clientHeight;
    setShowScrollBtn(dist > 180);
  };

  /* ------------------------------- Tài liệu KB ---------------------------- */
  const loadKbDocs = useCallback(async () => {
    if (!canManageKbByRole) return;
    setKbLoading(true);
    try {
      const { items } = await listKbDocuments({ page: 1, limit: 50 });
      setKbDocs(items);
      setKbVisible(true);
    } catch (err) {
      if (err?.response?.status === 403) setKbVisible(false);
    } finally {
      setKbLoading(false);
    }
  }, [canManageKbByRole]);

  useEffect(() => {
    loadKbDocs();
  }, [loadKbDocs]);

  const hasProcessing = kbDocs.some((d) => d.status === 'processing');
  useEffect(() => {
    if (!hasProcessing) return undefined;
    const t = setInterval(loadKbDocs, 4000);
    return () => clearInterval(t);
  }, [hasProcessing, loadKbDocs]);

  const kbStats = useMemo(() => {
    const ready = kbDocs.filter((d) => d.status === 'ready');
    const vectorized = ready.filter((d) => d.searchMode === 'embedding').length;
    const totalChunks = ready.reduce((acc, d) => acc + (Number(d.chunksCount) || 0), 0);
    return {
      total: kbDocs.length,
      ready: ready.length,
      vectorized,
      totalChunks,
      pct: ready.length ? Math.round((vectorized / ready.length) * 100) : 0,
    };
  }, [kbDocs]);

  const filteredKbDocs = useMemo(() => {
    const q = kbSearch.trim().toLowerCase();
    if (!q) return kbDocs;
    return kbDocs.filter((d) => (d.title || '').toLowerCase().includes(q));
  }, [kbDocs, kbSearch]);

  function validateAndPickFile(file) {
    setKbError('');
    if (!file) {
      setKbFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!lower.endsWith('.pdf') && !lower.endsWith('.txt')) {
      setKbError('Chỉ hỗ trợ file PDF hoặc TXT.');
      return;
    }
    if (file.size > KB_MAX_SIZE_MB * 1024 * 1024) {
      setKbError(`File vượt quá ${KB_MAX_SIZE_MB} MB, vui lòng chọn file nhỏ hơn.`);
      return;
    }
    setKbFile(file);
  }

  async function handleKbUpload(e) {
    e.preventDefault();
    setKbError('');
    setKbNotice('');
    if (!kbFile) {
      setKbError('Vui lòng chọn file tài liệu (PDF hoặc TXT).');
      return;
    }
    setKbUploading(true);
    try {
      await uploadKbDocument({ title: kbTitle, file: kbFile });
      setKbTitle('');
      setKbFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      setKbNotice('Đã nạp tài liệu vào DB và lập chỉ mục xong.');
      await loadKbDocs();
    } catch (err) {
      setKbError(friendlyError(err, 'Tải tài liệu lên thất bại, vui lòng thử lại.'));
    } finally {
      setKbUploading(false);
    }
  }

  async function handleKbReindex(doc) {
    setKbError('');
    setKbNotice('');
    setKbBusyId(doc.id);
    try {
      const result = await reindexKbDocument(doc.id);
      setKbNotice(
        result?.rebuilt
          ? `Đã lập chỉ mục lại "${doc.title}" (${result.embeddedChunks ?? 0} đoạn Vector).`
          : `Đã bổ sung vector cho "${doc.title}".`,
      );
      await loadKbDocs();
    } catch (err) {
      setKbError(friendlyError(err, 'Lập chỉ mục lại thất bại.'));
    } finally {
      setKbBusyId(null);
    }
  }

  async function handleEmbedMissing() {
    setKbError('');
    setKbNotice('');
    setKbBusyId('embed-missing');
    try {
      const result = await embedMissingKbChunks();
      setKbNotice(
        result?.total
          ? `Đã tạo vector cho ${result.embedded}/${result.total} đoạn.`
          : 'Mọi đoạn trích đã có vector embedding.',
      );
      await loadKbDocs();
    } catch (err) {
      setKbError(friendlyError(err, 'Tạo embedding bổ sung thất bại.'));
    } finally {
      setKbBusyId(null);
    }
  }

  async function handleKbView(doc) {
    setKbView({ doc, loading: true });
    try {
      const result = await getKbDocumentContent(doc.id);
      setKbView({
        doc,
        loading: false,
        content: result?.content ?? '',
        truncated: !!result?.truncated,
        chunksCount: result?.chunksCount ?? doc.chunksCount ?? null,
      });
    } catch (err) {
      setKbView({
        doc,
        loading: false,
        error: friendlyError(err, 'Không tải được nội dung tài liệu.'),
      });
    }
  }

  async function handleKbEditOpen(doc) {
    setKbEdit({ doc, title: doc.title || '', content: '', file: null, loading: true, saving: false, error: '' });
    try {
      const result = await getKbDocumentContent(doc.id);
      setKbEdit((prev) =>
        prev ? { ...prev, loading: false, content: result?.content ?? '' } : null,
      );
    } catch (err) {
      setKbEdit((prev) =>
        prev
          ? { ...prev, loading: false, error: friendlyError(err, 'Không tải được nội dung để chỉnh sửa.') }
          : null,
      );
    }
  }

  async function handleKbEditSave(e) {
    e.preventDefault();
    if (!kbEdit || kbEdit.saving) return;
    setKbEdit((prev) => ({ ...prev, saving: true, error: '' }));
    try {
      await updateKbDocument(kbEdit.doc.id, {
        title: kbEdit.title,
        content: kbEdit.file ? undefined : kbEdit.content,
        file: kbEdit.file || undefined,
      });
      setKbNotice(`Đã cập nhật "${kbEdit.title || kbEdit.doc.title}" vào DB & tạo lại Vector.`);
      setKbEdit(null);
      await loadKbDocs();
    } catch (err) {
      setKbEdit((prev) =>
        prev
          ? { ...prev, saving: false, error: friendlyError(err, 'Cập nhật tài liệu thất bại.') }
          : null,
      );
    }
  }

  async function confirmKbDelete() {
    const doc = kbDeleteTarget;
    setKbDeleteTarget(null);
    if (!doc) return;
    setKbError('');
    setKbNotice('');
    try {
      await deleteKbDocument(doc.id);
      setKbDocs((prev) => prev.filter((d) => d.id !== doc.id));
      setKbNotice('Đã xoá tài liệu khỏi kho tri thức.');
    } catch (err) {
      setKbError(friendlyError(err, 'Xoá tài liệu thất bại.'));
    }
  }

  /* --------------------------------- Gửi hỏi ------------------------------ */
  async function sendQuestion(raw) {
    const question = (raw ?? input).trim();
    if (!question || sending) return;
    setInput('');
    await sendChatQuestion(question);
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendQuestion();
    }
  }

  const kbStatusLabel = { processing: 'Đang xử lý', ready: 'Sẵn sàng', failed: 'Lỗi' };
  const kbStatusTone = { processing: 'amber', ready: 'green', failed: 'red' };

  return (
    <div className="flex h-[calc(100dvh-4rem)] min-h-[620px] flex-col p-3 sm:p-4 lg:p-5">
      <div className="flex min-h-0 flex-1 gap-4">
        {/* ======================== KHUNG AGENT CHÍNH ======================== */}
        <section className="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-2xl border border-zinc-200/90 bg-white shadow-card">
          {/* Header gọn chuẩn Copilot */}
          <header className="flex shrink-0 items-center justify-between gap-3 border-b border-zinc-200/80 bg-[#FAF9F6]/90 px-5 py-3 backdrop-blur-sm">
            <div className="flex min-w-0 items-center gap-3">
              <AgentMascot size="md" mood={sending ? 'thinking' : 'header'} />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="truncate text-[15px] font-bold tracking-[-0.02em] text-zinc-950">
                    Kora AI
                  </h1>
                  <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2 py-0.5 text-[10.5px] font-semibold text-teal-800 ring-1 ring-inset ring-teal-200/80">
                    <span className="h-1.5 w-1.5 rounded-full bg-teal-600" />
                    RAG + Live DB
                  </span>
                  <span className="hidden items-center gap-1 rounded-full bg-zinc-100 px-2 py-0.5 text-[10.5px] font-medium text-zinc-600 sm:inline-flex">
                    <ShieldCheck className="h-3 w-3 text-zinc-500" />
                    Phân quyền RBAC
                  </span>
                </div>
                <p className="mt-0.5 truncate text-xs text-zinc-500">
                  Tra cứu quy chế kèm đoạn trích · Thống kê báo cáo DB tức thì theo quyền của bạn
                </p>
              </div>
            </div>

            {kbVisible && (
              <button
                type="button"
                onClick={() => setKbPanelOpen((v) => !v)}
                className={`inline-flex shrink-0 items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-all ${
                  kbPanelOpen
                    ? 'border-zinc-900 bg-zinc-900 text-white shadow-card'
                    : 'border-zinc-200 bg-white text-zinc-700 hover:border-zinc-300 hover:bg-zinc-50'
                }`}
              >
                {kbPanelOpen ? (
                  <PanelRightClose className="h-3.5 w-3.5" />
                ) : (
                  <PanelRightOpen className="h-3.5 w-3.5" />
                )}
                <span className="hidden sm:inline">Kho tri thức</span>
                <span
                  className={`rounded-md px-1.5 py-0.5 text-[10.5px] tabular-nums ${
                    kbPanelOpen ? 'bg-white/15 text-white' : 'bg-zinc-100 text-zinc-600'
                  }`}
                >
                  {kbDocs.length}
                </span>
              </button>
            )}
          </header>

          {/* Vùng hội thoại chính */}
          <div
            ref={scrollRef}
            onScroll={handleScroll}
            aria-live="polite"
            className="nice-scroll relative flex-1 overflow-y-auto bg-[#F8F8F6] px-4 py-6 sm:px-6"
          >
            <div className="mx-auto flex w-full max-w-3xl flex-col gap-5">
              {historyLoading && (
                <div className="space-y-4" aria-label="Đang tải lịch sử trò chuyện…">
                  <div className="flex gap-3">
                    <Skeleton className="h-9 w-9 shrink-0 rounded-xl" />
                    <Skeleton className="h-16 w-2/3 rounded-2xl" />
                  </div>
                  <div className="flex flex-row-reverse gap-3">
                    <Skeleton className="h-9 w-9 shrink-0 rounded-full" />
                    <Skeleton className="h-12 w-1/2 rounded-2xl" />
                  </div>
                </div>
              )}

              {/* Màn hình chào mừng đẳng cấp khi chưa có tin nhắn */}
              {!historyLoading && messages.length === 0 && (
                <motion.div
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
                  className="my-auto flex flex-col items-center py-8 text-center"
                >
                  <AgentMascot size="xl" mood="welcome" />
                  <h2 className="mt-5 text-2xl font-bold tracking-[-0.025em] text-zinc-950">
                    Chào {firstName}, Kora có thể giúp gì?
                  </h2>
                  <p className="mt-1.5 max-w-md text-sm text-zinc-500">
                    Hỏi quy chế nội bộ, xem thống kê trực tiếp từ cơ sở dữ liệu hoặc nhờ Kora soạn đơn nhanh.
                  </p>

                  <div className="mt-6 grid w-full grid-cols-1 gap-2.5 text-left sm:grid-cols-2 lg:grid-cols-3">
                    {starters.map((s, idx) => {
                      const IconComp = s.icon;
                      return (
                        <motion.button
                          key={s.title}
                          type="button"
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.25, delay: 0.05 + idx * 0.04 }}
                          whileHover={{ y: -2 }}
                          whileTap={{ scale: 0.99 }}
                          onClick={() => sendQuestion(s.prompt)}
                          className="group flex items-start gap-2.5 rounded-xl border border-zinc-200/90 bg-white p-3.5 shadow-card transition-all hover:border-zinc-900/40 hover:shadow-lift"
                        >
                          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-zinc-100 text-zinc-700 transition-colors group-hover:bg-zinc-900 group-hover:text-white">
                            <IconComp className="h-4 w-4" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <span className="text-[10.5px] font-semibold uppercase tracking-wider text-teal-700">
                              {s.tag}
                            </span>
                            <div className="mt-0.5 text-[13.5px] font-semibold text-zinc-950">
                              {s.title}
                            </div>
                            <div className="mt-0.5 truncate text-xs text-zinc-500">
                              “{s.prompt}”
                            </div>
                          </div>
                          <ArrowUpRight className="h-4 w-4 shrink-0 text-zinc-300 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-zinc-900" />
                        </motion.button>
                      );
                    })}
                  </div>
                </motion.div>
              )}

              {/* Luồng tin nhắn */}
              {messages.map((m) =>
                m.role === 'user' ? (
                  <motion.div
                    key={m.id}
                    initial={{ opacity: 0, y: 8, scale: 0.985 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                    className="flex flex-row-reverse gap-3"
                  >
                    <div
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-zinc-900 text-xs font-semibold text-white shadow-card"
                      aria-hidden="true"
                    >
                      {myInitial}
                    </div>
                    <div className="min-w-0 max-w-[84%] sm:max-w-[74%]">
                      <div className="whitespace-pre-wrap break-words rounded-2xl rounded-tr-sm bg-zinc-900 px-4 py-3 text-[14px] leading-relaxed text-white shadow-card">
                        {m.text}
                      </div>
                      <div className="mt-1 text-right text-[11px] font-medium text-zinc-400">
                        {formatTime(m.createdAt)}
                      </div>
                    </div>
                  </motion.div>
                ) : (
                  <motion.div
                    key={m.id}
                    initial={{ opacity: 0, y: 10, scale: 0.985 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
                    className="flex gap-3"
                  >
                    <AgentMascot
                      size="sm"
                      mood={m.typing ? 'thinking' : m.actionState === 'done' || (m.isFresh && !m.error) ? 'celebrate' : 'idle'}
                    />
                    <div className="min-w-0 flex-1 max-w-[90%] sm:max-w-[84%]">
                      <div
                        className={`rounded-2xl rounded-tl-sm px-4 py-3.5 shadow-card transition-shadow duration-200 hover:shadow-lift ${
                          m.error
                            ? 'border border-red-200 bg-[#FEF3F2] text-[#B42318]'
                            : 'border border-zinc-200/90 bg-white text-zinc-800'
                        }`}
                      >
                        {m.typing ? (
                          <AgentThinkingSteps />
                        ) : m.widget ? (
                          <p className="text-[13.5px] font-medium text-zinc-700">
                            Dưới đây là báo cáo thống kê trực tiếp từ cơ sở dữ liệu theo đúng phạm vi phân quyền của bạn:
                          </p>
                        ) : (
                          <RevealBotText text={m.text} isFresh={m.isFresh} />
                        )}
                        {!m.typing && <CitationList sources={m.sources} />}
                      </div>

                      {!m.typing && m.widget && <AgentReportCard widget={m.widget} />}

                      {/* Thẻ hành động 2 bước */}
                      {!m.typing && m.action && (
                        <motion.div
                          initial={{ opacity: 0, y: 6 }}
                          animate={{ opacity: 1, y: 0 }}
                          className="mt-2.5 rounded-2xl border border-zinc-200 bg-white p-4 shadow-lift"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-zinc-950">
                              {m.action.title}
                            </span>
                            {m.actionState === 'done' && (
                              <motion.span
                                initial={{ scale: 0.6, opacity: 0 }}
                                animate={{ scale: 1, opacity: 1 }}
                                transition={{ type: 'spring', stiffness: 480, damping: 20 }}
                              >
                                <Badge tone="green">Đã thực hiện</Badge>
                              </motion.span>
                            )}
                            {m.actionState === 'cancelled' && <Badge tone="slate">Đã huỷ</Badge>}
                            {m.actionState === 'history' && <Badge tone="slate">Từ lịch sử</Badge>}
                          </div>
                          {m.action.summary && (
                            <p className="mt-1 text-sm text-zinc-600">{m.action.summary}</p>
                          )}
                          {Array.isArray(m.action.details) && m.action.details.length > 0 && (
                            <dl className="mt-3 space-y-1.5 rounded-xl bg-zinc-50 p-3">
                              {m.action.details.map((d, di) => (
                                <div key={di} className="flex gap-2 text-xs">
                                  <dt className="w-28 shrink-0 text-zinc-500">{d.label}</dt>
                                  <dd className="min-w-0 font-semibold text-zinc-900">{d.value}</dd>
                                </div>
                              ))}
                            </dl>
                          )}
                          {m.actionError && (
                            <Alert tone="error" className="mt-3">
                              {m.actionError}
                            </Alert>
                          )}
                          {(m.actionState === 'pending' || m.actionState === 'executing') && (
                            <div className="mt-3 flex flex-wrap gap-2">
                              <Button
                                type="button"
                                variant="primary"
                                loading={m.actionState === 'executing'}
                                onClick={() => handleActionConfirm(m)}
                              >
                                Xác nhận thực hiện
                              </Button>
                              <Button
                                type="button"
                                variant="secondary"
                                disabled={m.actionState === 'executing'}
                                onClick={() => handleActionCancel(m.id)}
                              >
                                Huỷ
                              </Button>
                            </div>
                          )}
                        </motion.div>
                      )}

                      {!m.typing && m.agentMeta && (
                        <AgentTraceBar
                          meta={m.agentMeta}
                          showFollowUps={m.id === messages[messages.length - 1]?.id}
                          onFollowUp={(prompt) => sendQuestion(prompt)}
                          disabled={sending}
                        />
                      )}

                      {!m.typing && (
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] font-medium text-zinc-400">
                          <span>{formatTime(m.createdAt)}</span>
                          {m.elapsedSec && (
                            <span className="rounded bg-zinc-200/70 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-zinc-600">
                              {m.elapsedSec}s
                            </span>
                          )}
                          {!m.error && m.mode === 'action' && (
                            <Badge tone="violet">Chờ xác nhận</Badge>
                          )}
                          {!m.error && m.mode === 'live_data' && (
                            <Badge tone="teal" dot>
                              Live DB
                            </Badge>
                          )}
                          {!m.error &&
                            m.mode !== 'live_data' &&
                            m.retrievalMode &&
                            RETRIEVAL_MODE_LABELS[m.retrievalMode] && (
                              <span className="text-zinc-500">
                                · {RETRIEVAL_MODE_LABELS[m.retrievalMode]}
                              </span>
                            )}
                          {!m.error && m.text && <CopyButton text={m.text} />}
                        </div>
                      )}
                    </div>
                  </motion.div>
                ),
              )}
            </div>

            {/* Nút nổi cuộn xuống cuối */}
            <AnimatePresence>
              {showScrollBtn && (
                <motion.button
                  type="button"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: 10 }}
                  onClick={() => scrollToBottom('smooth')}
                  className="sticky bottom-3 left-1/2 -translate-x-1/2 inline-flex items-center gap-1.5 rounded-full border border-zinc-200 bg-white/95 px-3 py-1.5 text-xs font-semibold text-zinc-700 shadow-lift backdrop-blur-sm hover:bg-zinc-900 hover:text-white"
                >
                  <ArrowDown className="h-3.5 w-3.5" />
                  Tin nhắn mới nhất
                </motion.button>
              )}
            </AnimatePresence>
          </div>

          {/* Floating Composer Bar (chuẩn Claude / Linear / Perplexity) */}
          <div className="relative shrink-0 border-t border-zinc-200/80 bg-white px-4 py-3 sm:px-6">
            <div className="mx-auto w-full max-w-3xl">
              {/* Popover danh mục Năng lực theo role */}
              <AnimatePresence>
                {capMenuOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 10, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 8, scale: 0.98 }}
                    transition={{ duration: 0.16, ease: 'easeOut' }}
                    className="mb-2.5 overflow-hidden rounded-2xl border border-zinc-200/90 bg-white shadow-lift"
                  >
                    <div className="flex items-center justify-between border-b border-zinc-100 bg-[#FAF9F6] px-4 py-2.5">
                      <div className="flex items-center gap-2">
                        <Sparkles className="h-3.5 w-3.5 text-teal-700" />
                        <span className="text-xs font-semibold text-zinc-950">
                          Năng lực Kora AI ({capabilities.analytics.length + capabilities.actions.length} kỹ năng)
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => setCapMenuOpen(false)}
                        className="text-xs font-medium text-zinc-400 hover:text-zinc-900"
                      >
                        Đóng
                      </button>
                    </div>
                    <div className="nice-scroll grid max-h-[260px] grid-cols-1 gap-3 overflow-y-auto p-3.5 sm:grid-cols-2">
                      <div>
                        <p className="mb-1.5 px-1 text-[10.5px] font-semibold uppercase tracking-wider text-zinc-400">
                          Tra cứu & Phân tích DB
                        </p>
                        <div className="space-y-1">
                          {capabilities.analytics.map((item) => (
                            <button
                              key={item.label}
                              type="button"
                              disabled={sending}
                              onClick={() => triggerCapability(item)}
                              className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-100 hover:text-zinc-950"
                            >
                              <span className="truncate">{item.label}</span>
                              <span className="shrink-0 text-[10px] text-teal-700">
                                {item.instant ? 'Chạy' : 'Điền'}
                              </span>
                            </button>
                          ))}
                        </div>
                      </div>
                      <div>
                        <p className="mb-1.5 px-1 text-[10.5px] font-semibold uppercase tracking-wider text-zinc-400">
                          Thực thi 2 bước (Có xác nhận)
                        </p>
                        <div className="space-y-1">
                          {capabilities.actions.map((item) => (
                            <button
                              key={item.label}
                              type="button"
                              disabled={sending}
                              onClick={() => triggerCapability(item)}
                              className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-zinc-700 transition-colors hover:bg-teal-50/70 hover:text-teal-900"
                            >
                              <span className="truncate">{item.label}</span>
                              <span className="shrink-0 text-[10px] text-zinc-400">
                                {item.instant ? 'Mở thẻ' : 'Mẫu'}
                              </span>
                            </button>
                          ))}
                        </div>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Chỉ hiện thanh chip gợi ý khi chưa có tin nhắn để khung chat gọn gàng */}
              {messages.length === 0 && (
                <div className="mb-2.5 flex items-center gap-1.5 overflow-x-auto pb-0.5">
                  <button
                    type="button"
                    onClick={() => setCapMenuOpen((v) => !v)}
                    className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-semibold transition-colors ${
                      capMenuOpen
                        ? 'border-zinc-900 bg-zinc-900 text-white'
                        : 'border-teal-200 bg-teal-50/80 text-teal-800 hover:bg-teal-100'
                    }`}
                  >
                    <LayoutGrid className="h-3 w-3" />
                    Năng lực ({capabilities.analytics.length + capabilities.actions.length})
                  </button>
                  {quickChips.map((chip) => (
                    <button
                      key={chip}
                      type="button"
                      disabled={sending}
                      onClick={() => sendQuestion(chip)}
                      className="shrink-0 rounded-full border border-zinc-200/90 bg-zinc-50 px-3 py-1 text-xs font-medium text-zinc-700 transition-all hover:border-zinc-900 hover:bg-zinc-900 hover:text-white disabled:opacity-50"
                    >
                      {chip}
                    </button>
                  ))}
                </div>
              )}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  sendQuestion();
                }}
                className="flex items-end gap-2 rounded-2xl border border-zinc-200/90 bg-[#FAF9F6] p-2 shadow-card transition-all focus-within:border-zinc-900 focus-within:bg-white focus-within:ring-4 focus-within:ring-zinc-900/10"
              >
                <label className="sr-only" htmlFor="cb-question">
                  Nhập câu hỏi cho Kora AI
                </label>
                <textarea
                  id="cb-question"
                  ref={inputRef}
                  rows={1}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  disabled={sending}
                  placeholder="Nhắn cho Kora AI... (chấm công, rủi ro nghỉ việc, hợp đồng, xin giấy xác nhận, quy chế)"
                  className="max-h-[120px] min-h-[40px] flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-zinc-950 placeholder:text-zinc-400 focus:outline-none disabled:opacity-60"
                />
                <motion.button
                  type="submit"
                  whileTap={{ scale: 0.92 }}
                  disabled={sending || !input.trim()}
                  aria-label="Gửi câu hỏi"
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-zinc-900 text-white shadow-card transition-colors hover:bg-zinc-800 disabled:cursor-not-allowed disabled:bg-zinc-200 disabled:text-zinc-400"
                >
                  {sending ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <ArrowUp className="h-4 w-4" />
                  )}
                </motion.button>
              </form>
            </div>
          </div>
        </section>

        {/* ======================== PANEL KHO TRI THỨC (HR/ADMIN) ======================== */}
        <AnimatePresence initial={false}>
          {kbVisible && kbPanelOpen && (
            <motion.aside
              key="kb-panel"
              initial={{ opacity: 0, x: 24 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 24 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              aria-label="Quản lý kho tri thức RAG"
              className="hidden w-[360px] shrink-0 flex-col overflow-hidden rounded-2xl border border-zinc-200/90 bg-white shadow-card xl:flex"
            >
              <div className="border-b border-zinc-100 bg-[#FAF9F6] px-4 py-3.5">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Database className="h-4 w-4 text-teal-700" />
                    <h2 className="text-sm font-bold text-zinc-950">Kho tri thức RAG (DB)</h2>
                  </div>
                  <span className="rounded-full bg-zinc-900 px-2 py-0.5 text-[10.5px] font-semibold tabular-nums text-white">
                    {kbStats.pct}% Vector
                  </span>
                </div>
                <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-zinc-200/80">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${kbStats.pct}%` }}
                    transition={{ duration: 0.5 }}
                    className="h-full rounded-full bg-teal-700"
                  />
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-zinc-500">
                  <span>
                    <strong className="text-zinc-900">{kbStats.totalChunks}</strong> đoạn trích trong DB
                  </span>
                  <button
                    type="button"
                    onClick={handleEmbedMissing}
                    disabled={kbBusyId !== null}
                    className="font-semibold text-teal-700 hover:underline disabled:text-zinc-400"
                  >
                    {kbBusyId === 'embed-missing' ? 'Đang tạo…' : 'Bổ sung Vector'}
                  </button>
                </div>
              </div>

              <div className="nice-scroll flex-1 space-y-4 overflow-y-auto p-4">
                {kbError && <Alert tone="error">{kbError}</Alert>}
                {kbNotice && <Alert tone="success">{kbNotice}</Alert>}

                {/* Upload kéo-thả */}
                <form onSubmit={handleKbUpload} className="space-y-2.5">
                  <Input
                    id="kb-title"
                    type="text"
                    placeholder="Tên tài liệu (VD: Quy chế 2026)"
                    value={kbTitle}
                    onChange={(e) => setKbTitle(e.target.value)}
                  />
                  <div>
                    <input
                      id="kb-file"
                      ref={fileInputRef}
                      type="file"
                      accept=".pdf,.txt,application/pdf,text/plain"
                      className="sr-only"
                      onChange={(e) => validateAndPickFile(e.target.files?.[0] || null)}
                    />
                    <label
                      htmlFor="kb-file"
                      onDragOver={(e) => {
                        e.preventDefault();
                        setKbDragging(true);
                      }}
                      onDragLeave={() => setKbDragging(false)}
                      onDrop={(e) => {
                        e.preventDefault();
                        setKbDragging(false);
                        validateAndPickFile(e.dataTransfer.files?.[0] || null);
                      }}
                      className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-3 py-3.5 text-center transition-colors ${
                        kbDragging
                          ? 'border-teal-600 bg-teal-50/50'
                          : 'border-zinc-200 bg-zinc-50/60 hover:border-zinc-400'
                      }`}
                    >
                      <UploadCloud className="h-5 w-5 text-teal-700" />
                      <span className="mt-1 text-xs font-medium text-zinc-700">
                        {kbFile ? kbFile.name : 'Kéo thả hoặc chọn file PDF / TXT'}
                      </span>
                      <span className="text-[10.5px] text-zinc-400">
                        {kbFile
                          ? `${(kbFile.size / 1024).toFixed(0)} KB`
                          : `Tối đa ${KB_MAX_SIZE_MB} MB`}
                      </span>
                    </label>
                  </div>
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    className="w-full"
                    loading={kbUploading}
                    disabled={!kbFile}
                  >
                    {kbUploading ? 'Đang lập chỉ mục…' : 'Nạp tài liệu vào DB'}
                  </Button>
                </form>

                {/* Danh sách tài liệu */}
                <div className="border-t border-zinc-100 pt-3">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
                      Tài liệu (<AnimatedNumber value={kbDocs.length} />)
                    </span>
                    {kbDocs.length > 2 && (
                      <div className="relative w-36">
                        <Search className="pointer-events-none absolute left-2 top-1/2 h-3 w-3 -translate-y-1/2 text-zinc-400" />
                        <input
                          type="text"
                          value={kbSearch}
                          onChange={(e) => setKbSearch(e.target.value)}
                          placeholder="Lọc..."
                          className="w-full rounded-lg border border-zinc-200 bg-white py-1 pl-6 pr-2 text-[11px] focus:border-zinc-900 focus:outline-none"
                        />
                      </div>
                    )}
                  </div>

                  {kbLoading && kbDocs.length === 0 && (
                    <div className="space-y-2">
                      <Skeleton className="h-14 w-full" />
                      <Skeleton className="h-14 w-full" />
                    </div>
                  )}

                  {!kbLoading && filteredKbDocs.length === 0 && (
                    <EmptyState
                      icon={<FileText className="h-6 w-6 text-zinc-400" />}
                      title="Chưa có tài liệu"
                      description="Tải quy chế nội bộ lên để kích hoạt RAG."
                    />
                  )}

                  <div className="divide-y divide-zinc-100">
                    {filteredKbDocs.map((doc) => {
                      const created = doc.createdAt || doc.created_at;
                      const isVector = doc.searchMode === 'embedding';
                      return (
                        <div key={doc.id} className="flex items-start gap-2.5 py-3">
                          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-700">
                            <FileText className="h-4 w-4" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="text-[13px] font-semibold text-zinc-950 [overflow-wrap:anywhere]">
                              {doc.title || 'Tài liệu không tên'}
                            </div>
                            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-500">
                              <Badge tone={kbStatusTone[doc.status] || 'amber'} dot>
                                {kbStatusLabel[doc.status] || 'Đang xử lý'}
                              </Badge>
                              {doc.status === 'ready' && (
                                <Badge tone={isVector ? 'teal' : 'slate'}>
                                  {isVector ? 'Vector' : 'BM25'}
                                </Badge>
                              )}
                              {doc.chunksCount != null && (
                                <span className="tabular-nums">{doc.chunksCount} đoạn</span>
                              )}
                            </div>
                            {created && (
                              <div className="mt-0.5 text-[10.5px] text-zinc-400">
                                Lưu DB · {formatDateTime(doc.updatedAt || created)}
                              </div>
                            )}
                            <div className="mt-1.5 flex flex-wrap items-center gap-3">
                              <button
                                type="button"
                                className="inline-flex items-center gap-1 text-[11.5px] font-medium text-zinc-700 hover:text-zinc-950 disabled:text-zinc-400"
                                onClick={() => handleKbView(doc)}
                                disabled={kbView?.loading}
                              >
                                <Eye className="h-3 w-3" />
                                Xem
                              </button>
                              <button
                                type="button"
                                className="inline-flex items-center gap-1 text-[11.5px] font-semibold text-teal-700 hover:text-teal-900 disabled:text-zinc-400"
                                onClick={() => handleKbEditOpen(doc)}
                                disabled={kbBusyId !== null}
                              >
                                <Pencil className="h-3 w-3" />
                                Sửa
                              </button>
                              {doc.status === 'ready' && (
                                <button
                                  type="button"
                                  className="inline-flex items-center gap-1 text-[11.5px] font-medium text-zinc-500 hover:text-zinc-900 disabled:text-zinc-400"
                                  onClick={() => handleKbReindex(doc)}
                                  disabled={kbBusyId !== null}
                                >
                                  <RefreshCw
                                    className={`h-3 w-3 ${kbBusyId === doc.id ? 'animate-spin' : ''}`}
                                  />
                                  Index
                                </button>
                              )}
                            </div>
                          </div>
                          <button
                            type="button"
                            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-zinc-400 transition-colors hover:bg-red-50 hover:text-red-600"
                            onClick={() => setKbDeleteTarget(doc)}
                            aria-label={`Xoá tài liệu ${doc.title || ''}`}
                            title="Xoá tài liệu"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            </motion.aside>
          )}
        </AnimatePresence>
      </div>

      {/* Modals */}
      <ConfirmDialog
        open={!!kbDeleteTarget}
        title="Xoá tài liệu"
        description={
          kbDeleteTarget
            ? `Xoá tài liệu "${kbDeleteTarget.title}"? Kora AI sẽ không còn dùng tài liệu này.`
            : ''
        }
        confirmLabel="Xoá tài liệu"
        danger
        onConfirm={confirmKbDelete}
        onCancel={() => setKbDeleteTarget(null)}
      />

      <Modal
        open={kbView !== null}
        title={kbView?.doc?.title || 'Xem tài liệu'}
        subtitle={
          kbView?.doc
            ? `Cập nhật ${formatDateTime(kbView.doc.updatedAt || kbView.doc.createdAt || kbView.doc.created_at)}${
                kbView?.chunksCount != null ? ` · ${kbView.chunksCount} đoạn trích` : ''
              }`
            : undefined
        }
        onClose={() => setKbView(null)}
        width="max-w-2xl"
      >
        {kbView?.loading && (
          <div className="space-y-2.5">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-11/12" />
            <Skeleton className="h-4 w-4/5" />
          </div>
        )}
        {kbView?.error && <Alert tone="error">{kbView.error}</Alert>}
        {!kbView?.loading && !kbView?.error && (
          <>
            {kbView?.content ? (
              <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed text-zinc-800">
                {kbView.content}
              </pre>
            ) : (
              <p className="text-sm text-zinc-500">Tài liệu này chưa có nội dung.</p>
            )}
            {kbView?.truncated && (
              <p className="mt-4 text-xs text-amber-700">
                Chỉ hiển thị 200.000 ký tự đầu.
              </p>
            )}
          </>
        )}
      </Modal>

      <Modal
        open={kbEdit !== null}
        title="Sửa & Cập nhật tài liệu trong DB"
        subtitle="Lưu trực tiếp vào DB và tự động tạo lại vector RAG ngay lập tức."
        onClose={() => !kbEdit?.saving && setKbEdit(null)}
        width="max-w-2xl"
      >
        {kbEdit?.loading ? (
          <div className="space-y-3">
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-48 w-full" />
          </div>
        ) : (
          <form onSubmit={handleKbEditSave} className="space-y-4">
            {kbEdit?.error && <Alert tone="error">{kbEdit.error}</Alert>}
            <div>
              <label className="ui-label" htmlFor="kb-edit-title">
                Tên tài liệu
              </label>
              <Input
                id="kb-edit-title"
                type="text"
                value={kbEdit?.title || ''}
                onChange={(e) => setKbEdit((prev) => ({ ...prev, title: e.target.value }))}
                required
              />
            </div>
            <div>
              <label className="ui-label" htmlFor="kb-edit-content">
                Nội dung quy chế (sửa trực tiếp)
              </label>
              <Textarea
                id="kb-edit-content"
                rows={12}
                value={kbEdit?.content || ''}
                onChange={(e) => setKbEdit((prev) => ({ ...prev, content: e.target.value }))}
                disabled={Boolean(kbEdit?.file)}
                placeholder="Nhập hoặc chỉnh sửa nội dung quy chế tại đây..."
              />
            </div>
            <div className="rounded-xl border border-dashed border-zinc-200 bg-zinc-50/70 p-3">
              <label className="ui-label mb-1" htmlFor="kb-edit-file">
                Hoặc tải file phiên bản mới thay thế (PDF / TXT)
              </label>
              <input
                id="kb-edit-file"
                type="file"
                accept=".pdf,.txt,application/pdf,text/plain"
                className="text-xs text-zinc-600"
                onChange={(e) =>
                  setKbEdit((prev) => ({ ...prev, file: e.target.files?.[0] || null }))
                }
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="secondary"
                disabled={kbEdit?.saving}
                onClick={() => setKbEdit(null)}
              >
                Huỷ
              </Button>
              <Button type="submit" variant="primary" loading={kbEdit?.saving}>
                {kbEdit?.saving ? 'Đang lưu & tạo Vector…' : 'Lưu vào DB & Cập nhật AI'}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
