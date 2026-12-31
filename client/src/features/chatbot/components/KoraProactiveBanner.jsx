import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import { ArrowRight, BellRing, Sparkles, X } from 'lucide-react';
import { getProactivePulse } from '../services';

const DISMISS_KEY = 'kora_proactive_dismissed_v1';

/**
 * Thẻ thông báo chủ động của Kora AI ngay khi nhân viên/quản lý mở ứng dụng:
 * - Hiện thông báo mới nhất do Agent/HR/Manager gửi tới (type = kora_agent)
 * - Hiện nhắc việc thông minh theo vai trò (chưa chấm công, đơn phép chờ, hợp đồng sắp hạn)
 */
export default function KoraProactiveBanner({ hidden = false, onOpenChat }) {
  const navigate = useNavigate();
  const [pulse, setPulse] = useState(null);
  const [dismissed, setDismissed] = useState(() => {
    try {
      return sessionStorage.getItem(DISMISS_KEY) === '1';
    } catch {
      return false;
    }
  });

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const data = await getProactivePulse();
        if (!alive) return;
        setPulse(data);
        // Nếu có thông báo kora_agent mới chưa đọc -> hiện lại banner dù đã đóng trước đó
        const hasAgentNotif = (data?.notifications || []).some((n) => n.type === 'kora_agent');
        if (hasAgentNotif) setDismissed(false);
      } catch {
        /* bỏ qua lỗi mạng nền */
      }
    };
    load();
    const timer = setInterval(() => { if (document.visibilityState === 'visible') load(); }, 600_000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  const agentNotifs = (pulse?.notifications || []).filter((n) => n.type === 'kora_agent');
  const firstNotif = agentNotifs[0] || (pulse?.notifications || [])[0] || null;
  const firstNudge = (pulse?.nudges || [])[0] || null;

  const visible = !hidden && !dismissed && Boolean(firstNotif || firstNudge);

  const dismiss = () => {
    setDismissed(true);
    try {
      sessionStorage.setItem(DISMISS_KEY, '1');
    } catch {
      /* ignore */
    }
  };

  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          initial={{ opacity: 0, y: 14, scale: 0.96 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 10, scale: 0.96 }}
          transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
          className="fixed bottom-20 right-5 z-40 w-[310px] overflow-hidden rounded-2xl border border-zinc-200/90 bg-white/98 shadow-pop backdrop-blur-md"
        >
          <div className="flex items-center justify-between gap-2 border-b border-zinc-100 bg-[#FAF9F6] px-3.5 py-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-teal-800">
              {firstNotif ? <BellRing className="h-3.5 w-3.5 text-teal-700" /> : <Sparkles className="h-3.5 w-3.5 text-teal-700" />}
              Kora nhắc bạn
            </span>
            <button
              type="button"
              onClick={dismiss}
              aria-label="Đóng thông báo Kora"
              className="rounded-md p-0.5 text-zinc-400 transition-colors hover:bg-zinc-200/70 hover:text-zinc-800"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="space-y-2.5 p-3.5">
            {firstNotif && (
              <div className="space-y-1">
                <p className="text-xs font-semibold text-zinc-950">{firstNotif.title}</p>
                {firstNotif.content && (
                  <p className="line-clamp-2 text-[11.5px] leading-relaxed text-zinc-600">
                    {firstNotif.content}
                  </p>
                )}
                <button
                  type="button"
                  onClick={() => {
                    dismiss();
                    navigate('/notifications');
                  }}
                  className="mt-1 inline-flex items-center gap-1 text-[11.5px] font-semibold text-teal-700 hover:text-teal-900"
                >
                  Xem thông báo ({pulse?.unreadCount || 1})
                  <ArrowRight className="h-3 w-3" />
                </button>
              </div>
            )}

            {firstNotif && firstNudge && <div className="h-px bg-zinc-100" />}

            {firstNudge && (
              <div className="space-y-1">
                <p className="text-xs font-semibold text-zinc-900">{firstNudge.title}</p>
                <p className="text-[11.5px] text-zinc-500">{firstNudge.detail}</p>
                <button
                  type="button"
                  onClick={() => {
                    dismiss();
                    onOpenChat?.();
                  }}
                  className="mt-1 inline-flex items-center gap-1 rounded-lg bg-zinc-900 px-2.5 py-1 text-[11px] font-semibold text-white transition-colors hover:bg-teal-800"
                >
                  Mở Kora AI xử lý
                  <ArrowRight className="h-3 w-3" />
                </button>
              </div>
            )}
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
