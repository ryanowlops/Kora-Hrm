import { useCallback, useEffect, useMemo, useState } from 'react';
import { useAuth } from '../../../app/AuthContext.jsx';
import api from '../../../api/axiosClient';
import {
  getLeaveTypes, getMyBalances, createRequest, getMyRequests, cancelRequest,
  getPendingForMe, approveRequest, rejectRequest, getCalendar,
  getCarryPolicy, updateCarryPolicy, runRollover,
} from '../services';
import {
  Badge, Button, Card, CardBody, CardHeader, ConfirmDialog, EmptyState,
  FormField, Input, LoadError, Modal, PageHeader, Select, Skeleton, TableSkeleton, Textarea,
  useToast,
} from '../../../components/ui';

/* ---------- Helpers ---------- */

function getCurrentUser() {
  try {
    const raw = localStorage.getItem('hrm_user') || localStorage.getItem('user') || localStorage.getItem('currentUser');
    if (raw) return JSON.parse(raw);
  } catch { /* ignore */ }
  try {
    const token = localStorage.getItem('hrm_access_token') || localStorage.getItem('access_token') || localStorage.getItem('token');
    if (token) {
      const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
      return { id: payload.sub, role: payload.role };
    }
  } catch { /* ignore */ }
  return null;
}

const STATUS_META = {
  pending: { label: 'Chờ quản lý', tone: 'amber' },
  manager_approved: { label: 'Chờ HR', tone: 'blue' },
  approved: { label: 'Đã duyệt', tone: 'green' },
  rejected: { label: 'Từ chối', tone: 'red' },
  cancelled: { label: 'Đã huỷ', tone: 'slate' },
};

const StatusBadge = ({ status }) => {
  const m = STATUS_META[status] || { label: status || '—', tone: 'slate' };
  return <Badge tone={m.tone} dot>{m.label}</Badge>;
};

const fmtDate = (d) => (d ? new Date(`${String(d).slice(0, 10)}T00:00:00`).toLocaleDateString('vi-VN') : '—');
const errMsg = (e) => e?.response?.data?.error?.message || e?.message || 'Đã xảy ra lỗi, vui lòng thử lại.';
const errCode = (e) => e?.response?.data?.error?.code || '';
const toISODate = (d) => d.toISOString().slice(0, 10);

function countWorkdays(from, to) {
  if (!from || !to) return 0;
  let count = 0;
  const d = new Date(`${from}T00:00:00`);
  const end = new Date(`${to}T00:00:00`);
  if (Number.isNaN(d) || Number.isNaN(end) || d > end) return 0;
  while (d <= end) {
    const day = d.getDay();
    if (day !== 0 && day !== 6) count += 1;
    d.setDate(d.getDate() + 1);
  }
  return count;
}

function MonthNav({ cursor, onChange }) {
  const shift = (delta) => {
    const d = new Date(cursor.year, cursor.month - 1 + delta, 1);
    onChange({ month: d.getMonth() + 1, year: d.getFullYear() });
  };
  return (
    <div className="flex items-center gap-1.5">
      <Button type="button" variant="secondary" size="sm" onClick={() => shift(-1)} aria-label="Tháng trước">←</Button>
      <span className="min-w-24 text-center text-xs font-semibold text-zinc-800">Tháng {cursor.month}/{cursor.year}</span>
      <Button type="button" variant="secondary" size="sm" onClick={() => shift(1)} aria-label="Tháng sau">→</Button>
    </div>
  );
}

/* ---------- Trang chính ---------- */

export default function LeavePage() {
  const { user: authUser } = useAuth();
  const legacyUser = useMemo(getCurrentUser, []);
  const role = authUser?.role ?? legacyUser?.role;
  const toast = useToast();
  const isApprover = ['admin', 'hr', 'manager'].includes(role);
  const isHrAdmin = ['admin', 'hr'].includes(role);
  const hasProfile = Boolean(
    authUser?.employeeId ?? authUser?.employee_id ?? legacyUser?.employeeId ?? legacyUser?.employee_id,
  );
  const year = new Date().getFullYear();
  const now = new Date();
  const [cursor, setCursor] = useState({ month: now.getMonth() + 1, year: now.getFullYear() });
  const [error, setError] = useState('');

  /* --- Modal tạo đơn --- */
  const [createOpen, setCreateOpen] = useState(false);

  /* --- Số dư phép + loại nghỉ --- */
  const [types, setTypes] = useState([]);
  const [balances, setBalances] = useState([]);
  const loadBalances = useCallback(async () => {
    if (!hasProfile) return;
    try { setBalances(await getMyBalances(year)); } catch (e) { setError(errMsg(e)); }
  }, [year, hasProfile]);
  useEffect(() => {
    if (!hasProfile) return;
    getLeaveTypes().then(setTypes).catch((e) => setError(errMsg(e)));
    loadBalances();
  }, [loadBalances, hasProfile]);

  const balanceOf = (typeId) => balances.find((b) => String(b.leave_type_id) === String(typeId));

  /* --- Form tạo đơn --- */
  const [form, setForm] = useState({ leave_type_id: '', from_date: '', to_date: '', reason: '' });
  const [formErrors, setFormErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const formDays = useMemo(() => countWorkdays(form.from_date, form.to_date), [form]);
  const selectedType = types.find((t) => String(t.id) === String(form.leave_type_id));
  const selectedBalance = form.leave_type_id ? balanceOf(form.leave_type_id) : null;

  const validate = () => {
    const errs = {};
    const todayISO = toISODate(new Date());
    if (!form.leave_type_id) errs.leave_type_id = 'Vui lòng chọn loại nghỉ.';
    if (!form.from_date) errs.from_date = 'Vui lòng chọn ngày bắt đầu.';
    if (!form.to_date) errs.to_date = 'Vui lòng chọn ngày kết thúc.';
    if (form.from_date && form.from_date < todayISO) errs.from_date = 'Ngày bắt đầu không được ở quá khứ.';
    if (form.from_date && form.to_date && form.to_date < form.from_date) errs.to_date = 'Ngày kết thúc phải sau hoặc bằng ngày bắt đầu.';
    if (formDays === 0 && form.from_date && form.to_date && form.to_date >= form.from_date) {
      errs.to_date = 'Khoảng đã chọn không có ngày làm việc (T2–T6) nào.';
    }
    if (!form.reason.trim()) errs.reason = 'Vui lòng nhập lý do nghỉ.';
    if (selectedType?.paid && selectedBalance && formDays > (selectedBalance.remaining_days ?? Infinity)) {
      errs.from_date = `Số ngày xin nghỉ (${formDays}) vượt quá số dư phép còn lại (${selectedBalance.remaining_days} ngày).`;
    }
    setFormErrors(errs);
    return Object.keys(errs).length === 0;
  };

  /* --- Đơn của tôi --- */
  const [myRequests, setMyRequests] = useState([]);
  const [myLoading, setMyLoading] = useState(false);
  const loadMine = useCallback(async () => {
    if (!hasProfile) { setMyLoading(false); return; }
    setMyLoading(true);
    try {
      const res = await getMyRequests({ page: 1, limit: 50 });
      setMyRequests(Array.isArray(res) ? res : res.data || []);
    } catch (e) { setError(errMsg(e)); } finally { setMyLoading(false); }
  }, [hasProfile]);
  useEffect(() => { loadMine(); }, [loadMine]);

  const submit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    setSubmitting(true); setError('');
    try {
      await createRequest({
        leave_type_id: Number(form.leave_type_id),
        from_date: form.from_date, to_date: form.to_date, reason: form.reason.trim(),
      });
      toast.success('Đơn nghỉ đã được gửi và đang chờ quản lý duyệt.');
      setForm({ leave_type_id: '', from_date: '', to_date: '', reason: '' });
      setFormErrors({});
      setCreateOpen(false);
      loadMine(); loadBalances(); loadPending();
    } catch (err) { setError(errMsg(err)); } finally { setSubmitting(false); }
  };

  const [cancelTarget, setCancelTarget] = useState(null);
  const confirmCancel = async () => {
    const id = cancelTarget;
    setCancelTarget(null);
    if (id == null) return;
    setError('');
    try { await cancelRequest(id); toast.success('Đã huỷ đơn nghỉ.'); loadMine(); loadBalances(); }
    catch (err) { setError(errMsg(err)); }
  };

  /* --- Khu vực duyệt (Manager / HR / Admin) --- */
  const [pending, setPending] = useState([]);
  const [pendingLoading, setPendingLoading] = useState(false);
  const [pendingError, setPendingError] = useState('');
  const [pendingHidden, setPendingHidden] = useState(false);
  const [rejectingId, setRejectingId] = useState(null);
  const [rejectReason, setRejectReason] = useState('');
  const [decidingId, setDecidingId] = useState(null);

  const loadPending = useCallback(async () => {
    if (!isApprover) return;
    setPendingLoading(true);
    try {
      const res = await getPendingForMe({ page: 1, limit: 50 });
      setPending(Array.isArray(res) ? res : res.data || []);
      setPendingError('');
      setPendingHidden(false);
    } catch (e) {
      if (errCode(e) === 'NO_EMPLOYEE_PROFILE') {
        setPendingHidden(true);
        setPendingError('');
      } else {
        setPendingError(errMsg(e));
      }
    } finally { setPendingLoading(false); }
  }, [isApprover]);
  useEffect(() => { loadPending(); }, [loadPending]);

  const decide = async (id, action) => {
    if (action === 'reject' && !rejectReason.trim()) {
      setError('Vui lòng nhập lý do từ chối.'); return;
    }
    setDecidingId(id); setError('');
    try {
      const itemStatus = pending.find((r) => r.id === id)?.status;
      if (action === 'approve') await approveRequest(id, undefined, itemStatus);
      else await rejectRequest(id, rejectReason.trim(), itemStatus);
      toast.success(action === 'approve' ? 'Đã duyệt đơn.' : 'Đã từ chối đơn.');
      setRejectingId(null); setRejectReason('');
      loadPending(); loadMine(); loadCalendar(); loadBalances(); loadApproved();
    } catch (err) { setError(errMsg(err)); } finally { setDecidingId(null); }
  };

  /* --- Đơn đã duyệt (chỉ HR/Admin) --- */
  const [approved, setApproved] = useState([]);
  const [approvedLoading, setApprovedLoading] = useState(false);
  const [approvedError, setApprovedError] = useState('');
  const [cancelApprovedTarget, setCancelApprovedTarget] = useState(null);
  const [cancellingApprovedId, setCancellingApprovedId] = useState(null);

  const loadApproved = useCallback(async () => {
    if (!isHrAdmin) return;
    setApprovedLoading(true);
    try {
      const res = await api.get('/leave/requests', { params: { status: 'approved', page: 1, limit: 50 } });
      const body = res?.data ?? res;
      setApproved(Array.isArray(body) ? body : body?.data || []);
      setApprovedError('');
    } catch (e) { setApprovedError(errMsg(e)); }
    finally { setApprovedLoading(false); }
  }, [isHrAdmin]);
  useEffect(() => { loadApproved(); }, [loadApproved]);

  const confirmCancelApproved = async () => {
    const target = cancelApprovedTarget;
    setCancelApprovedTarget(null);
    if (!target) return;
    setCancellingApprovedId(target.id);
    setError('');
    try {
      await api.post(`/leave/requests/${target.id}/cancel-approved`);
      toast.success('Đã hủy đơn nghỉ đã duyệt. Ngày phép chưa tới đã được hoàn lại.');
      loadApproved(); loadMine(); loadCalendar(); loadBalances();
    } catch (err) { setError(errMsg(err)); }
    finally { setCancellingApprovedId(null); }
  };

  /* --- Chốt phép năm / cộng dồn (Admin / HR) --- */
  const [carryPolicy, setCarryPolicy] = useState(null);
  const [policyForm, setPolicyForm] = useState({ maxDays: '', expiryMmdd: '03-31' });
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [rolloverYear, setRolloverYear] = useState(year - 1);
  const [rolloverResult, setRolloverResult] = useState(null);
  const [rolloverConfirm, setRolloverConfirm] = useState(false);
  const [runningRollover, setRunningRollover] = useState(false);

  const loadCarryPolicy = useCallback(async () => {
    if (!isHrAdmin) return;
    try {
      const raw = await getCarryPolicy();
      const normalized = {
        maxDays: raw.maxDays ?? raw.max_days ?? '',
        expiryMmdd: raw.expiryMmdd ?? raw.expiry_mmdd ?? '',
      };
      setCarryPolicy(normalized);
      setPolicyForm({ maxDays: normalized.maxDays, expiryMmdd: normalized.expiryMmdd });
    } catch {
      setCarryPolicy(null);
    }
  }, [isHrAdmin]);
  useEffect(() => { loadCarryPolicy(); }, [loadCarryPolicy]);

  const savePolicy = async () => {
    const maxDays = Number(policyForm.maxDays);
    const expiryMmdd = String(policyForm.expiryMmdd || '').trim();
    if (!Number.isInteger(maxDays) || maxDays < 0) {
      setError('Số ngày cộng dồn tối đa phải là số nguyên không âm.');
      return;
    }
    if (!/^(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$/.test(expiryMmdd)) {
      setError('Hạn dùng phải có dạng MM-DD, ví dụ 03-31.');
      return;
    }
    setSavingPolicy(true); setError('');
    try {
      await updateCarryPolicy({ maxDays, expiryMmdd });
      setCarryPolicy({ maxDays, expiryMmdd });
      toast.success('Đã lưu chính sách cộng dồn phép.');
    } catch (err) { setError(errMsg(err)); }
    finally { setSavingPolicy(false); }
  };

  const confirmRollover = async () => {
    setRolloverConfirm(false);
    setRunningRollover(true); setError('');
    try {
      const raw = await runRollover(Number(rolloverYear));
      const body = raw?.data ?? raw ?? {};
      setRolloverResult({
        fromYear: body.fromYear ?? body.from_year ?? rolloverYear,
        toYear: body.toYear ?? body.to_year ?? Number(rolloverYear) + 1,
        employeesProcessed: body.employeesProcessed ?? body.employees_processed ?? 0,
        employeesCarried: body.employeesCarried ?? body.employees_carried ?? 0,
        totalCarriedDays: body.totalCarriedDays ?? body.total_carried_days ?? 0,
        skippedExisting: body.skippedExisting ?? body.skipped_existing ?? 0,
      });
      toast.success('Đã chốt phép năm.');
      loadBalances();
    } catch (err) { setError(errMsg(err)); }
    finally { setRunningRollover(false); }
  };

  /* --- Lịch nghỉ tháng --- */
  const [calendar, setCalendar] = useState([]);
  const [calendarError, setCalendarError] = useState('');
  const [calendarHidden, setCalendarHidden] = useState(false);
  const loadCalendar = useCallback(async () => {
    try {
      setCalendar(await getCalendar(cursor.month, cursor.year));
      setCalendarError('');
      setCalendarHidden(false);
    } catch (e) {
      setCalendar([]);
      if (errCode(e) === 'NO_EMPLOYEE_PROFILE') {
        setCalendarHidden(true);
        setCalendarError('');
      } else {
        setCalendarError(errMsg(e));
      }
    }
  }, [cursor]);
  useEffect(() => { loadCalendar(); }, [loadCalendar]);

  const calendarCells = useMemo(() => {
    const first = new Date(cursor.year, cursor.month - 1, 1);
    const daysInMonth = new Date(cursor.year, cursor.month, 0).getDate();
    const startOffset = (first.getDay() + 6) % 7;
    const cells = [];
    for (let i = 0; i < startOffset; i += 1) cells.push(null);
    for (let d = 1; d <= daysInMonth; d += 1) {
      const iso = toISODate(new Date(cursor.year, cursor.month - 1, d));
      const leaves = calendar.filter((lv) => lv.from_date <= iso && iso <= lv.to_date);
      cells.push({ day: d, iso, leaves });
    }
    return cells;
  }, [cursor, calendar]);

  const todayISO = toISODate(new Date());

  /* --- Danh sách tab theo quyền (gọn, không cuộn dài) --- */
  const tabs = useMemo(() => {
    const list = [];
    if (hasProfile) list.push({ id: 'mine', label: 'Đơn của tôi', count: myRequests.length });
    if (isApprover && !pendingHidden) {
      list.push({ id: 'pending', label: 'Chờ duyệt', count: pending.length, highlight: pending.length > 0 });
    }
    if (isHrAdmin) list.push({ id: 'approved', label: 'Đã duyệt', count: approved.length });
    if (!calendarHidden) list.push({ id: 'calendar', label: 'Lịch nghỉ' });
    if (isHrAdmin) list.push({ id: 'rollover', label: 'Chốt phép năm' });
    return list;
  }, [hasProfile, myRequests.length, isApprover, pendingHidden, pending.length, isHrAdmin, approved.length, calendarHidden]);

  const [activeTab, setActiveTab] = useState(() => (hasProfile ? 'mine' : isApprover ? 'pending' : 'calendar'));
  const currentTab = tabs.some((t) => t.id === activeTab) ? activeTab : (tabs[0]?.id || 'calendar');

  return (
    <div className="page-shell space-y-4">
      <PageHeader
        title="Nghỉ phép"
        subtitle="Duyệt 2 cấp (Quản lý → HR) · Số dư phép cập nhật ngay khi HR duyệt."
        actions={hasProfile ? (
          <Button type="button" variant="primary" size="sm" onClick={() => setCreateOpen(true)}>
            + Tạo đơn nghỉ
          </Button>
        ) : null}
      />

      {error && (
        <LoadError
          message={error}
          onRetry={() => { loadMine(); loadPending(); loadCalendar(); loadBalances(); loadApproved(); }}
        />
      )}

      {/* === Dải số dư phép gọn 1 hàng (khi có hồ sơ nhân viên) === */}
      {hasProfile && balances.length > 0 && (
        <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
          {balances.map((b) => {
            const total = b.total_days ?? b.totalDays ?? 0;
            const used = b.used_days ?? b.usedDays ?? 0;
            const remaining = b.remaining_days ?? b.remainingDays ?? Math.max(total - used, 0);
            const carried = b.carried_days ?? b.carriedDays ?? 0;
            return (
              <div
                key={b.leave_type_id}
                className="rounded-xl border border-zinc-200/80 bg-white px-3.5 py-2.5"
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span className="truncate text-xs font-medium text-zinc-500">
                    {b.leave_type_name || b.leave_typeName || b.name}
                  </span>
                  <span className="text-[11px] text-zinc-400 tnum">
                    {used}/{total} ngày
                  </span>
                </div>
                <div className="mt-1 flex items-baseline gap-1.5">
                  <span className="text-xl font-bold tracking-tight text-zinc-900 tnum">{remaining}</span>
                  <span className="text-xs text-zinc-500">ngày còn</span>
                  {carried > 0 && (
                    <span className="ml-auto rounded-md bg-brand-50 px-1.5 py-0.5 text-[10px] font-semibold text-brand-700">
                      +{carried} tồn
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* === Thanh Tab gọn gàng === */}
      {tabs.length > 0 && (
        <div className="flex flex-wrap items-center gap-1 rounded-xl border border-zinc-200/80 bg-zinc-100/70 p-1">
          {tabs.map((t) => {
            const active = currentTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${
                  active
                    ? 'bg-white text-zinc-900 shadow-xs ring-1 ring-zinc-200/80'
                    : 'text-zinc-600 hover:text-zinc-900'
                }`}
              >
                <span>{t.label}</span>
                {typeof t.count === 'number' && (
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold tnum ${
                      t.highlight
                        ? 'bg-amber-100 text-amber-800'
                        : active
                          ? 'bg-zinc-900 text-white'
                          : 'bg-zinc-200/80 text-zinc-600'
                    }`}
                  >
                    {t.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}

      {/* === TAB 1: ĐƠN CỦA TÔI === */}
      {currentTab === 'mine' && hasProfile && (
        <Card>
          <CardHeader
            title={`Đơn nghỉ của tôi (${year})`}
            actions={(
              <Button type="button" variant="secondary" size="sm" onClick={() => setCreateOpen(true)}>
                + Tạo đơn
              </Button>
            )}
          />
          {myLoading ? <TableSkeleton rows={4} cols={5} />
            : myRequests.length === 0 ? (
              <EmptyState
                title="Bạn chưa có đơn nghỉ nào."
                description="Bấm “+ Tạo đơn nghỉ” để gửi yêu cầu tới quản lý trực tiếp."
              />
            ) : (
              <div className="overflow-x-auto nice-scroll">
                <table className="ui-table min-w-[540px]">
                  <thead>
                    <tr>
                      <th className="ui-th">Loại nghỉ</th>
                      <th className="ui-th">Thời gian & lý do</th>
                      <th className="ui-th text-center">Ngày</th>
                      <th className="ui-th">Trạng thái</th>
                      <th className="ui-th" aria-label="Thao tác" />
                    </tr>
                  </thead>
                  <tbody>
                    {myRequests.map((r) => (
                      <tr key={r.id} className="ui-tr">
                        <td className="ui-td font-medium text-zinc-900">{r.leave_type_name || r.leave_type?.name || '—'}</td>
                        <td className="ui-td">
                          <span className="whitespace-nowrap text-zinc-800">{fmtDate(r.from_date)} → {fmtDate(r.to_date)}</span>
                          {r.reason && (
                            <p className="max-w-72 truncate text-xs text-zinc-400" title={r.reason}>{r.reason}</p>
                          )}
                        </td>
                        <td className="ui-td tnum text-center font-semibold text-zinc-900">{r.days_count ?? '—'}</td>
                        <td className="ui-td">
                          <StatusBadge status={r.status} />
                          {r.status === 'rejected' && (r.hr_decision || r.manager_decision) && (
                            <p className="mt-1 text-xs text-rose-700">Lý do: {r.hr_decision || r.manager_decision}</p>
                          )}
                        </td>
                        <td className="ui-td text-right">
                          {['pending', 'manager_approved'].includes(r.status) && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() => setCancelTarget(r.id)}
                              className="text-rose-700 ring-1 ring-inset ring-rose-200 hover:bg-rose-50"
                            >
                              Huỷ
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
        </Card>
      )}

      {/* === TAB 2: CHỜ TÔI DUYỆT === */}
      {currentTab === 'pending' && isApprover && !pendingHidden && (
        <Card>
          <CardHeader
            title={role === 'manager' ? 'Đơn chờ duyệt (cấp quản lý)' : 'Đơn chờ duyệt (cấp HR — duyệt cuối)'}
            actions={pending.length > 0 ? <Badge tone="amber" dot>{pending.length} đơn</Badge> : null}
          />
          {pendingLoading ? (
            <div className="space-y-2.5 p-4">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : pendingError && pending.length === 0 ? (
            <div className="p-4"><LoadError message={pendingError} onRetry={loadPending} /></div>
          ) : pending.length === 0 ? (
            <EmptyState title="Không có đơn nào đang chờ duyệt." description="Đơn mới thuộc phạm vi duyệt của bạn sẽ hiện tại đây." />
          ) : (
            <div className="divide-y divide-zinc-100">
              {pendingError && (
                <div className="p-4"><LoadError message={pendingError} onRetry={loadPending} /></div>
              )}
              {pending.map((r) => (
                <div key={r.id} className="px-4 py-3 transition-colors hover:bg-zinc-50/70">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-zinc-900">
                          {r.employee_name || r.employee?.full_name}
                        </span>
                        {(r.department_name || r.employee?.department_name) && (
                          <span className="text-xs text-zinc-400">· {r.department_name || r.employee?.department_name}</span>
                        )}
                        <StatusBadge status={r.status} />
                      </div>
                      <p className="mt-0.5 text-xs text-zinc-600">
                        <span className="font-medium text-zinc-800">{r.leave_type_name || 'Nghỉ phép'}</span>
                        {' · '}{fmtDate(r.from_date)} → {fmtDate(r.to_date)} ({r.days_count ?? '—'} ngày)
                        {r.reason ? ` · ${r.reason}` : ''}
                      </p>
                    </div>
                    <div className="flex shrink-0 gap-1.5">
                      <Button type="button" variant="primary" size="sm" loading={decidingId === r.id} onClick={() => decide(r.id, 'approve')}>
                        Duyệt
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={decidingId === r.id}
                        onClick={() => { setRejectingId(rejectingId === r.id ? null : r.id); setRejectReason(''); }}
                        className="text-rose-700 ring-1 ring-inset ring-rose-200 hover:bg-rose-50"
                      >
                        Từ chối
                      </Button>
                    </div>
                  </div>
                  {rejectingId === r.id && (
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      <Input
                        value={rejectReason}
                        onChange={(e) => setRejectReason(e.target.value)}
                        placeholder="Nhập lý do từ chối (bắt buộc)"
                        className="min-w-60 flex-1"
                      />
                      <Button type="button" variant="danger" size="sm" loading={decidingId === r.id} onClick={() => decide(r.id, 'reject')}>
                        Xác nhận từ chối
                      </Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* === TAB 3: ĐƠN ĐÃ DUYỆT (HR/Admin — dạng bảng gọn) === */}
      {currentTab === 'approved' && isHrAdmin && (
        <Card>
          <CardHeader
            title="Đơn đã duyệt toàn công ty"
            subtitle="Hủy đơn chỉ hoàn lại số ngày phép của các ngày chưa tới."
            actions={approved.length > 0 ? <Badge tone="green" dot>{approved.length} đơn</Badge> : null}
          />
          {approvedLoading ? <TableSkeleton rows={4} cols={5} />
            : approvedError && approved.length === 0 ? (
              <div className="p-4"><LoadError message={approvedError} onRetry={loadApproved} /></div>
            ) : approved.length === 0 ? (
              <EmptyState title="Chưa có đơn nghỉ nào đã duyệt." />
            ) : (
              <div className="overflow-x-auto nice-scroll">
                <table className="ui-table min-w-[580px]">
                  <thead>
                    <tr>
                      <th className="ui-th">Nhân viên</th>
                      <th className="ui-th">Loại & thời gian</th>
                      <th className="ui-th text-center">Ngày</th>
                      <th className="ui-th">Lý do</th>
                      <th className="ui-th" aria-label="Thao tác" />
                    </tr>
                  </thead>
                  <tbody>
                    {approved.map((r) => (
                      <tr key={r.id} className="ui-tr">
                        <td className="ui-td">
                          <div className="font-medium text-zinc-900">{r.employee_name || r.employee?.full_name}</div>
                          <div className="text-xs text-zinc-400">{r.department_name || r.employee?.department_name || ''}</div>
                        </td>
                        <td className="ui-td whitespace-nowrap">
                          <div className="text-xs font-medium text-zinc-800">{r.leave_type_name || '—'}</div>
                          <div className="text-xs text-zinc-500">{fmtDate(r.from_date)} → {fmtDate(r.to_date)}</div>
                        </td>
                        <td className="ui-td tnum text-center font-semibold text-zinc-900">{r.days_count ?? '—'}</td>
                        <td className="ui-td max-w-60 truncate text-xs text-zinc-500" title={r.reason}>{r.reason || '—'}</td>
                        <td className="ui-td text-right">
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            loading={cancellingApprovedId === r.id}
                            onClick={() => setCancelApprovedTarget(r)}
                            className="text-rose-700 ring-1 ring-inset ring-rose-200 hover:bg-rose-50"
                          >
                            Hủy đơn
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
        </Card>
      )}

      {/* === TAB 4: LỊCH NGHỈ THÁNG === */}
      {currentTab === 'calendar' && !calendarHidden && (
        <Card>
          <CardHeader
            title="Lịch nghỉ đã duyệt trong tháng"
            actions={<MonthNav cursor={cursor} onChange={setCursor} />}
          />
          <CardBody className="p-3 sm:p-4">
            {calendarError && (
              <LoadError message={calendarError} onRetry={loadCalendar} className="mb-3" />
            )}
            <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-zinc-500">
              {['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'].map((d) => <div key={d} className="py-1">{d}</div>)}
            </div>
            <div className="grid grid-cols-7 gap-1">
              {calendarCells.map((cell, i) => (
                <div
                  key={i}
                  className={`min-h-[60px] rounded-lg p-1.5 text-left transition-colors ${
                    !cell
                      ? 'bg-transparent'
                      : cell.iso === todayISO
                        ? 'border border-brand-400 bg-brand-50/70'
                        : 'border border-zinc-100 bg-zinc-50/60 hover:bg-zinc-100/70'
                  }`}
                >
                  {cell && (
                    <>
                      <p className={`text-[11px] font-semibold tnum ${cell.iso === todayISO ? 'text-brand-700' : 'text-zinc-500'}`}>
                        {cell.day}
                      </p>
                      <div className="mt-0.5 space-y-0.5">
                        {cell.leaves.slice(0, 2).map((lv) => (
                          <p
                            key={lv.id}
                            title={`${lv.employee_name} — ${lv.leave_type_name || ''}`}
                            className="truncate rounded bg-brand-50 px-1 py-0.5 text-[10px] font-medium text-brand-800"
                          >
                            {lv.employee_name}
                          </p>
                        ))}
                        {cell.leaves.length > 2 && (
                          <p className="px-1 text-[10px] font-medium text-zinc-400">+{cell.leaves.length - 2} người</p>
                        )}
                      </div>
                    </>
                  )}
                </div>
              ))}
            </div>
          </CardBody>
        </Card>
      )}

      {/* === TAB 5: CHỐT PHÉP NĂM & CHÍNH SÁCH (HR/Admin — 2 cột gọn) === */}
      {currentTab === 'rollover' && isHrAdmin && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader
              title="Chốt phép năm (cộng dồn)"
              subtitle="Chuyển phép thừa sang năm sau. Chạy lại cùng năm không tạo trùng."
            />
            <CardBody className="space-y-3">
              <div className="flex flex-wrap items-end gap-2.5">
                <FormField label="Năm cần chốt" className="w-36">
                  <Select value={rolloverYear} onChange={(e) => setRolloverYear(Number(e.target.value))}>
                    {[year - 2, year - 1, year].map((y) => (
                      <option key={y} value={y}>{y}</option>
                    ))}
                  </Select>
                </FormField>
                <Button type="button" variant="primary" loading={runningRollover} onClick={() => setRolloverConfirm(true)}>
                  {runningRollover ? 'Đang chốt…' : `Chốt phép ${rolloverYear}`}
                </Button>
              </div>
              <p className="text-xs text-zinc-500">
                {`Tối đa ${(carryPolicy?.maxDays ?? policyForm.maxDays) || '—'} ngày sang năm ${Number(rolloverYear) + 1}${(carryPolicy?.expiryMmdd || policyForm.expiryMmdd) ? ` (hạn ${carryPolicy?.expiryMmdd || policyForm.expiryMmdd}/${Number(rolloverYear) + 1})` : ''}; vượt mức sẽ hết hiệu lực.`}
              </p>
              {rolloverResult && (
                <div className="rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2.5 text-xs text-zinc-700">
                  <p className="font-semibold text-zinc-900">
                    Kết quả {rolloverResult.fromYear} → {rolloverResult.toYear}
                  </p>
                  <p className="mt-0.5">
                    Xử lý {rolloverResult.employeesProcessed} NV · {rolloverResult.employeesCarried} người cộng dồn ({rolloverResult.totalCarriedDays} ngày)
                    {rolloverResult.skippedExisting > 0 ? ` · bỏ qua ${rolloverResult.skippedExisting} đã chốt` : ''}.
                  </p>
                </div>
              )}
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Chính sách cộng dồn"
              subtitle="Áp dụng cho các đợt chốt phép năm tiếp theo."
            />
            <CardBody>
              <div className="flex flex-wrap items-end gap-3">
                <FormField label="Tối đa (ngày)" className="w-36">
                  <Input
                    type="number"
                    min={0}
                    step={1}
                    value={policyForm.maxDays}
                    onChange={(e) => setPolicyForm({ ...policyForm, maxDays: e.target.value })}
                  />
                </FormField>
                <FormField label="Hạn dùng (MM-DD)" className="w-40">
                  <Input
                    value={policyForm.expiryMmdd}
                    placeholder="03-31"
                    onChange={(e) => setPolicyForm({ ...policyForm, expiryMmdd: e.target.value })}
                  />
                </FormField>
                <Button type="button" variant="secondary" loading={savingPolicy} onClick={savePolicy}>
                  Lưu chính sách
                </Button>
              </div>
              <p className="mt-2 text-xs text-zinc-400">Ví dụ: 03-31 nghĩa là phép tồn hết hạn ngày 31/03 năm sau.</p>
            </CardBody>
          </Card>
        </div>
      )}

      {/* === MODAL TẠO ĐƠN NGHỈ === */}
      {hasProfile && (
        <Modal
          open={createOpen}
          onClose={() => setCreateOpen(false)}
          title="Tạo đơn nghỉ mới"
          subtitle="Đơn sẽ gửi tới quản lý trực tiếp trước khi chuyển HR duyệt."
          size="md"
        >
          <form onSubmit={submit} className="space-y-3.5" noValidate>
            <FormField
              label="Loại nghỉ"
              error={formErrors.leave_type_id}
              hint={selectedBalance ? `Còn ${selectedBalance.remaining_days} ngày.` : undefined}
            >
              <Select value={form.leave_type_id} onChange={(e) => setForm({ ...form, leave_type_id: e.target.value })}>
                <option value="">— Chọn loại nghỉ —</option>
                {types.map((t) => <option key={t.id} value={t.id}>{t.name}{t.paid ? '' : ' (không lương)'}</option>)}
              </Select>
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Từ ngày" error={formErrors.from_date}>
                <Input type="date" value={form.from_date} onChange={(e) => setForm({ ...form, from_date: e.target.value })} />
              </FormField>
              <FormField label="Đến ngày" error={formErrors.to_date}>
                <Input type="date" value={form.to_date} onChange={(e) => setForm({ ...form, to_date: e.target.value })} />
              </FormField>
            </div>
            {formDays > 0 && (
              <p className="rounded-lg bg-brand-50 px-3 py-2 text-xs font-medium text-brand-700">
                Số ngày làm việc xin nghỉ: <b>{formDays}</b> ngày
              </p>
            )}
            <FormField label="Lý do" error={formErrors.reason}>
              <Textarea
                rows={3}
                value={form.reason}
                onChange={(e) => setForm({ ...form, reason: e.target.value })}
                placeholder="Ví dụ: Nghỉ phép năm giải quyết việc gia đình"
              />
            </FormField>
            <div className="flex items-center justify-end gap-2 pt-1">
              <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>Đóng</Button>
              <Button type="submit" variant="primary" loading={submitting}>
                {submitting ? 'Đang gửi…' : 'Gửi đơn nghỉ'}
              </Button>
            </div>
          </form>
        </Modal>
      )}

      <ConfirmDialog
        open={rolloverConfirm}
        title={`Chốt phép năm ${rolloverYear}`}
        description={`Chốt phép năm ${rolloverYear}: phép thừa của mỗi nhân viên được cộng tối đa ${(carryPolicy?.maxDays ?? policyForm.maxDays) || '—'} ngày sang năm ${Number(rolloverYear) + 1}, số ngày vượt giới hạn sẽ mất. Đã chốt rồi thì chạy lại không tạo trùng.`}
        confirmLabel="Chốt phép năm"
        onConfirm={confirmRollover}
        onCancel={() => setRolloverConfirm(false)}
      />
      <ConfirmDialog
        open={cancelTarget != null}
        title="Huỷ đơn nghỉ"
        description="Huỷ đơn nghỉ này? Đơn đã huỷ sẽ không còn được xét duyệt nữa."
        confirmLabel="Huỷ đơn"
        danger
        onConfirm={confirmCancel}
        onCancel={() => setCancelTarget(null)}
      />
      <ConfirmDialog
        open={cancelApprovedTarget != null}
        title="Hủy đơn nghỉ đã duyệt"
        description={cancelApprovedTarget
          ? `Hủy đơn nghỉ đã duyệt của ${cancelApprovedTarget.employee_name || cancelApprovedTarget.employee?.full_name || 'nhân viên'} (${fmtDate(cancelApprovedTarget.from_date)} → ${fmtDate(cancelApprovedTarget.to_date)})? Hệ thống chỉ hoàn lại số ngày phép của các ngày chưa tới; các ngày đã qua giữ nguyên.`
          : ''}
        confirmLabel="Hủy đơn"
        danger
        onConfirm={confirmCancelApproved}
        onCancel={() => setCancelApprovedTarget(null)}
      />
    </div>
  );
}
