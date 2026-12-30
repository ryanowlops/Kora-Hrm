import { useCallback, useEffect, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useAuth } from '../../app/AuthContext.jsx';
import { askChatbot, executeChatAction, friendlyError, getChatHistory, getChatModels } from './services';

export const ROLE_QUICK_CHIPS = {
  employee: [
    'Chấm công vào giúp tôi',
    'Tôi còn bao nhiêu ngày phép?',
    'Điểm thưởng & BXH',
    'Khóa học của tôi',
    'Tài sản tôi đang giữ',
  ],
  manager: [
    'Thống kê cho tôi tất cả nhân viên',
    'Phân tích rủi ro nghỉ việc',
    'Hợp đồng sắp hết hạn',
    'Báo cáo chấm công hôm nay',
    'Duyệt đơn đang chờ của team tôi',
  ],
  hr: [
    'Thống kê cho tôi tất cả nhân viên',
    'Phân tích rủi ro nghỉ việc',
    'Hợp đồng sắp hết hạn',
    'Thống kê tuyển dụng',
    'Tạo báo cáo điều hành tháng này',
  ],
  admin: [
    'Thống kê cho tôi tất cả nhân viên',
    'Phân tích rủi ro nghỉ việc',
    'Hợp đồng sắp hết hạn',
    'Thống kê tuyển dụng',
    'Tạo báo cáo điều hành tháng này',
  ],
};

export const RETRIEVAL_MODE_LABELS = {
  hybrid_rerank: 'RAG Hybrid + Rerank',
  hybrid: 'RAG Hybrid (Vector + BM25)',
  embedding: 'RAG Vector',
  keyword: 'RAG BM25',
};

export function normalizeSource(s, idx) {
  return {
    key: `${s?.document_id ?? s?.title ?? 'src'}-${s?.page_no ?? s?.page ?? idx}-${idx}`,
    title: s?.document_title || s?.title || s?.document || 'Tài liệu nội bộ',
    page: s?.page_no ?? s?.page ?? null,
    excerpt: s?.excerpt || s?.chunk_text || s?.text || '',
    score: typeof s?.score === 'number' ? s.score : null,
  };
}

export function parseIsoDate(iso) {
  if (!iso) return null;
  const str = String(iso);
  const normalized =
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}/.test(str) &&
    !str.endsWith('Z') &&
    !/[+-]\d{2}:\d{2}$/.test(str)
      ? `${str}Z`
      : str;
  const d = new Date(normalized);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatChatTime(iso) {
  const d = parseIsoDate(iso);
  if (!d) return '';
  const time = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
  const today = new Date();
  const sameDay =
    d.getDate() === today.getDate() &&
    d.getMonth() === today.getMonth() &&
    d.getFullYear() === today.getFullYear();
  return sameDay
    ? time
    : `${d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' })} · ${time}`;
}

export function formatChatDateTime(iso) {
  const d = parseIsoDate(iso);
  return d
    ? d.toLocaleString('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : '';
}

/* ---------------- Provenance / expiry / retry (tương thích khi thiếu) -- */

/**
 * Provenance có thể nằm ở m.provenance, m.agentMeta.provenance hoặc
 * m.agent_meta.provenance tuỳ backend trả trực tiếp hay qua agent_meta.
 * Thiếu hẳn -> null (UI không render footer, không lỗi).
 */
export function getMessageProvenance(m) {
  const prov =
    m?.provenance || m?.agentMeta?.provenance || m?.agent_meta?.provenance || null;
  if (!prov) return null;
  if (typeof prov === 'string') return prov.trim() ? { source: prov.trim() } : null;
  return typeof prov === 'object' ? prov : null;
}

/**
 * Backend có thể đã chèn footer provenance dạng text vào cuối answer
 * ("\n\n---\n_Nguồn: … · Phạm vi: … · Thời điểm: …_"). Khi UI render footer
 * có cấu trúc từ provenance thì cắt đoạn text đó để không hiện trùng 2 lần.
 * Chỉ cắt khi có provenance VÀ đuôi khớp mẫu footer — không đụng nội dung khác.
 */
export function stripProvenanceFooter(text, provenance) {
  const full = String(text || '');
  if (!provenance) return full;
  const match = full.match(/\n\s*-{3,}\s*\n_?Nguồn:[\s\S]*$/);
  if (!match) return full;
  const tail = match[0];
  if (!tail.includes('Phạm vi:') && !tail.includes('Thời điểm:')) return full;
  return full.slice(0, match.index).trimEnd();
}

/** Thời hạn của thẻ xác nhận: action.expires_at | action.expiresAt (nếu có). */
export function getActionExpiry(action) {
  const raw = action?.expires_at || action?.expiresAt || null;
  return raw ? parseIsoDate(raw) : null;
}

export function isActionExpired(action, nowMs = Date.now()) {
  const expiry = getActionExpiry(action);
  return Boolean(expiry && expiry.getTime() <= nowMs);
}

/**
 * Câu hỏi gốc để "Thử lại": ưu tiên retryQuestion lưu lúc gửi lỗi (đúng
 * nguyên văn, kể cả khi có tệp đính kèm). Fallback: tin nhắn user ngay
 * trước đó, trừ khi đó là bản hiển thị "[Đính kèm: …]" (không còn tệp gốc
 * để gửi lại đúng, thà không cho retry còn hơn gửi thiếu).
 */
export function resolveRetryQuestion(messages, index, msg) {
  if (msg?.retryQuestion) return msg.retryQuestion;
  for (let i = index - 1; i >= 0; i -= 1) {
    const prev = messages[i];
    if (prev?.role !== 'user') continue;
    const text = String(prev.text || '').trim();
    if (!text || text.startsWith('[Đính kèm:')) return '';
    return text;
  }
  return '';
}

function flattenHistory(items) {
  const pairs = [...(Array.isArray(items) ? items : [])].sort(
    (a, b) =>
      new Date(a.createdAt || a.created_at || 0) -
      new Date(b.createdAt || b.created_at || 0),
  );
  const flat = [];
  pairs.forEach((log, i) => {
    const stamp = log.createdAt || log.created_at;
    flat.push({
      id: `h-${log.id ?? i}-q`,
      role: 'user',
      text: log.question || '',
      createdAt: stamp,
    });
    const agentMeta = log.agent_meta || log.agentMeta || null;
    const provenance = getMessageProvenance({
      provenance: log.provenance,
      agentMeta,
    });
    flat.push({
      id: `h-${log.id ?? i}-a`,
      role: 'bot',
      text: stripProvenanceFooter(log.answer || '', provenance),
      sources: Array.isArray(log.sources) ? log.sources.map(normalizeSource) : [],
      mode: log.mode || null,
      action: log.action || null,
      widget: log.widget || null,
      agentMeta,
      provenance,
      actionState: log.action ? 'history' : undefined,
      createdAt: stamp,
    });
  });
  return flat;
}

// Trạng thái đang gửi & model đang chọn dùng chung để popup & trang /chatbot đồng bộ tức thì.
const MODEL_STORAGE_KEY = 'kora_chat_model';
const EFFORT_STORAGE_KEY = 'kora_chat_effort';
const sendingUsers = new Set();
const listeners = new Set();
const modelListeners = new Set();
const effortListeners = new Set();
let sharedModel = (() => {
  try {
    return localStorage.getItem(MODEL_STORAGE_KEY) || 'auto';
  } catch {
    return 'auto';
  }
})();
let sharedEffort = (() => {
  try {
    return localStorage.getItem(EFFORT_STORAGE_KEY) || 'medium';
  } catch {
    return 'medium';
  }
})();

function notifySending() {
  listeners.forEach((fn) => fn());
}

function setUserSending(key, active) {
  if (active) sendingUsers.add(key);
  else sendingUsers.delete(key);
  notifySending();
}

function setSharedModel(nextModel) {
  const val = String(nextModel || 'auto').trim() || 'auto';
  sharedModel = val;
  try {
    localStorage.setItem(MODEL_STORAGE_KEY, val);
  } catch {
    // ignore storage errors
  }
  modelListeners.forEach((fn) => fn(val));
}

function setSharedEffort(nextEffort) {
  const val = ['low', 'medium', 'high'].includes(nextEffort) ? nextEffort : 'medium';
  sharedEffort = val;
  try {
    localStorage.setItem(EFFORT_STORAGE_KEY, val);
  } catch {
    // ignore storage errors
  }
  effortListeners.forEach((fn) => fn(val));
}

export function useKoraChat({ enabled = true } = {}) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const userKey = user?.id ?? user?.email ?? 'anon';
  const queryKey = ['kora-chat', 'history', userKey];

  const [sending, setSending] = useState(() => sendingUsers.has(userKey));
  const [selectedModel, setSelectedModelState] = useState(() => sharedModel);
  const [selectedEffort, setSelectedEffortState] = useState(() => sharedEffort);

  useEffect(() => {
    const sync = () => setSending(sendingUsers.has(userKey));
    sync();
    listeners.add(sync);
    return () => listeners.delete(sync);
  }, [userKey]);

  useEffect(() => {
    const syncModel = (val) => setSelectedModelState(val);
    setSelectedModelState(sharedModel);
    modelListeners.add(syncModel);
    return () => modelListeners.delete(syncModel);
  }, []);

  useEffect(() => {
    const syncEffort = (val) => setSelectedEffortState(val);
    setSelectedEffortState(sharedEffort);
    effortListeners.add(syncEffort);
    return () => effortListeners.delete(syncEffort);
  }, []);

  const setSelectedModel = useCallback((nextModel) => {
    setSharedModel(nextModel);
  }, []);

  const setSelectedEffort = useCallback((nextEffort) => {
    setSharedEffort(nextEffort);
  }, []);

  const { data: modelsInfo } = useQuery({
    queryKey: ['kora-chat', 'models'],
    enabled: Boolean(enabled && user),
    staleTime: 5 * 60_000,
    refetchOnWindowFocus: false,
    queryFn: async () => {
      try {
        return await getChatModels();
      } catch {
        return { defaultModel: 'auto', configuredModel: '', provider: '', aiAvailable: false, defaultEffort: 'medium', efforts: [], models: [] };
      }
    },
  });

  const models = Array.isArray(modelsInfo?.models) ? modelsInfo.models : [];
  const efforts = Array.isArray(modelsInfo?.efforts) && modelsInfo.efforts.length > 0
    ? modelsInfo.efforts
    : [
        { id: 'low', label: 'Thấp' },
        { id: 'medium', label: 'Vừa' },
        { id: 'high', label: 'Cao' },
      ];
  const configuredModel = modelsInfo?.configuredModel || '';

  const {
    data: messages = [],
    isLoading: historyLoading,
    refetch: refreshHistory,
  } = useQuery({
    queryKey,
    enabled: Boolean(enabled && user),
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    queryFn: async () => {
      try {
        const { items } = await getChatHistory({ page: 1, limit: 30 });
        return flattenHistory(items);
      } catch {
        return [];
      }
    },
  });

  const updateMessages = useCallback(
    (updater) => {
      queryClient.setQueryData(queryKey, (prev) => {
        const list = Array.isArray(prev) ? prev : [];
        return typeof updater === 'function' ? updater(list) : updater;
      });
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [queryClient, userKey],
  );

  // Chạy 1 lượt hỏi vào đúng bong bóng typingId (dùng chung cho gửi mới + Thử lại).
  // Caller phải giữ cờ sendingUsers trước khi gọi để chống gửi trùng.
  const runAsk = useCallback(
    async (typingId, question, file) => {
      const startedAt = performance.now();
      try {
        const { answer, sources, mode, retrievalMode, action, widget, agentMeta, modelUsed, provenance } =
          await askChatbot(question, { model: sharedModel, effort: sharedEffort, file, clientMessageId: typingId });
        const elapsedSec = ((performance.now() - startedAt) / 1000).toFixed(1);
        const prov = getMessageProvenance({ provenance, agentMeta });
        updateMessages((prev) =>
          prev.map((m) =>
            m.id === typingId
              ? {
                  ...m,
                  typing: false,
                  error: false,
                  retryQuestion: undefined,
                  retryFile: undefined,
                  text:
                    stripProvenanceFooter(answer || '', prov) ||
                    'Kora chưa nhận được nội dung, vui lòng thử lại.',
                  sources: sources.map(normalizeSource),
                  mode: mode || null,
                  retrievalMode: retrievalMode || null,
                  action: action || null,
                  widget: widget || null,
                  agentMeta: agentMeta || null,
                  provenance: prov,
                  modelUsed: modelUsed || agentMeta?.modelUsed || null,
                  actionState: action ? 'pending' : undefined,
                  actionError: '',
                  elapsedSec,
                  isFresh: true,
                }
              : m,
          ),
        );
        return true;
      } catch (err) {
        updateMessages((prev) =>
          prev.map((m) =>
            m.id === typingId
              ? {
                  ...m,
                  typing: false,
                  error: true,
                  // Giữ đúng câu hỏi (+ tệp) gốc để nút Thử lại gửi lại nguyên văn.
                  retryQuestion: question,
                  retryFile: file || undefined,
                  text: friendlyError(err, 'Không gửi được câu hỏi, vui lòng thử lại.'),
                }
              : m,
          ),
        );
        return false;
      } finally {
        setUserSending(userKey, false);
      }
    },
    [updateMessages, userKey],
  );

  const sendQuestion = useCallback(
    async (questionRaw, { file } = {}) => {
      const rawText = String(questionRaw || '').trim();
      const question = rawText || (file ? 'Tóm tắt và phân tích nội dung chính của tài liệu đính kèm.' : '');
      if (!question || sendingUsers.has(userKey)) return false;

      const stamp = new Date().toISOString();
      const displayQuestion = file ? `[Đính kèm: ${file.name}]\n${question}` : question;
      const userMsg = { id: `u-${Date.now()}`, role: 'user', text: displayQuestion, createdAt: stamp };
      const typingId = `t-${Date.now()}`;

      // Đặt cờ TRƯỚC mọi await: bấm gửi/Thử lại lần 2 trong lúc đang chạy bị chặn ngay.
      setUserSending(userKey, true);
      updateMessages((prev) => [
        ...prev,
        userMsg,
        { id: typingId, role: 'bot', typing: true, createdAt: stamp },
      ]);
      return runAsk(typingId, question, file);
    },
    [runAsk, updateMessages, userKey],
  );

  /**
   * Thử lại 1 tin nhắn lỗi: gửi lại ĐÚNG câu hỏi gốc (kèm tệp nếu có) vào
   * chính bong bóng lỗi đó — không thêm tin nhắn user trùng. Đang có lượt
   * gửi khác chạy thì bỏ qua (chống gửi trùng khi bấm liên tục).
   */
  const retryMessage = useCallback(
    async (msg) => {
      const question = String(msg?.retryQuestion || '').trim();
      if (!msg?.id || !question || sendingUsers.has(userKey)) return false;
      setUserSending(userKey, true);
      updateMessages((prev) =>
        prev.map((m) =>
          m.id === msg.id
            ? { ...m, typing: true, error: false, text: '', createdAt: new Date().toISOString() }
            : m,
        ),
      );
      return runAsk(msg.id, question, msg.retryFile || undefined);
    },
    [runAsk, updateMessages, userKey],
  );

  const confirmAction = useCallback(
    async (msg) => {
      if (!msg?.action || msg.actionState === 'executing' || msg.actionState === 'done') return;
      // Thẻ đã quá hạn xác nhận thì không thực thi nữa, dù nút chưa kịp khoá.
      if (isActionExpired(msg.action)) {
        updateMessages((prev) =>
          prev.map((m) =>
            m.id === msg.id
              ? {
                  ...m,
                  actionState: 'expired',
                  actionError: 'Thẻ xác nhận đã hết hạn — hãy hỏi lại để Kora tạo thẻ mới.',
                }
              : m,
          ),
        );
        return;
      }
      updateMessages((prev) =>
        prev.map((m) =>
          m.id === msg.id ? { ...m, actionState: 'executing', actionError: '' } : m,
        ),
      );
      try {
        const { resultText } = await executeChatAction(msg.action.type, msg.action.payload);
        updateMessages((prev) => [
          ...prev.map((m) =>
            m.id === msg.id ? { ...m, actionState: 'done', actionError: '' } : m,
          ),
          {
            id: `r-${Date.now()}`,
            role: 'bot',
            text: resultText || 'Đã thực hiện xong hành động.',
            createdAt: new Date().toISOString(),
            isFresh: true,
          },
        ]);
      } catch (err) {
        updateMessages((prev) =>
          prev.map((m) =>
            m.id === msg.id
              ? {
                  ...m,
                  actionState: 'pending',
                  actionError: friendlyError(err, 'Thực hiện hành động thất bại.'),
                }
              : m,
          ),
        );
      }
    },
    [updateMessages],
  );

  const cancelAction = useCallback(
    (msgId) => {
      updateMessages((prev) =>
        prev.map((m) =>
          m.id === msgId ? { ...m, actionState: 'cancelled', actionError: '' } : m,
        ),
      );
    },
    [updateMessages],
  );

  return {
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
    refreshHistory,
  };
}
