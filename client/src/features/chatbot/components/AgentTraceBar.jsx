import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import {
  ArrowRight,
  Check,
  ChevronDown,
  ChevronUp,
  Cpu,
  ShieldCheck,
} from 'lucide-react';

/**
 * Thanh minh bạch chuỗi suy luận (Execution Trace) & Gợi ý bước tiếp theo (Proactive Follow-ups)
 * chuẩn Enterprise AI Agent: hiển thị phạm vi RBAC, số bước đã thực thi và thời gian từng tool.
 */
export default function AgentTraceBar({
  meta,
  showFollowUps = false,
  onFollowUp,
  disabled = false,
}) {
  const [open, setOpen] = useState(false);

  if (!meta) return null;
  const steps = Array.isArray(meta.steps) ? meta.steps : [];
  const followUps = Array.isArray(meta.followUps) ? meta.followUps : [];
  const isMulti = meta.mode === 'multi_step';

  return (
    <div className="mt-2 space-y-2">
      {/* Pill tóm tắt chuỗi thực thi — bấm để mở chi tiết từng bước */}
      {steps.length > 0 && (
        <div>
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200/80 bg-[#FAF9F6] px-2.5 py-1 text-[11px] font-medium text-zinc-600 transition-colors hover:border-zinc-300 hover:bg-white hover:text-zinc-900"
          >
            <Cpu className="h-3 w-3 text-teal-700" />
            <span className="font-semibold text-zinc-800">
              {isMulti ? `Multi-Step Agent · ${steps.length} bước` : `Agent Trace · ${steps.length} bước`}
            </span>
            {meta.modelUsed && (
              <span className="rounded-md bg-teal-50 px-1.5 py-0.5 text-[10px] font-semibold text-teal-800 ring-1 ring-inset ring-teal-200/70">
                {meta.modelUsed}
              </span>
            )}
            {meta.totalMs != null && (
              <span className="font-mono text-[10px] text-zinc-400 tabular-nums">
                · {meta.totalMs}ms
              </span>
            )}
            {meta.scope && (
              <span className="hidden items-center gap-0.5 text-[10.5px] text-teal-700 sm:inline-flex">
                · <ShieldCheck className="h-3 w-3" /> {meta.scope}
              </span>
            )}
            {open ? (
              <ChevronUp className="h-3 w-3 text-zinc-400" />
            ) : (
              <ChevronDown className="h-3 w-3 text-zinc-400" />
            )}
          </button>

          <AnimatePresence initial={false}>
            {open && (
              <motion.div
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                exit={{ opacity: 0, height: 0 }}
                transition={{ duration: 0.18 }}
                className="overflow-hidden"
              >
                <div className="mt-1.5 rounded-xl border border-zinc-200/80 bg-white p-2.5 text-[11.5px]">
                  <div className="space-y-1.5">
                    {steps.map((s) => (
                      <div
                        key={s.step}
                        className="flex items-center justify-between gap-2 rounded-lg bg-zinc-50/80 px-2.5 py-1.5"
                      >
                        <div className="flex min-w-0 items-center gap-2">
                          <span
                            className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full ${
                              s.status === 'error'
                                ? 'bg-rose-100 text-rose-700'
                                : 'bg-teal-100 text-teal-700'
                            }`}
                          >
                            <Check className="h-2.5 w-2.5" />
                          </span>
                          <span className="truncate font-medium text-zinc-800">{s.label}</span>
                          {s.detail && (
                            <span className="hidden truncate text-[11px] text-zinc-400 sm:inline">
                              — {s.detail}
                            </span>
                          )}
                        </div>
                        <span className="shrink-0 font-mono text-[10px] tabular-nums text-zinc-400">
                          {s.durationMs}ms
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}

      {/* Gợi ý hành động tiếp theo (chỉ hiện ở tin nhắn mới nhất của Kora) */}
      {showFollowUps && followUps.length > 0 && onFollowUp && (
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <span className="text-[10.5px] font-semibold uppercase tracking-wider text-zinc-400">
            Bước tiếp:
          </span>
          {followUps.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={disabled}
              onClick={() => onFollowUp(prompt)}
              className="inline-flex items-center gap-1 rounded-full border border-zinc-200 bg-white px-2.5 py-1 text-[11.5px] font-medium text-zinc-700 transition-all hover:border-teal-600 hover:bg-teal-50/60 hover:text-teal-800 disabled:opacity-50"
            >
              <span>{prompt}</span>
              <ArrowRight className="h-3 w-3 text-zinc-400" />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
