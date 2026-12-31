import { Suspense, lazy, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { motion } from 'motion/react';
import {
  AlertTriangle,
  ArrowUpRight,
  Bell,
  Briefcase,
  Building2,
  Calendar,
  ClipboardCheck,
  Clock,
  FileText,
  RefreshCw,
  Shield,
  Sliders,
  Sparkles,
  TrendingUp,
  Users,
  Wallet,
} from 'lucide-react';
import { useAuth } from '../../../app/AuthContext.jsx';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  Skeleton,
  StatCard,
} from '../../../components/ui';
import StaggerList, { StaggerItem } from '../../../components/motion/StaggerList.jsx';
import DeferredMount from '../../../components/motion/DeferredMount.jsx';
import { getCurrentUser } from '../../auth/services';
import { getAnnouncements } from '../../announcements/services';
import LatestKudosWidget from '../../kudos/components/LatestKudosWidget.jsx';
import LatestActivityWidget from '../../feed/components/LatestActivityWidget.jsx';
import { getEmployees } from '../../employees/services';
import { getMyBalances } from '../../leave/services';
import { getMyPayslip } from '../../payroll/services';
import { getMyPoints, getMyBadges } from '../../rewards/services';
import { getToday } from '../../attendance/services';
import {
  fetchOverview,
  fetchTodayStats,
  overviewRetryDelay,
  shouldRetryOverview,
} from '../services';

const AttendanceChart = lazy(() =>
  import('../components/DashboardCharts.jsx').then((m) => ({ default: m.AttendanceChart })),
);
const DepartmentChart = lazy(() =>
  import('../components/DashboardCharts.jsx').then((m) => ({ default: m.DepartmentChart })),
);

const ROLE_LABELS = {
  admin: 'Quản trị viên',
  hr: 'Phòng nhân sự (HR)',
  manager: 'Trưởng phòng',
  employee: 'Nhân viên',
};

const LEAVE_STATUS_LABELS = {
  pending: 'Chờ trưởng phòng',
  manager_approved: 'Chờ HR duyệt',
  approved: 'Đã duyệt',
  rejected: 'Từ chối',
};

const LEAVE_STATUS_TONES = {
  pending: 'amber',
  manager_approved: 'blue',
  approved: 'green',
  rejected: 'red',
};

const ATTENDANCE_STATUS_LABELS = {
  present: 'Đúng giờ',
  late: 'Đi muộn',
  absent: 'Vắng',
  on_leave: 'Nghỉ phép',
};

const ANNOUNCEMENT_CATEGORY_LABELS = {
  general: 'Chung',
  policy: 'Chính sách',
  event: 'Sự kiện',
};

const BTN_PRIMARY =
  'inline-flex h-8 items-center justify-center gap-1.5 rounded-lg bg-[var(--action-bg)] px-3 text-xs font-semibold text-[color:var(--action-text)] shadow-card transition-colors duration-150 hover:bg-[var(--action-hover)]';
const BTN_SECONDARY =
  'inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[color:var(--text-primary)] shadow-card transition-colors duration-150 hover:border-[color:var(--border-strong)] hover:bg-[var(--bg-hover)]';

function formatDate(value) {
  if (!value) return '';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString('vi-VN');
}

function formatToday() {
  return new Date().toLocaleDateString('vi-VN', {
    weekday: 'long',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  });
}

function initialsOf(name) {
  if (!name) return '?';
  const parts = String(name).trim().split(/\s+/);
  return (parts[parts.length - 1]?.[0] || '?').toUpperCase();
}

function greetingByHour() {
  const h = new Date().getHours();
  if (h < 11) return 'Chào buổi sáng';
  if (h < 13) return 'Chào buổi trưa';
  if (h < 18) return 'Chào buổi chiều';
  return 'Chào buổi tối';
}

function formatMoney(value) {
  const num = Number(value);
  if (!Number.isFinite(num)) return '—';
  return `${new Intl.NumberFormat('vi-VN').format(num)} đ`;
}

function formatTime(value) {
  if (!value) return '';
  const d = new Date(value);
  return Number.isNaN(d.getTime())
    ? ''
    : d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
}

function formatClock(value) {
  if (!value) return '';
  const d = new Date(value);
  return Number.isNaN(d.getTime())
    ? ''
    : d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function parseLocalDate(value) {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

/* ============================================================================
   Role Shortcuts (gọn gàng dạng 2×2 tiles)
   ============================================================================ */

const ROLE_SHORTCUTS = {
  admin: [
    { title: 'Quản trị user', icon: Shield, to: '/admin' },
    { title: 'Hồ sơ nhân sự', icon: Users, to: '/employees' },
    { title: 'Báo cáo tổng hợp', icon: TrendingUp, to: '/reports' },
    { title: 'Chấm công QR', icon: Sliders, to: '/checkin-qr' },
  ],
  hr: [
    { title: 'Tuyển dụng AI', icon: Briefcase, to: '/recruitment' },
    { title: 'Hồ sơ & giấy tờ', icon: FileText, to: '/documents' },
    { title: 'Hội nhập mới', icon: ClipboardCheck, to: '/onboarding' },
    { title: 'Điều hành AI', icon: Sparkles, to: '/briefing' },
  ],
  manager: [
    { title: 'Duyệt phép team', icon: ClipboardCheck, to: '/leave' },
    { title: 'Lịch làm việc', icon: Calendar, to: '/team-calendar' },
    { title: 'Rủi ro nghỉ việc', icon: AlertTriangle, to: '/attrition-risk' },
    { title: 'KPI & OKR team', icon: TrendingUp, to: '/performance' },
  ],
};

const EMPLOYEE_SHORTCUTS = [
  { title: 'Chấm công', desc: 'Check-in / bảng công', icon: Clock, to: '/attendance' },
  { title: 'Nghỉ phép', desc: 'Gửi & theo dõi đơn', icon: Calendar, to: '/leave' },
  { title: 'Phiếu lương', desc: 'Chi tiết kỳ lương', icon: Wallet, to: '/payroll' },
  { title: 'Kora AI', desc: 'Hỏi quy chế & dữ liệu', icon: Sparkles, to: '/chatbot' },
];

/* ============================================================================
   Skeleton
   ============================================================================ */

function DashboardSkeleton() {
  return (
    <div aria-hidden="true" className="space-y-4">
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-[100px] rounded-xl" />
        ))}
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Skeleton className="h-[340px] rounded-xl lg:col-span-8" />
        <Skeleton className="h-[340px] rounded-xl lg:col-span-4" />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Skeleton className="h-[280px] rounded-xl lg:col-span-4" />
        <Skeleton className="h-[280px] rounded-xl lg:col-span-8" />
      </div>
    </div>
  );
}

/* ============================================================================
   Compact Realtime Operations Hub (Gộp Realtime + Biểu đồ chuyên cần vào 1 thẻ)
   ============================================================================ */

function OperationsHubCard({ user, attendanceChart, showChartTab = true }) {
  const [mainTab, setMainTab] = useState(showChartTab ? 'realtime' : 'realtime');
  const [personTab, setPersonTab] = useState('notCheckedIn');

  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ['stats', 'today'],
    queryFn: fetchTodayStats,
    refetchInterval: 300_000,
    refetchIntervalInBackground: false,
    staleTime: 120_000,
    retry: 1,
  });

  const counts = data?.counts || {};
  const lateList = data?.late || [];
  const notCheckedInList = data?.notCheckedIn || [];
  const onLeaveList = data?.onLeave || [];
  const myStatus = data?.myStatus || null;
  const employeeId = user?.employeeId ?? user?.employee_id ?? null;

  let myStatusText = 'Bạn chưa check-in hôm nay';
  let myStatusTone = 'bg-amber-50 text-amber-800 ring-amber-200/80';
  if (myStatus) {
    if (myStatus.status === 'on_leave') {
      myStatusText = 'Hôm nay bạn đang nghỉ phép';
      myStatusTone = 'bg-blue-50 text-blue-800 ring-blue-200/80';
    } else if (myStatus.status === 'present' || myStatus.status === 'late') {
      myStatusText = `Đã check-in lúc ${formatTime(myStatus.checkInAt) || '—'}`;
      if (myStatus.status === 'late') {
        const mine = lateList.find(
          (p) => employeeId != null && String(p.employeeId) === String(employeeId),
        );
        myStatusText += mine?.minutesLate != null ? ` (muộn ${mine.minutesLate}p)` : ' (đi muộn)';
      }
      if (myStatus.checkOutAt) myStatusText += ` · Ra ${formatTime(myStatus.checkOutAt)}`;
      myStatusTone = 'bg-emerald-50 text-emerald-800 ring-emerald-200/80';
    }
  }

  const activeList =
    personTab === 'late'
      ? lateList
      : personTab === 'onLeave'
        ? onLeaveList
        : notCheckedInList;

  return (
    <Card className="flex h-full flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-zinc-100 px-4 py-3">
        <div className="flex items-center gap-2.5">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-teal-500 opacity-75" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-teal-600" />
          </span>
          <div>
            <h3 className="text-sm font-semibold tracking-[-0.015em] text-zinc-950">
              Vận hành hôm nay
            </h3>
            <p className="text-[11px] text-zinc-500">
              {data?.generatedAt
                ? `Cập nhật ${formatClock(data.generatedAt)}${data.isWeekend ? ' · Cuối tuần' : ''}`
                : 'Dữ liệu chấm công theo thời gian thực'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {showChartTab && (
            <div className="inline-flex rounded-lg border border-zinc-200/90 bg-zinc-50 p-0.5 text-xs">
              {[
                { id: 'realtime', label: 'Trực tiếp' },
                { id: 'chart', label: 'Biểu đồ' },
              ].map((tab) => {
                const active = mainTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setMainTab(tab.id)}
                    className={`relative rounded-md px-2.5 py-1 text-[11.5px] font-medium transition-colors ${
                      active ? 'text-zinc-950' : 'text-zinc-500 hover:text-zinc-800'
                    }`}
                  >
                    {active && (
                      <motion.span
                        layoutId="dash-ops-tab"
                        transition={{ type: 'spring', stiffness: 450, damping: 34 }}
                        className="absolute inset-0 rounded-md bg-white shadow-card ring-1 ring-zinc-200/80"
                      />
                    )}
                    <span className="relative z-10">{tab.label}</span>
                  </button>
                );
              })}
            </div>
          )}

          <button
            type="button"
            onClick={() => refetch()}
            disabled={isFetching}
            title="Làm mới số liệu"
            className="flex h-7 w-7 items-center justify-center rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] text-[color:var(--text-muted)] transition-colors duration-150 hover:bg-[var(--bg-hover)] hover:text-[color:var(--text-primary)] disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isFetching ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      <div className="flex-1 p-4">
        {mainTab === 'chart' && showChartTab ? (
          attendanceChart?.some((item) => item.value > 0) ? (
            <div className="h-[244px] w-full">
              <DeferredMount fallback={<Skeleton className="h-full w-full" />}>
                <Suspense fallback={<Skeleton className="h-full w-full" />}>
                  <AttendanceChart data={attendanceChart} />
                </Suspense>
              </DeferredMount>
            </div>
          ) : (
            <EmptyState
              icon={<Clock className="h-6 w-6 text-[color:var(--text-muted)]" />}
              title="Hôm nay chưa có dữ liệu chấm công"
              description="Biểu đồ sẽ hiển thị khi nhân viên bắt đầu check-in."
            />
          )
        ) : isLoading ? (
          <div className="space-y-3">
            <div className="grid grid-cols-4 gap-2.5">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-14 rounded-lg" />
              ))}
            </div>
            <Skeleton className="h-40 rounded-lg" />
          </div>
        ) : isError ? (
          <Alert tone="error">Không tải được số liệu hôm nay. Nhấn biểu tượng làm mới để thử lại.</Alert>
        ) : (
          <div className="space-y-3.5">
            {/* Thanh 4 chỉ số thu gọn 1 dòng */}
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
              {[
                { label: 'Đúng giờ', val: counts.present ?? 0, dot: 'bg-teal-600 dark:bg-teal-400' },
                { label: 'Đi muộn', val: counts.late ?? 0, dot: 'bg-amber-500 dark:bg-amber-400' },
                { label: 'Chưa check-in', val: counts.notCheckedIn ?? 0, dot: 'bg-zinc-400' },
                { label: 'Nghỉ phép', val: counts.onLeave ?? 0, dot: 'bg-blue-600 dark:bg-blue-400' },
              ].map((m) => (
                <div
                  key={m.label}
                  className="rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-subtle)]/70 px-3 py-2"
                >
                  <div className="flex items-center gap-1.5 text-[11px] font-medium text-[color:var(--text-muted)]">
                    <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />
                    <span className="truncate">{m.label}</span>
                  </div>
                  <div className="mt-1 text-lg font-semibold leading-none tabular-nums text-[color:var(--text-primary)]">
                    {m.val}
                  </div>
                </div>
              ))}
            </div>

            {/* Trạng thái cá nhân + bộ lọc danh sách */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex items-center gap-1 rounded-lg bg-[var(--bg-subtle)] p-0.5 text-xs">
                {[
                  { id: 'notCheckedIn', label: 'Chưa check-in', count: notCheckedInList.length },
                  { id: 'late', label: 'Đi muộn', count: lateList.length },
                  { id: 'onLeave', label: 'Nghỉ phép', count: onLeaveList.length },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setPersonTab(t.id)}
                    className={`rounded-md px-2.5 py-1 text-[11.5px] font-medium transition-colors duration-150 ${
                      personTab === t.id
                        ? 'bg-[var(--bg-surface)] text-[color:var(--text-primary)] shadow-card'
                        : 'text-[color:var(--text-muted)] hover:text-[color:var(--text-primary)]'
                    }`}
                  >
                    {t.label}{' '}
                    <span className="ml-0.5 tabular-nums opacity-70">({t.count})</span>
                  </button>
                ))}
              </div>

              {employeeId && (
                <span
                  className={`inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-medium ring-1 ring-inset ${myStatusTone}`}
                >
                  {myStatusText}
                </span>
              )}
            </div>

            {/* Danh sách nhân sự gọn cuộn được */}
            {activeList.length === 0 ? (
              <div className="rounded-lg border border-dashed border-[color:var(--border-subtle)] bg-[var(--bg-subtle)]/40 py-6 text-center text-xs text-[color:var(--text-muted)]">
                {personTab === 'late'
                  ? 'Không có ai đi muộn hôm nay.'
                  : personTab === 'onLeave'
                    ? 'Không có ai nghỉ phép hôm nay.'
                    : 'Mọi nhân sự đã chấm công đầy đủ.'}
              </div>
            ) : (
              <ul className="nice-scroll grid max-h-[148px] grid-cols-1 gap-1.5 overflow-y-auto pr-1 sm:grid-cols-2">
                {activeList.map((person, i) => (
                  <li
                    key={person.employeeId ?? person.employeeCode ?? i}
                    className="flex items-center gap-2 rounded-lg border border-[color:var(--border-row)] bg-[var(--bg-subtle)]/45 px-2.5 py-1.5"
                  >
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[var(--action-bg)] text-[10.5px] font-semibold text-[color:var(--action-text)]">
                      {initialsOf(person.name)}
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-xs font-semibold text-[color:var(--text-primary)]">
                        {person.name}
                      </div>
                      {person.department && (
                        <div className="truncate text-[10.5px] text-[color:var(--text-muted)]">
                          {person.department}
                        </div>
                      )}
                    </div>
                    {personTab === 'late' && (
                      <span className="shrink-0 text-[11px] font-medium tabular-nums text-amber-600 dark:text-amber-400">
                        +{person.minutesLate ?? 0}p
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}

/* ============================================================================
   Company Pulse Row (Thông báo + Cột mốc tháng + Văn hóa gộp gọn 1 hàng)
   ============================================================================ */

function CompanyPulseRow() {
  const [milestoneTab, setMilestoneTab] = useState('birthdays');
  const [cultureTab, setCultureTab] = useState('kudos');

  const announcementsQuery = useQuery({
    queryKey: ['announcements', 'latest'],
    queryFn: async () => (await getAnnouncements({ limit: 4 })).items,
    staleTime: 60_000,
    retry: 1,
  });
  const employeesQuery = useQuery({
    queryKey: ['employees', 'dashboard-this-month'],
    queryFn: async () => (await getEmployees({ limit: 100 })).items,
    staleTime: 60_000,
    retry: 1,
  });

  const announcements = announcementsQuery.data || [];
  const employees = employeesQuery.data || [];
  const now = new Date();
  const month = now.getMonth();
  const year = now.getFullYear();

  const birthdays = employees
    .map((e) => ({ employee: e, date: parseLocalDate(e.date_of_birth || e.dateOfBirth) }))
    .filter((x) => x.date && x.date.getMonth() === month)
    .sort((a, b) => a.date.getDate() - b.date.getDate());
  const newJoiners = employees
    .map((e) => ({ employee: e, date: parseLocalDate(e.start_date || e.startDate) }))
    .filter((x) => x.date && x.date.getMonth() === month && x.date.getFullYear() === year)
    .sort((a, b) => a.date - b.date);

  return (
    <section className="mt-3.5 grid grid-cols-1 gap-3.5 lg:grid-cols-12">
      {/* Thông báo mới nhất */}
      <Card className="flex flex-col lg:col-span-5">
        <div className="flex items-center justify-between gap-2 border-b border-zinc-100 px-4 py-2.5">
          <h3 className="text-sm font-semibold text-zinc-950">Thông báo mới nhất</h3>
          <Link to="/announcements" className="text-xs font-medium text-teal-700 hover:text-teal-800">
            Tất cả →
          </Link>
        </div>
        {announcementsQuery.isLoading ? (
          <div className="space-y-2 p-3.5">
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-9 w-full" />
          </div>
        ) : announcements.length > 0 ? (
          <ul className="nice-scroll max-h-[212px] divide-y divide-zinc-100 overflow-y-auto">
            {announcements.slice(0, 4).map((item) => (
              <li key={item.id}>
                <Link
                  to="/announcements"
                  className="flex items-start gap-2.5 px-4 py-2.5 transition-colors hover:bg-zinc-50/80"
                >
                  <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-600">
                    <Bell className="h-3.5 w-3.5" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate text-xs font-semibold text-zinc-900">
                        {item.title}
                      </span>
                      {item.isPinned && <Badge tone="amber">Ghim</Badge>}
                    </div>
                    <div className="mt-0.5 text-[11px] text-zinc-500">
                      {ANNOUNCEMENT_CATEGORY_LABELS[item.category] || 'Chung'}
                      {item.createdAt ? ` · ${formatDate(item.createdAt)}` : ''}
                    </div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-4 py-6 text-center text-xs text-zinc-400">Chưa có thông báo nào.</p>
        )}
      </Card>

      {/* Cột mốc tháng này (tabbed) */}
      <Card className="flex flex-col lg:col-span-3">
        <div className="flex items-center justify-between gap-2 border-b border-zinc-100 px-4 py-2.5">
          <h3 className="text-sm font-semibold text-zinc-950">Tháng {month + 1}/{year}</h3>
          <div className="inline-flex rounded-lg bg-zinc-100 p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setMilestoneTab('birthdays')}
              className={`rounded-md px-2 py-0.5 font-medium ${
                milestoneTab === 'birthdays' ? 'bg-white text-zinc-950 shadow-card' : 'text-zinc-500'
              }`}
            >
              Sinh nhật ({birthdays.length})
            </button>
            <button
              type="button"
              onClick={() => setMilestoneTab('joiners')}
              className={`rounded-md px-2 py-0.5 font-medium ${
                milestoneTab === 'joiners' ? 'bg-white text-zinc-950 shadow-card' : 'text-zinc-500'
              }`}
            >
              Mới ({newJoiners.length})
            </button>
          </div>
        </div>
        <div className="nice-scroll max-h-[212px] overflow-y-auto p-2.5">
          {employeesQuery.isLoading ? (
            <div className="space-y-2 p-1">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : milestoneTab === 'birthdays' ? (
            birthdays.length > 0 ? (
              <ul className="space-y-1">
                {birthdays.slice(0, 6).map(({ employee, date }) => (
                  <li
                    key={`bd-${employee.id}`}
                    className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-zinc-50"
                  >
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-[10.5px] font-semibold text-zinc-700">
                      {initialsOf(employee.full_name || employee.fullName)}
                    </span>
                    <span className="min-w-0 flex-1 truncate text-xs font-medium text-zinc-900">
                      {employee.full_name || employee.fullName}
                    </span>
                    <span className="shrink-0 text-[11px] font-medium tabular-nums text-zinc-500">
                      {String(date.getDate()).padStart(2, '0')}/{String(month + 1).padStart(2, '0')}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-xs text-zinc-400">Không có sinh nhật tháng này.</p>
            )
          ) : newJoiners.length > 0 ? (
            <ul className="space-y-1">
              {newJoiners.slice(0, 6).map(({ employee, date }) => (
                <li
                  key={`nj-${employee.id}`}
                  className="flex items-center gap-2 rounded-lg px-2 py-1.5 hover:bg-zinc-50"
                >
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-teal-50 text-[10.5px] font-semibold text-teal-700">
                    {initialsOf(employee.full_name || employee.fullName)}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-medium text-zinc-900">
                      {employee.full_name || employee.fullName}
                    </div>
                    <div className="truncate text-[10.5px] text-zinc-500">
                      {formatDate(date.toISOString())}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="py-6 text-center text-xs text-zinc-400">Chưa có nhân viên mới.</p>
          )}
        </div>
      </Card>

      {/* Văn hóa & Hoạt động (gộp 1 Card thống nhất, không lặp header) */}
      <Card className="flex flex-col lg:col-span-4">
        <div className="flex items-center justify-between gap-2 border-b border-zinc-100 px-4 py-2.5">
          <div className="inline-flex rounded-lg bg-zinc-100 p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setCultureTab('kudos')}
              className={`rounded-md px-2.5 py-0.5 font-medium transition-colors ${
                cultureTab === 'kudos' ? 'bg-white text-zinc-950 shadow-card' : 'text-zinc-500 hover:text-zinc-900'
              }`}
            >
              Vinh danh
            </button>
            <button
              type="button"
              onClick={() => setCultureTab('feed')}
              className={`rounded-md px-2.5 py-0.5 font-medium transition-colors ${
                cultureTab === 'feed' ? 'bg-white text-zinc-950 shadow-card' : 'text-zinc-500 hover:text-zinc-900'
              }`}
            >
              Hoạt động
            </button>
          </div>
          <Link
            to={cultureTab === 'kudos' ? '/kudos' : '/feed'}
            className="text-xs font-medium text-teal-700 hover:text-teal-800"
          >
            Xem →
          </Link>
        </div>
        {cultureTab === 'kudos' ? <LatestKudosWidget embedded /> : <LatestActivityWidget embedded />}
      </Card>
    </section>
  );
}

/* ============================================================================
   Employee Dashboard (Role: employee)
   ============================================================================ */

function EmployeePersonalStats() {
  const year = new Date().getFullYear();

  const balanceQuery = useQuery({
    queryKey: ['dashboard', 'my-leave-balance', year],
    queryFn: () => getMyBalances(year),
    staleTime: 60_000,
    retry: 1,
  });
  const payslipQuery = useQuery({
    queryKey: ['dashboard', 'my-latest-payslip'],
    queryFn: async () => {
      const res = await getMyPayslip();
      const body = res?.data !== undefined ? res.data : res;
      const slip = body?.data ?? body;
      return slip && typeof slip === 'object' ? slip : null;
    },
    staleTime: 60_000,
    retry: 1,
  });
  const pointsQuery = useQuery({
    queryKey: ['dashboard', 'my-points'],
    queryFn: async () => {
      const [pointsResult, badgesResult] = await Promise.allSettled([
        getMyPoints(),
        getMyBadges(),
      ]);
      if (pointsResult.status !== 'fulfilled') throw pointsResult.reason;
      const badges = badgesResult.status === 'fulfilled' ? badgesResult.value?.items || [] : [];
      const earned = badges.filter((b) => b.earned);
      return {
        points: pointsResult.value || {},
        latestBadge: earned.length ? earned[earned.length - 1] : null,
      };
    },
    staleTime: 60_000,
    retry: 1,
  });
  const todayQuery = useQuery({
    queryKey: ['dashboard', 'my-attendance-today'],
    queryFn: getToday,
    staleTime: 60_000,
    retry: 1,
  });

  const balances = Array.isArray(balanceQuery.data) ? balanceQuery.data : [];
  const annualBalance =
    balances.find((b) => /phép năm|annual/i.test(b.leave_type_name || '')) ||
    balances.reduce((best, b) => ((b.total_days || 0) > (best?.total_days || 0) ? b : best), null);
  const leaveRemaining = annualBalance
    ? (annualBalance.remaining_days ??
      Math.max((annualBalance.total_days || 0) - (annualBalance.used_days || 0), 0))
    : null;

  const slip = payslipQuery.data || null;
  const slipPeriod = slip?.period || {};
  const points = pointsQuery.data?.points || {};
  const latestBadge = pointsQuery.data?.latestBadge || null;
  const today = todayQuery.data || null;
  const checkInTime = formatTime(today?.check_in_at);
  const checkOutTime = formatTime(today?.check_out_at);
  const todayTimes = [
    checkInTime ? `Vào ${checkInTime}` : '',
    checkOutTime ? `Ra ${checkOutTime}` : '',
  ]
    .filter(Boolean)
    .join(' · ');

  return (
    <StaggerList className="mb-4 grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
      <StaggerItem index={0}>
        <Link to="/leave" className="block">
          <StatCard
            icon={<Calendar className="h-4 w-4" />}
            label={`Phép còn lại ${year}`}
            value={balanceQuery.isError || leaveRemaining == null ? '—' : `${leaveRemaining} ngày`}
            sub={
              annualBalance
                ? `Đã dùng ${annualBalance.used_days ?? 0}/${annualBalance.total_days ?? 0} ngày`
                : 'Chưa có số dư phép'
            }
          />
        </Link>
      </StaggerItem>
      <StaggerItem index={1}>
        <Link to="/payroll" className="block">
          <StatCard
            icon={<Wallet className="h-4 w-4" />}
            label="Phiếu lương gần nhất"
            value={slip ? formatMoney(slip.total_salary ?? slip.totalSalary) : '—'}
            sub={
              slip && slipPeriod.month && slipPeriod.year
                ? `Thực lĩnh T${slipPeriod.month}/${slipPeriod.year}`
                : 'Chưa có phiếu lương chốt'
            }
          />
        </Link>
      </StaggerItem>
      <StaggerItem index={2}>
        <Link to="/rewards" className="block">
          <StatCard
            icon={<Sparkles className="h-4 w-4" />}
            label="Điểm thưởng"
            value={pointsQuery.isError || points.balance == null ? '—' : points.balance}
            sub={
              latestBadge
                ? `Huy hiệu: ${latestBadge.name}`
                : points.total_earned != null
                  ? `Tích lũy ${points.total_earned} điểm`
                  : 'Chưa có điểm thưởng'
            }
          />
        </Link>
      </StaggerItem>
      <StaggerItem index={3}>
        <Link to="/attendance" className="block">
          <StatCard
            icon={<Clock className="h-4 w-4" />}
            label="Chấm công hôm nay"
            value={
              todayQuery.isError
                ? '—'
                : today
                  ? ATTENDANCE_STATUS_LABELS[today.status] || 'Đã chấm công'
                  : 'Chưa check-in'
            }
            sub={today ? todayTimes || 'Đã ghi nhận hôm nay' : 'Bấm để chấm công ngay'}
          />
        </Link>
      </StaggerItem>
    </StaggerList>
  );
}

function EmployeeHome({ user }) {
  const employeeId = user?.employeeId ?? user?.employee_id ?? null;
  return (
    <div>
      <header className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-zinc-200/80 pb-4">
        <div className="min-w-0">
          <div className="mb-1 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-teal-700">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-600" />
            Không gian nhân viên
          </div>
          <h1 className="text-xl font-semibold tracking-[-0.02em] text-zinc-950 sm:text-2xl">
            {greetingByHour()}
            {user?.fullName ? `, ${user.fullName}` : ''}
          </h1>
          <p className="mt-0.5 text-[13px] text-zinc-500">{formatToday()}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/attendance" className={BTN_PRIMARY}>
            Chấm công ngay
          </Link>
          <Link to="/leave" className={BTN_SECONDARY}>
            Xin nghỉ phép
          </Link>
          <Link to="/chatbot" className={BTN_SECONDARY}>
            Hỏi Kora AI
          </Link>
        </div>
      </header>

      {employeeId ? <EmployeePersonalStats /> : null}

      <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-8">
          <OperationsHubCard user={user} showChartTab={false} />
        </div>
        <Card className="lg:col-span-4">
          <CardHeader title="Truy cập nhanh" subtitle="Tiện ích hằng ngày của bạn" />
          <div className="grid grid-cols-2 gap-2.5 p-4">
            {EMPLOYEE_SHORTCUTS.map((item) => {
              const IconComp = item.icon;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className="group flex flex-col justify-between rounded-xl border border-zinc-200/80 bg-zinc-50/60 p-3.5 transition-all hover:border-zinc-900/40 hover:bg-white hover:shadow-card"
                >
                  <div className="flex items-center justify-between">
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-white text-zinc-700 ring-1 ring-zinc-200/80 group-hover:bg-zinc-900 group-hover:text-white group-hover:ring-zinc-900">
                      <IconComp className="h-4 w-4" />
                    </span>
                    <ArrowUpRight className="h-3.5 w-3.5 text-zinc-300 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-zinc-900" />
                  </div>
                  <div className="mt-3">
                    <div className="text-[13px] font-semibold text-zinc-950">{item.title}</div>
                    <div className="mt-0.5 text-[11px] text-zinc-500">{item.desc}</div>
                  </div>
                </Link>
              );
            })}
          </div>
        </Card>
      </section>

      <DeferredMount fallback={<Skeleton className="mt-4 h-48 rounded-xl" />}>
        <CompanyPulseRow />
      </DeferredMount>
    </div>
  );
}

/* ============================================================================
   Executive Dashboard (Admin / HR / Manager)
   ============================================================================ */

export default function DashboardPage() {
  const { user: authUser } = useAuth();
  const user = authUser || getCurrentUser();
  const role = user?.role || '';
  const isEmployee = role === 'employee';

  const { data, isLoading, isError, error, refetch, failureCount } = useQuery({
    queryKey: ['stats', 'overview'],
    queryFn: fetchOverview,
    enabled: !isEmployee,
    retry: shouldRetryOverview,
    retryDelay: overviewRetryDelay,
    staleTime: 60_000,
  });

  if (isEmployee) {
    return (
      <div className="page-shell">
        <EmployeeHome user={user} />
      </div>
    );
  }

  const roleLabel = ROLE_LABELS[role] || 'Người dùng';
  const scopeText =
    role === 'manager'
      ? 'Phạm vi phòng ban quản lý'
      : role === 'admin' || role === 'hr'
        ? 'Số liệu toàn công ty'
        : '';

  const headerActions = {
    admin: (
      <>
        <Link to="/admin" className={BTN_PRIMARY}>
          Quản trị tài khoản
        </Link>
        <Link to="/display" target="_blank" rel="noopener noreferrer" className={BTN_SECONDARY}>
          Màn hình sảnh
        </Link>
      </>
    ),
    hr: (
      <>
        <Link to="/recruitment" className={BTN_PRIMARY}>
          Tuyển dụng
        </Link>
        <Link to="/briefing" className={BTN_SECONDARY}>
          Báo cáo điều hành
        </Link>
        <Link to="/display" target="_blank" rel="noopener noreferrer" className={BTN_SECONDARY}>
          Màn hình sảnh
        </Link>
      </>
    ),
    manager: (
      <>
        <Link to="/leave" className={BTN_PRIMARY}>
          Duyệt phép
        </Link>
        <Link to="/team-calendar" className={BTN_SECONDARY}>
          Lịch team
        </Link>
      </>
    ),
  };

  const shortcuts = ROLE_SHORTCUTS[role] || [];

  return (
    <div className="page-shell">
      {/* Command Header */}
      <header className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-[color:var(--border-subtle)] pb-3.5">
        <div className="min-w-0">
          <div className="mb-1 inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.06em] text-[color:var(--accent-text)]">
            <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
            {roleLabel}
            {scopeText ? ` · ${scopeText}` : ''}
          </div>
          <h1 className="text-lg font-semibold tracking-[-0.02em] text-[color:var(--text-primary)] sm:text-xl">
            {greetingByHour()}
            {user?.fullName ? `, ${user.fullName}` : ''}
          </h1>
          <p className="mt-0.5 text-xs text-[color:var(--text-muted)]">{formatToday()}</p>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-2">
          {headerActions[role] || (
            <>
              <Link to="/attendance" className={BTN_SECONDARY}>
                Chấm công
              </Link>
              <Link to="/leave" className={BTN_PRIMARY}>
                Duyệt phép
              </Link>
            </>
          )}
        </div>
      </header>

      {isLoading ? (
        <>
          {failureCount > 0 && (
            <Alert tone="info" className="mb-4">
              <span className="font-semibold">Máy chủ đang thức dậy… </span>
              Bản demo dùng máy chủ miễn phí nên lần mở đầu có thể chờ tới
              khoảng một phút. Đang tự thử lại, bạn không cần làm gì thêm.
            </Alert>
          )}
          <DashboardSkeleton />
        </>
      ) : isError ? (
        <Card>
          <CardBody className="py-5">
            <Alert tone="error">
              <span className="font-semibold">Không tải được số liệu tổng quan. </span>
              {error?.response?.status === 429
                ? 'Hệ thống đang bận, vui lòng đợi ít phút rồi thử lại.'
                : !error?.response
                  ? 'Chưa kết nối được tới máy chủ (có thể đang thức dậy). Vui lòng thử lại.'
                  : error?.response?.data?.error?.message || 'Vui lòng thử lại.'}
            </Alert>
            <Button variant="secondary" size="sm" className="mt-3" onClick={() => refetch()}>
              Thử lại
            </Button>
          </CardBody>
        </Card>
      ) : !data ? (
        <Card>
          <EmptyState
            icon={<TrendingUp className="h-6 w-6 text-zinc-400" />}
            title="Chưa có dữ liệu thống kê"
            description="Thêm nhân viên và dữ liệu chấm công để bắt đầu."
          />
        </Card>
      ) : (
        <>
          {/* Hàng 1: 4 thẻ KPI bấm được trực tiếp */}
          <StaggerList className="mb-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StaggerItem index={0}>
              <Link to="/employees" className="block">
                <StatCard
                  icon={<Users className="h-4 w-4" />}
                  tone="teal"
                  label="Tổng nhân sự"
                  value={data.totalEmployees}
                  sub={`${data.totalDepartments} phòng ban đang hoạt động`}
                />
              </Link>
            </StaggerItem>
            <StaggerItem index={1}>
              <Link to="/attendance" className="block">
                <StatCard
                  icon={<Clock className="h-4 w-4" />}
                  tone="green"
                  label="Đã chấm công hôm nay"
                  value={data.attendanceToday.present + data.attendanceToday.late}
                  sub={`Đúng giờ ${data.attendanceToday.present} · Muộn ${data.attendanceToday.late} · Phép ${data.attendanceToday.onLeave}`}
                />
              </Link>
            </StaggerItem>
            <StaggerItem index={2}>
              <Link to="/leave" className="block">
                <StatCard
                  icon={<ClipboardCheck className="h-4 w-4" />}
                  tone={data.pendingLeaveCount > 0 ? 'amber' : 'slate'}
                  label="Đơn phép chờ duyệt"
                  value={data.pendingLeaveCount}
                  sub={
                    data.pendingLeaveCount > 0
                      ? 'Cần xem xét quyết định'
                      : 'Tất cả đơn đã xử lý'
                  }
                />
              </Link>
            </StaggerItem>
            <StaggerItem index={3}>
              <Link to="/documents" className="block">
                <StatCard
                  icon={<FileText className="h-4 w-4" />}
                  tone={data.expiringContracts.length > 0 ? 'red' : 'slate'}
                  label="Hợp đồng sắp hết hạn"
                  value={data.expiringContracts.length}
                  sub="Còn dưới 30 ngày hiệu lực"
                />
              </Link>
            </StaggerItem>
          </StaggerList>

          {/* Dải việc cần xử lý ngay (nằm ngay dưới KPI, trước biểu đồ) */}
          {(data.pendingLeaveCount > 0 || data.expiringContracts.length > 0 || (data.openJobs ?? 0) > 0) && (
            <section
              aria-label="Việc cần xử lý ưu tiên"
              className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 shadow-[var(--shadow-card)]"
            >
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-[color:var(--text-primary)]">Cần xử lý ngay:</span>
                {data.pendingLeaveCount > 0 && (
                  <Link
                    to="/leave"
                    className="inline-flex items-center gap-1.5 rounded-full border border-amber-200/80 bg-amber-50 px-2.5 py-0.5 font-medium text-amber-800 transition-colors duration-150 hover:bg-amber-100 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
                    {data.pendingLeaveCount} đơn nghỉ phép chờ duyệt
                  </Link>
                )}
                {data.expiringContracts.length > 0 && (
                  <Link
                    to="/documents"
                    className="inline-flex items-center gap-1.5 rounded-full border border-rose-200/80 bg-rose-50 px-2.5 py-0.5 font-medium text-rose-700 transition-colors duration-150 hover:bg-rose-100 dark:border-rose-500/30 dark:bg-rose-500/15 dark:text-rose-300"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-rose-500" />
                    {data.expiringContracts.length} hợp đồng sắp hết hạn
                  </Link>
                )}
                {(data.openJobs ?? 0) > 0 && (
                  <Link
                    to="/recruitment"
                    className="inline-flex items-center gap-1.5 rounded-full border border-teal-200/80 bg-teal-50 px-2.5 py-0.5 font-medium text-teal-800 transition-colors duration-150 hover:bg-teal-100 dark:border-teal-500/30 dark:bg-teal-500/15 dark:text-teal-300"
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-teal-600 dark:bg-teal-400" />
                    {data.openJobs} vị trí đang tuyển ({data.totalCandidates ?? 0} hồ sơ)
                  </Link>
                )}
              </div>
              <Link
                to="/leave"
                className="inline-flex items-center gap-1 text-xs font-medium text-[color:var(--accent-text)] hover:underline"
              >
                Mở hàng chờ
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </section>
          )}

          {/* Hàng 2: Vận hành hôm nay (Realtime + Biểu đồ, 8 cột) + Cần xử lý & Lối tắt (4 cột) */}
          <section className="mb-4 grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="lg:col-span-8">
              <OperationsHubCard
                user={user}
                attendanceChart={data.attendanceChart}
                showChartTab
              />
            </div>

            <Card className="flex flex-col lg:col-span-4">
              <CardHeader
                title="Cần xử lý"
                subtitle={role === 'manager' ? 'Việc trong phòng ban của bạn' : 'Hàng chờ ưu tiên'}
              />
              <div className="divide-y divide-[color:var(--border-row)] px-4">
                <Link
                  to="/leave"
                  className="flex items-center justify-between gap-3 py-3 transition-colors duration-150 hover:text-[color:var(--text-primary)]"
                >
                  <span className="text-[13px] font-medium text-[color:var(--text-secondary)]">Đơn phép chờ duyệt</span>
                  <Badge tone={data.pendingLeaveCount > 0 ? 'amber' : 'slate'} dot>
                    {data.pendingLeaveCount}
                  </Badge>
                </Link>
                <Link
                  to="/documents"
                  className="flex items-center justify-between gap-3 py-3 transition-colors duration-150 hover:text-[color:var(--text-primary)]"
                >
                  <span className="text-[13px] font-medium text-[color:var(--text-secondary)]">Hợp đồng sắp hết hạn</span>
                  <Badge tone={data.expiringContracts.length > 0 ? 'amber' : 'slate'} dot>
                    {data.expiringContracts.length}
                  </Badge>
                </Link>
                {data.openJobs != null && (
                  <Link
                    to="/recruitment"
                    className="flex items-center justify-between gap-3 py-3 transition-colors duration-150 hover:text-[color:var(--text-primary)]"
                  >
                    <span className="text-[13px] font-medium text-[color:var(--text-secondary)]">Vị trí đang tuyển</span>
                    <Badge tone="teal" dot>
                      {data.openJobs}
                    </Badge>
                  </Link>
                )}
                {data.totalCandidates != null && (
                  <Link
                    to="/recruitment"
                    className="flex items-center justify-between gap-3 py-3 transition-colors duration-150 hover:text-[color:var(--text-primary)]"
                  >
                    <span className="text-[13px] font-medium text-[color:var(--text-secondary)]">Hồ sơ ứng viên</span>
                    <Badge tone="slate">{data.totalCandidates}</Badge>
                  </Link>
                )}
              </div>

              {/* Lối tắt 2×2 gọn gàng theo vai trò */}
              {shortcuts.length > 0 && (
                <div className="mt-auto border-t border-[color:var(--border-subtle)] bg-[var(--bg-header)] p-3">
                  <div className="mb-2 px-1 text-[10.5px] font-semibold uppercase tracking-[0.06em] text-[color:var(--text-muted)]">
                    Lối tắt {roleLabel}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {shortcuts.map((item) => {
                      const IconComp = item.icon;
                      return (
                        <Link
                          key={item.to}
                          to={item.to}
                          className="group flex items-center gap-2 rounded-lg border border-[color:var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-2 text-xs font-medium text-[color:var(--text-secondary)] transition-colors duration-150 hover:border-[color:var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[color:var(--text-primary)]"
                        >
                          <IconComp className="h-3.5 w-3.5 shrink-0 text-[color:var(--text-muted)] group-hover:text-[color:var(--accent-text)]" />
                          <span className="truncate">{item.title}</span>
                        </Link>
                      );
                    })}
                  </div>
                </div>
              )}
            </Card>
          </section>

          {/* Hàng 3: Cơ cấu phòng ban (4 cột) + Bảng đơn phép gần đây (8 cột) */}
          <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-4">
              <CardHeader
                title="Cơ cấu phòng ban"
                subtitle={`${data.totalDepartments} phòng ban`}
                actions={
                  <Link to="/org-chart" className="text-xs font-medium text-[color:var(--accent-text)] hover:underline">
                    Sơ đồ →
                  </Link>
                }
              />
              <CardBody>
                {data.byDepartment.length > 0 ? (
                  <div className="h-[236px] w-full">
                    <DeferredMount fallback={<Skeleton className="h-full w-full" />}>
                      <Suspense fallback={<Skeleton className="h-full w-full" />}>
                        <DepartmentChart data={data.byDepartment} />
                      </Suspense>
                    </DeferredMount>
                  </div>
                ) : (
                  <EmptyState
                    icon={<Building2 className="h-6 w-6 text-[color:var(--text-muted)]" />}
                    title="Chưa có phòng ban"
                    description="Thêm phòng ban để xem cơ cấu."
                  />
                )}
              </CardBody>
            </Card>

            <Card className="lg:col-span-8">
              <CardHeader
                title="Đơn nghỉ phép chờ duyệt"
                subtitle="Danh sách đơn gần nhất cần xử lý"
                actions={
                  <Link to="/leave" className={BTN_SECONDARY}>
                    Mở hàng chờ
                  </Link>
                }
              />
              {data.pendingLeaves.length > 0 ? (
                <div className="ui-table-wrap">
                  <table className="ui-table">
                    <thead>
                      <tr>
                        <th className="ui-th">Nhân viên</th>
                        <th className="ui-th">Loại phép</th>
                        <th className="ui-th">Thời gian</th>
                        <th className="ui-th text-right">Số ngày</th>
                        <th className="ui-th">Trạng thái</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.pendingLeaves.slice(0, 5).map((item, index) => (
                        <tr key={item.id ?? index} className="ui-tr">
                          <td className="ui-td">
                            <span className="flex items-center gap-2.5">
                              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[var(--bg-subtle)] text-xs font-semibold text-[color:var(--text-secondary)]">
                                {initialsOf(item.employeeName)}
                              </span>
                              <span className="font-medium text-[color:var(--text-primary)]">{item.employeeName}</span>
                            </span>
                          </td>
                          <td className="ui-td text-[color:var(--text-secondary)]">{item.leaveType}</td>
                          <td className="ui-td tabular-nums text-xs text-[color:var(--text-secondary)]">
                            {item.fromDate ? formatDate(item.fromDate) : ''}
                            {item.toDate ? ` → ${formatDate(item.toDate)}` : ''}
                          </td>
                          <td className="ui-td ui-num font-medium">
                            {item.daysCount ? `${item.daysCount} ngày` : '—'}
                          </td>
                          <td className="ui-td">
                            <Badge tone={LEAVE_STATUS_TONES[item.status] || 'amber'} dot>
                              {LEAVE_STATUS_LABELS[item.status] || 'Chờ duyệt'}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <CardBody className="py-10">
                  <EmptyState
                    icon={<ClipboardCheck className="h-6 w-6 text-[color:var(--text-muted)]" />}
                    title="Không có đơn nghỉ nào đang chờ"
                    description="Mọi đơn nghỉ phép đã được xử lý xong."
                  />
                </CardBody>
              )}
            </Card>
          </section>

          {/* Hàng 4: Nhịp đập công ty (Thông báo + Cột mốc + Vinh danh/Hoạt động gọn 1 hàng) */}
          <DeferredMount fallback={<Skeleton className="mt-4 h-48 rounded-xl" />}>
            <CompanyPulseRow />
          </DeferredMount>
        </>
      )}
    </div>
  );
}
