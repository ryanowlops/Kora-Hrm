import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from 'motion/react';
import {
  CalendarCheck,
  CheckCircle2,
  LayoutDashboard,
  MessageSquare,
  Users,
  Wallet,
} from 'lucide-react';

const EASE = [0.22, 1, 0.36, 1];

// Dữ liệu minh hoạ cho bản xem trước giao diện (không phải số liệu thật).
const BARS = [62, 74, 70, 88, 81, 93, 86];
const DAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
const NAV = [
  { icon: LayoutDashboard, label: 'Tổng quan', active: true },
  { icon: Users, label: 'Nhân sự' },
  { icon: CalendarCheck, label: 'Chấm công' },
  { icon: Wallet, label: 'Bảng lương' },
  { icon: MessageSquare, label: 'Kora AI' },
];
const KPIS = [
  { label: 'Nhân sự', value: '128', note: '+4 tháng này' },
  { label: 'Đi làm hôm nay', value: '96%', note: 'Đúng giờ 91%' },
  { label: 'Đơn chờ duyệt', value: '7', note: '3 đơn nghỉ phép' },
];
const LEAVES = [
  { initials: 'TH', name: 'Trần Hà', type: 'Nghỉ phép năm · 2 ngày', done: false, color: '#E9D8B4' },
  { initials: 'LQ', name: 'Lê Quân', type: 'Làm từ xa · 1 ngày', done: true, color: '#CFE7E2' },
  { initials: 'NM', name: 'Ngọc Mai', type: 'Nghỉ ốm · 1 ngày', done: false, color: '#E4DDF0' },
];

function AppWindow({ todayLabel, reduce }) {
  return (
    <div className="overflow-hidden rounded-2xl bg-white text-[#171918] shadow-[0_50px_100px_-30px_rgba(0,0,0,0.6),0_0_0_1px_rgba(255,255,255,0.08)]">
      {/* Thanh cửa sổ trình duyệt */}
      <div className="flex items-center gap-1.5 border-b border-zinc-200/80 bg-[#F6F5F1] px-4 py-2.5">
        <span className="h-2.5 w-2.5 rounded-full bg-[#E5E2DA]" />
        <span className="h-2.5 w-2.5 rounded-full bg-[#E5E2DA]" />
        <span className="h-2.5 w-2.5 rounded-full bg-[#E5E2DA]" />
        <div className="mx-auto rounded-md bg-white px-3 py-1 text-[10.5px] text-zinc-500 ring-1 ring-zinc-200/80">
          app.kora.vn/tong-quan
        </div>
      </div>

      <div className="flex h-[430px]">
        {/* Sidebar */}
        <aside className="w-[150px] shrink-0 border-r border-zinc-100 bg-[#FAFAF8] px-3 py-4">
          <div className="mb-4 flex items-center gap-2 px-1.5">
            <img src="/logo.jpg" alt="" className="h-6 w-6 rounded-md object-cover ring-1 ring-black/10" />
            <span className="text-[12.5px] font-bold tracking-[-0.02em]">Kora</span>
          </div>
          <nav className="space-y-0.5">
            {NAV.map(({ icon: Icon, label, active }) => (
              <div
                key={label}
                className={`flex items-center gap-2 rounded-lg px-2 py-1.5 text-[11.5px] ${
                  active ? 'bg-white font-semibold text-[#0D6E66] shadow-sm ring-1 ring-zinc-200/70' : 'text-zinc-500'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </div>
            ))}
          </nav>
        </aside>

        {/* Nội dung */}
        <main className="min-w-0 flex-1 p-5">
          <div className="text-[10.5px] text-zinc-500">{todayLabel}</div>
          <div className="text-[16px] font-semibold tracking-[-0.02em]">Chào buổi sáng, Minh</div>

          <div className="mt-3.5 grid grid-cols-3 gap-2.5">
            {KPIS.map((k) => (
              <div key={k.label} className="rounded-xl border border-zinc-200/80 p-3">
                <div className="text-[10.5px] text-zinc-500">{k.label}</div>
                <div className="mt-0.5 text-[20px] font-semibold tabular-nums tracking-[-0.02em]">{k.value}</div>
                <div className="text-[10px] font-medium text-[#0D6E66]">{k.note}</div>
              </div>
            ))}
          </div>

          <div className="mt-2.5 grid grid-cols-[1.1fr_1fr] gap-2.5">
            {/* Biểu đồ đi làm 7 ngày */}
            <div className="rounded-xl border border-zinc-200/80 p-3">
              <div className="flex items-baseline justify-between">
                <span className="text-[11px] font-semibold">Tỷ lệ đi làm 7 ngày</span>
                <span className="text-[11px] font-semibold tabular-nums text-[#0D6E66]">93%</span>
              </div>
              <div className="mt-3 flex h-[118px] items-end gap-2">
                {BARS.map((h, i) => (
                  <div key={DAYS[i]} className="flex flex-1 flex-col items-center gap-1.5">
                    <div className="flex h-[100px] w-full items-end">
                      <motion.div
                        initial={reduce ? false : { height: 0 }}
                        animate={{ height: `${h}%` }}
                        transition={{ duration: 0.7, delay: 0.5 + i * 0.06, ease: EASE }}
                        className={`w-full rounded-[5px] ${i === 5 ? 'bg-[#0D6E66]' : 'bg-[#DCEBE8]'}`}
                      />
                    </div>
                    <span className="text-[9.5px] text-zinc-400">{DAYS[i]}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Đơn chờ duyệt */}
            <div className="rounded-xl border border-zinc-200/80 p-3">
              <div className="text-[11px] font-semibold">Đơn chờ duyệt</div>
              <div className="mt-2 space-y-2">
                {LEAVES.map((l) => (
                  <div key={l.name} className="flex items-center gap-2">
                    <span
                      className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[9.5px] font-semibold text-[#2A2D2B]"
                      style={{ background: l.color }}
                    >
                      {l.initials}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-[11px] font-semibold">{l.name}</div>
                      <div className="truncate text-[9.5px] text-zinc-500">{l.type}</div>
                    </div>
                    <span
                      className={`shrink-0 rounded-full px-1.5 py-0.5 text-[9px] font-semibold ${
                        l.done ? 'bg-[#E6F4EE] text-[#046C4E]' : 'bg-[#FDF4E3] text-[#9A4E08]'
                      }`}
                    >
                      {l.done ? 'Đã duyệt' : 'Chờ duyệt'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  );
}

function FloatCard({ className, z, delay, reduce, children }) {
  return (
    <motion.div
      initial={reduce ? false : { opacity: 0, y: 16 }}
      animate={reduce ? { opacity: 1 } : { opacity: 1, y: [0, -6, 0] }}
      transition={
        reduce
          ? { duration: 0 }
          : {
              opacity: { duration: 0.5, delay },
              y: { duration: 5, delay: delay + 0.5, repeat: Infinity, ease: 'easeInOut' },
            }
      }
      style={{ z }}
      className={`absolute flex items-center gap-2.5 rounded-xl bg-white px-3.5 py-3 text-[#171918] shadow-[0_18px_40px_-12px_rgba(0,0,0,0.45)] ring-1 ring-black/5 ${className}`}
    >
      {children}
    </motion.div>
  );
}

/** Cột phải trang đăng nhập: bản xem trước sản phẩm nghiêng 3D theo con trỏ (kiểu Rippling/Deel). */
export default function LoginShowcase({ todayLabel }) {
  const reduce = useReducedMotion();
  const mx = useMotionValue(0);
  const my = useMotionValue(0);
  const rotateY = useSpring(useTransform(mx, [-0.5, 0.5], [-15, -5]), { stiffness: 110, damping: 18 });
  const rotateX = useSpring(useTransform(my, [-0.5, 0.5], [10, 3]), { stiffness: 110, damping: 18 });

  const handleMove = (e) => {
    if (reduce) return;
    const r = e.currentTarget.getBoundingClientRect();
    mx.set((e.clientX - r.left) / r.width - 0.5);
    my.set((e.clientY - r.top) / r.height - 0.5);
  };
  const handleLeave = () => {
    mx.set(0);
    my.set(0);
  };

  return (
    <div
      onMouseMove={handleMove}
      onMouseLeave={handleLeave}
      className="relative flex h-full w-full flex-col overflow-hidden rounded-[24px] bg-[#0A2A27] text-white"
      style={{
        backgroundImage:
          'radial-gradient(110% 75% at 100% 0%, rgba(31,157,143,0.42) 0%, rgba(10,42,39,0) 58%), radial-gradient(80% 60% at 0% 100%, rgba(216,181,116,0.16) 0%, rgba(10,42,39,0) 62%)',
      }}
    >
      <motion.header
        initial={reduce ? false : { opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.45, delay: 0.1, ease: EASE }}
        className="relative z-10 px-10 pt-9 xl:px-12 xl:pt-10"
      >
        <div className="flex items-center justify-between gap-4 text-xs">
          <span className="rounded-full border border-white/15 bg-white/[0.07] px-3 py-1 font-medium text-white/80">
            Kora People Platform
          </span>
          <span className="text-white/55">{todayLabel}</span>
        </div>
        <h2 className="mt-6 max-w-[540px] text-[30px] font-semibold leading-[1.18] tracking-[-0.03em] !text-white xl:text-[34px]">
          Toàn bộ vòng đời nhân sự, gói gọn trong một nền tảng.
        </h2>
        <p className="mt-2.5 max-w-[470px] text-[14.5px] leading-relaxed !text-white/70">
          Tuyển dụng, chấm công, nghỉ phép và bảng lương đồng bộ theo thời gian thực cho HR, quản lý và nhân viên.
        </p>
      </motion.header>

      <div className="relative flex-1" style={{ perspective: '1600px' }}>
        <motion.div
          initial={reduce ? false : { opacity: 0, y: 48 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.9, delay: 0.2, ease: EASE }}
          style={{ rotateX, rotateY, transformStyle: 'preserve-3d' }}
          className="absolute left-10 top-12 w-[760px] origin-left xl:left-12"
        >
          <AppWindow todayLabel={todayLabel} reduce={reduce} />

          <FloatCard className="-top-6 right-52" z={70} delay={0.9} reduce={reduce}>
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#E6F4EE] text-[#046C4E]">
              <CheckCircle2 className="h-4 w-4" />
            </span>
            <div>
              <div className="text-[12px] font-semibold">Chấm công thành công</div>
              <div className="text-[10.5px] text-zinc-500">08:02 · Văn phòng Hà Nội</div>
            </div>
          </FloatCard>

          <FloatCard className="bottom-6 left-[170px] max-w-[300px]" z={90} delay={1.15} reduce={reduce}>
            <img src="/logo.jpg" alt="" className="h-8 w-8 shrink-0 rounded-full object-cover ring-1 ring-black/10" />
            <div>
              <div className="text-[12px] font-semibold">Kora AI</div>
              <div className="text-[10.5px] leading-snug text-zinc-500">
                Phòng Kỹ thuật có 3 đơn nghỉ phép cần duyệt trong tuần này.
              </div>
            </div>
          </FloatCard>
        </motion.div>
      </div>
    </div>
  );
}
