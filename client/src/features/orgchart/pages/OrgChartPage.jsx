import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Building2,
  ChevronDown,
  ChevronRight,
  Crosshair,
  Crown,
  GitFork,
  LayoutGrid,
  Minus,
  Plus,
  RotateCcw,
  Search,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  PageHeader,
  Select,
  Skeleton,
  StatCard,
} from '../../../components/ui';
import { getEmployees, parseApiError } from '../../employees/services';
import { getDepartments, getPositions } from '../../departments/services';
import { initials } from '../../../lib/format';

/* Bảng màu doanh nghiệp cho từng phòng ban */
const DEPT_PALETTE = [
  { top: 'bg-zinc-900', soft: 'bg-zinc-100 text-zinc-800 ring-zinc-200', dot: 'bg-zinc-900', avatar: 'bg-zinc-900 text-white' },
  { top: 'bg-teal-700', soft: 'bg-teal-50 text-teal-800 ring-teal-200', dot: 'bg-teal-700', avatar: 'bg-teal-700 text-white' },
  { top: 'bg-slate-600', soft: 'bg-slate-100 text-slate-700 ring-slate-200', dot: 'bg-slate-600', avatar: 'bg-slate-700 text-white' },
  { top: 'bg-amber-700', soft: 'bg-amber-50 text-amber-800 ring-amber-200', dot: 'bg-amber-700', avatar: 'bg-amber-700 text-white' },
  { top: 'bg-emerald-700', soft: 'bg-emerald-50 text-emerald-800 ring-emerald-200', dot: 'bg-emerald-700', avatar: 'bg-emerald-700 text-white' },
  { top: 'bg-stone-600', soft: 'bg-stone-100 text-stone-700 ring-stone-200', dot: 'bg-stone-600', avatar: 'bg-stone-700 text-white' },
];

async function fetchAllEmployees() {
  const all = [];
  let page = 1;
  let totalPages = 1;
  do {
    const { items, meta } = await getEmployees({
      page,
      limit: 100,
      sortBy: 'full_name',
      sortOrder: 'asc',
    });
    all.push(...items);
    totalPages = meta?.totalPages ?? 1;
    page += 1;
  } while (page <= totalPages);
  return all;
}

/* --------------------- Executive Employee Card --------------------- */
function OrgEmployeeCard({ employee, positionTitle, isManager, directCount, palette, onOpen, compact = false }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(employee.id)}
      className={`group relative overflow-hidden rounded-2xl border bg-white text-left shadow-card transition-all duration-150 hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-lift focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-brand-600/20 ${
        isManager ? 'border-brand-200/90' : 'border-zinc-200/90'
      } ${compact ? 'w-full p-3' : 'w-[228px] p-3'}`}
    >
      <span className={`absolute inset-x-0 top-0 h-1 ${palette.top}`} aria-hidden="true" />

      <div className="flex items-start gap-2.5 pt-0.5">
        <div className="relative shrink-0">
          {employee.avatar_url ? (
            <img
              src={employee.avatar_url}
              alt={employee.full_name}
              className="h-10 w-10 rounded-xl object-cover ring-2 ring-zinc-100"
            />
          ) : (
            <span
              className={`flex h-10 w-10 items-center justify-center rounded-xl text-xs font-bold shadow-xs ${
                isManager ? palette.avatar : 'bg-zinc-100 text-zinc-700 ring-1 ring-inset ring-zinc-200'
              }`}
            >
              {initials(employee.full_name)}
            </span>
          )}
          {isManager && (
            <span
              className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amber-400 text-slate-950 ring-2 ring-white"
              title="Trưởng phòng / Quản lý"
            >
              <Crown className="h-2.5 w-2.5" />
            </span>
          )}
        </div>

        <div className="min-w-0 flex-1">
          <div className="truncate text-[13px] font-semibold text-zinc-900 group-hover:text-brand-700">
            {employee.full_name}
          </div>
          <div className="mt-0.5 truncate text-[11.5px] font-medium text-zinc-500" title={positionTitle}>
            {positionTitle}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-1">
            <span className="rounded-md bg-zinc-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-zinc-600">
              {employee.code}
            </span>
            {isManager && (
              <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${palette.soft}`}>
                Trưởng phòng
              </span>
            )}
            {directCount > 0 && (
              <span className="rounded-md bg-zinc-900 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                {directCount} trực thuộc
              </span>
            )}
          </div>
        </div>
      </div>
    </button>
  );
}

/* --------------------- Top-Down Visual Tree Branch --------------------- */
function TreeBranch({ employee, palette, context, depth = 0 }) {
  const { childrenOf, positionTitleOf, managerIds, onOpen } = context;
  const children = childrenOf.get(employee.id) ?? [];
  const [expanded, setExpanded] = useState(depth < 1);

  // Tách nhánh có cấp dưới (vẽ dạng cây) và nhân sự lá (gom lưới 2 cột gọn thay vì dàn ngang 14.000px)
  const branchChildren = children.filter((c) => (childrenOf.get(c.id)?.length ?? 0) > 0);
  const leafChildren = children.filter((c) => (childrenOf.get(c.id)?.length ?? 0) === 0);

  return (
    <div className="flex flex-col items-center">
      <div className="relative flex flex-col items-center">
        <OrgEmployeeCard
          employee={employee}
          positionTitle={positionTitleOf(employee)}
          isManager={managerIds.has(employee.id)}
          directCount={children.length}
          palette={palette}
          onOpen={onOpen}
        />
        {children.length > 0 && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              setExpanded((v) => !v);
            }}
            className="-mt-2.5 z-10 inline-flex h-5 items-center gap-0.5 rounded-full border border-zinc-200 bg-white px-2 text-[10px] font-semibold text-zinc-600 shadow-xs transition hover:border-brand-500 hover:text-brand-700"
            title={expanded ? 'Thu gọn nhánh' : 'Mở rộng nhánh'}
          >
            {expanded ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
            {children.length}
          </button>
        )}
      </div>

      {children.length > 0 && expanded && (
        <div className="flex flex-col items-center">
          <div className="h-5 w-px bg-zinc-300" />

          {/* Các nhóm có cấp dưới tiếp tục phân nhánh */}
          {branchChildren.length > 0 && (
            <div className="relative flex items-start justify-center gap-5">
              {branchChildren.map((child, idx) => {
                const isOnly = branchChildren.length === 1;
                const isFirst = idx === 0;
                const isLast = idx === branchChildren.length - 1;
                return (
                  <div key={child.id} className="relative flex flex-col items-center pt-5">
                    {!isOnly && (
                      <div
                        className={`absolute top-0 h-px bg-zinc-300 ${
                          isFirst ? 'left-1/2 right-0' : isLast ? 'left-0 right-1/2' : 'inset-x-0'
                        }`}
                      />
                    )}
                    <div className="absolute top-0 left-1/2 h-5 w-px -translate-x-1/2 bg-zinc-300" />
                    <TreeBranch employee={child} palette={palette} context={context} depth={depth + 1} />
                  </div>
                );
              })}
            </div>
          )}

          {/* Nhân sự trực thuộc không có cấp dưới: xếp gọn thành lưới 1-2 cột để tránh tràn ngang */}
          {leafChildren.length > 0 && (
            <div
              className={`${branchChildren.length > 0 ? 'mt-4' : ''} rounded-2xl border border-zinc-200/80 bg-zinc-50/75 p-2.5`}
            >
              <div
                className={`grid gap-2.5 ${
                  leafChildren.length === 1 ? 'grid-cols-1' : 'grid-cols-2'
                }`}
              >
                {leafChildren.map((leaf) => (
                  <OrgEmployeeCard
                    key={leaf.id}
                    employee={leaf}
                    positionTitle={positionTitleOf(leaf)}
                    isManager={managerIds.has(leaf.id)}
                    directCount={0}
                    palette={palette}
                    onOpen={onOpen}
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* --------------------- Main Enterprise OrgChartPage --------------------- */
export default function OrgChartPage() {
  const navigate = useNavigate();
  const canvasRef = useRef(null);
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [positions, setPositions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [viewMode, setViewMode] = useState('tree'); // 'tree' | 'matrix'
  const [search, setSearch] = useState('');
  const [selectedDept, setSelectedDept] = useState('all');
  const [zoom, setZoom] = useState(100);
  const [openDepts, setOpenDepts] = useState({});

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [allEmployees, deptResult, posResult] = await Promise.all([
        fetchAllEmployees(),
        getDepartments({ limit: 100 }),
        getPositions({ limit: 200 }).catch(() => ({ items: [] })),
      ]);
      setEmployees(allEmployees.filter((e) => e.status !== 'resigned'));
      setDepartments(deptResult.items);
      setPositions(posResult.items);
    } catch (err) {
      setError(parseApiError(err, 'Không tải được dữ liệu sơ đồ tổ chức.').message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const positionTitleOf = useCallback(
    (emp) =>
      emp.position?.title ||
      emp.position_title ||
      positions.find((p) => p.id === emp.position_id)?.title ||
      'Chuyên viên',
    [positions],
  );

  const managerIds = useMemo(
    () => new Set(departments.map((d) => d.manager_id ?? d.manager?.id).filter(Boolean)),
    [departments],
  );

  // Lọc theo ô tìm kiếm & phòng ban
  const filteredEmployees = useMemo(() => {
    const q = search.trim().toLowerCase();
    return employees.filter((emp) => {
      if (selectedDept !== 'all' && String(emp.department_id ?? 'none') !== selectedDept) {
        return false;
      }
      if (!q) return true;
      const hay = `${emp.full_name || ''} ${emp.code || ''} ${positionTitleOf(emp)}`.toLowerCase();
      return hay.includes(q);
    });
  }, [employees, selectedDept, search, positionTitleOf]);

  // Chặn rò rỉ xuyên phòng ban: chỉ nối manager -> nhân viên TRONG CÙNG PHÒNG BAN
  // để mỗi nhân sự xuất hiện đúng 1 lần duy nhất, khớp tuyệt đối với badge số lượng.
  const childrenOf = useMemo(() => {
    const byId = new Map(filteredEmployees.map((e) => [e.id, e]));
    const map = new Map();
    filteredEmployees.forEach((emp) => {
      const mgr = emp.manager_id ? byId.get(emp.manager_id) : null;
      if (
        mgr &&
        mgr.id !== emp.id &&
        (mgr.department_id ?? 'none') === (emp.department_id ?? 'none')
      ) {
        if (!map.has(mgr.id)) map.set(mgr.id, []);
        map.get(mgr.id).push(emp);
      }
    });
    return map;
  }, [filteredEmployees]);

  const groups = useMemo(() => {
    const byDept = new Map();
    filteredEmployees.forEach((emp) => {
      const key = emp.department_id ?? 'none';
      if (!byDept.has(key)) byDept.set(key, []);
      byDept.get(key).push(emp);
    });
    const ordered = [];
    departments.forEach((dept, idx) => {
      const members = byDept.get(dept.id) ?? [];
      if (members.length === 0) return;
      const memberIds = new Set(members.map((e) => e.id));
      const deptManagerId = dept.manager_id ?? dept.manager?.id;
      const roots = members.filter(
        (emp) => emp.id === deptManagerId || !memberIds.has(emp.manager_id),
      );
      ordered.push({
        key: `dept-${dept.id}`,
        id: String(dept.id),
        name: dept.name,
        code: dept.code,
        members,
        roots,
        palette: DEPT_PALETTE[idx % DEPT_PALETTE.length],
      });
    });
    const noDept = byDept.get('none') ?? [];
    if (noDept.length > 0) {
      const memberIds = new Set(noDept.map((e) => e.id));
      ordered.push({
        key: 'dept-none',
        id: 'none',
        name: 'Chưa phân phòng ban',
        members: noDept,
        roots: noDept.filter((emp) => !memberIds.has(emp.manager_id)),
        palette: DEPT_PALETTE[DEPT_PALETTE.length - 1],
      });
    }
    return ordered;
  }, [filteredEmployees, departments]);

  // Tự căn giữa thanh cuộn ngang mỗi khi dữ liệu hoặc phòng ban đổi -> không bao giờ thấy khung trống!
  const centerCanvas = useCallback(() => {
    const el = canvasRef.current;
    if (!el) return;
    requestAnimationFrame(() => {
      el.scrollLeft = Math.max(0, (el.scrollWidth - el.clientWidth) / 2);
    });
  }, []);

  useEffect(() => {
    if (!loading && viewMode === 'tree') {
      centerCanvas();
    }
  }, [loading, viewMode, selectedDept, search, openDepts, groups.length, centerCanvas]);

  const isDeptExpanded = (groupKey) => {
    if (search.trim() || selectedDept !== 'all') return true;
    return Boolean(openDepts[groupKey]);
  };

  const toggleDept = (groupKey) => {
    setOpenDepts((prev) => ({ ...prev, [groupKey]: !prev[groupKey] }));
  };

  const expandAllDepts = () => {
    const next = {};
    groups.forEach((g) => { next[g.key] = true; });
    setOpenDepts(next);
  };

  const collapseAllDepts = () => {
    setOpenDepts({});
  };

  const avgPerDept = departments.length
    ? (employees.length / departments.length).toFixed(1)
    : '0';

  const context = {
    childrenOf,
    positionTitleOf,
    managerIds,
    onOpen: (id) => navigate(`/employees/${id}`),
  };

  return (
    <div className="page-shell pb-20">
      <PageHeader
        eyebrow="Cơ cấu doanh nghiệp"
        title="Sơ đồ tổ chức"
        subtitle="Bấm vào từng phòng ban để mở nhánh nhân sự, hoặc bấm vào thẻ nhân viên để xem hồ sơ chi tiết."
        actions={
          <div className="inline-flex rounded-xl border border-zinc-200 bg-white p-1 shadow-card">
            <button
              type="button"
              onClick={() => setViewMode('tree')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                viewMode === 'tree'
                  ? 'bg-zinc-900 text-white shadow-xs'
                  : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              <GitFork className="h-3.5 w-3.5" />
              Sơ đồ cây
            </button>
            <button
              type="button"
              onClick={() => setViewMode('matrix')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                viewMode === 'matrix'
                  ? 'bg-zinc-900 text-white shadow-xs'
                  : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              Ma trận phòng ban
            </button>
          </div>
        }
      />

      {/* Hàng 4 KPI điều hành */}
      <section className="mb-5 grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard
          icon={<Users className="h-5 w-5" />}
          label="Tổng nhân sự hoạt động"
          value={employees.length}
          sub="Đang làm việc trên toàn hệ thống"
          tone="blue"
        />
        <StatCard
          icon={<Building2 className="h-5 w-5" />}
          label="Khối & Phòng ban"
          value={departments.length}
          sub="Đơn vị trực thuộc công ty"
          tone="teal"
        />
        <StatCard
          icon={<Crown className="h-5 w-5" />}
          label="Cấp quản lý / Trưởng phòng"
          value={managerIds.size}
          sub="Nhân sự phụ trách điều hành đơn vị"
          tone="amber"
        />
        <StatCard
          icon={<UserCheck className="h-5 w-5" />}
          label="Quy mô trung bình"
          value={`${avgPerDept} NV`}
          sub="Nhân sự trung bình mỗi phòng ban"
          tone="violet"
        />
      </section>

      {/* Thanh bộ lọc + điều khiển Zoom & Căn giữa */}
      <Card className="mb-5 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-1 flex-wrap items-center gap-2.5">
            <div className="relative min-w-[220px] flex-1 max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm nhân viên, mã NV, chức vụ..."
                className="ui-input pl-9"
              />
            </div>

            <Select
              value={selectedDept}
              onChange={(e) => setSelectedDept(e.target.value)}
              className="!w-auto min-w-[190px]"
              aria-label="Lọc theo phòng ban"
            >
              <option value="all">Tất cả phòng ban ({departments.length})</option>
              {departments.map((d) => (
                <option key={d.id} value={String(d.id)}>
                  {d.name}
                </option>
              ))}
            </Select>
          </div>

          {viewMode === 'tree' && (
            <div className="flex flex-wrap items-center gap-2">
              {selectedDept === 'all' && !search.trim() && (
                <div className="inline-flex items-center gap-1">
                  <Button type="button" variant="secondary" size="sm" onClick={expandAllDepts}>
                    Mở tất cả
                  </Button>
                  <Button type="button" variant="secondary" size="sm" onClick={collapseAllDepts}>
                    Thu gọn
                  </Button>
                </div>
              )}

              <div className="flex items-center gap-1 rounded-xl border border-zinc-200 bg-zinc-50 p-1">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(65, z - 10))}
                  className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-600 hover:bg-white hover:text-zinc-900"
                  title="Thu nhỏ"
                >
                  <Minus className="h-3.5 w-3.5" />
                </button>
                <span className="min-w-[42px] text-center text-xs font-semibold tabular-nums text-zinc-700">
                  {zoom}%
                </span>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(125, z + 10))}
                  className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-600 hover:bg-white hover:text-zinc-900"
                  title="Phóng to"
                >
                  <Plus className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => { setZoom(100); centerCanvas(); }}
                  className="flex h-7 w-7 items-center justify-center rounded-lg text-zinc-500 hover:bg-white hover:text-zinc-900"
                  title="Mặc định 100% & căn giữa"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={centerCanvas}
                  className="flex h-7 w-7 items-center justify-center rounded-lg text-teal-700 hover:bg-white"
                  title="Căn giữa sơ đồ"
                >
                  <Crosshair className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>
      </Card>

      {error && (
        <Alert tone="error" className="mb-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>{error}</span>
            <Button variant="secondary" size="sm" onClick={load}>
              Thử lại
            </Button>
          </div>
        </Alert>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-52 rounded-2xl" />
          ))}
        </div>
      ) : groups.length === 0 ? (
        <Card className="p-10">
          <EmptyState
            icon={<Building2 className="h-7 w-7 text-zinc-400" />}
            title="Không tìm thấy nhân sự phù hợp"
            description="Thử xoá bộ lọc tìm kiếm hoặc thêm nhân viên vào phòng ban."
          />
        </Card>
      ) : viewMode === 'tree' ? (
        /* ==================== CHẾ ĐỘ SƠ ĐỒ CÂY TRỰC QUAN ==================== */
        <div
          ref={canvasRef}
          className="nice-scroll overflow-x-auto rounded-2xl border border-zinc-200/90 bg-[radial-gradient(#d4d4d8_1px,transparent_1px)] [background-size:20px_20px] bg-white p-6 shadow-card"
        >
          <div
            className="mx-auto flex w-max min-w-full flex-col items-center transition-transform duration-150 origin-top"
            style={{ transform: `scale(${zoom / 100})` }}
          >
            {/* Node gốc Công ty */}
            <div className="relative flex items-center gap-3.5 rounded-xl border border-zinc-800 bg-[#18181B] px-5 py-3 text-white shadow-lift">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-white/10 text-teal-300">
                <Building2 className="h-5 w-5" />
              </div>
              <div>
                <div className="text-[10px] font-semibold uppercase tracking-widest text-teal-300">
                  Ban Điều Hành
                </div>
                <div className="text-sm font-semibold tracking-tight">Kora Enterprise</div>
                <div className="mt-0.5 text-xs text-zinc-400">
                  {filteredEmployees.length} nhân sự · {groups.length} phòng ban
                </div>
              </div>
            </div>

            <div className="h-7 w-px bg-zinc-300" />

            <div className="relative flex items-start justify-center">
              {groups.map((group, idx) => {
                const isOnly = groups.length === 1;
                const isFirst = idx === 0;
                const isLast = idx === groups.length - 1;
                const expanded = isDeptExpanded(group.key);
                const rootBranches = group.roots.filter((r) => (childrenOf.get(r.id)?.length ?? 0) > 0);
                const rootLeaves = group.roots.filter((r) => (childrenOf.get(r.id)?.length ?? 0) === 0);

                return (
                  <div key={group.key} className="relative flex flex-col items-center px-2.5 pt-5">
                    {!isOnly && (
                      <div
                        className={`absolute top-0 h-px bg-zinc-300 ${
                          isFirst ? 'left-1/2 right-0' : isLast ? 'left-0 right-1/2' : 'inset-x-0'
                        }`}
                      />
                    )}
                    <div className="absolute top-0 left-1/2 h-5 w-px -translate-x-1/2 bg-zinc-300" />

                    {/* Header Phòng ban — bấm để mở/thu gọn nhanh */}
                    <button
                      type="button"
                      onClick={() => toggleDept(group.key)}
                      className={`group flex min-w-[168px] items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left shadow-card transition-all ${
                        expanded
                          ? 'border-zinc-900 bg-zinc-900 text-white'
                          : 'border-zinc-200 bg-white text-zinc-900 hover:border-teal-600'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${expanded ? 'bg-teal-400' : group.palette.dot}`} />
                        <span className="text-xs font-bold">{group.name}</span>
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span
                          className={`rounded-full px-1.5 py-0.5 text-[10.5px] font-semibold tabular-nums ${
                            expanded ? 'bg-white/15 text-white' : 'bg-zinc-100 text-zinc-700'
                          }`}
                        >
                          {group.members.length}
                        </span>
                        {expanded ? (
                          <ChevronDown className="h-3.5 w-3.5 opacity-80" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5 opacity-60" />
                        )}
                      </span>
                    </button>

                    {expanded && (
                      <>
                        <div className="h-5 w-px bg-zinc-300" />

                        <div className="flex flex-col items-center gap-3">
                          {rootBranches.length > 0 && (
                            <div className="flex items-start justify-center gap-4">
                              {rootBranches.map((root) => (
                                <TreeBranch
                                  key={root.id}
                                  employee={root}
                                  palette={group.palette}
                                  context={context}
                                />
                              ))}
                            </div>
                          )}

                          {rootLeaves.length > 0 && (
                            <div className="rounded-2xl border border-zinc-200/80 bg-zinc-50/75 p-2.5">
                              <div
                                className={`grid gap-2.5 ${
                                  rootLeaves.length === 1 ? 'grid-cols-1' : 'grid-cols-2'
                                }`}
                              >
                                {rootLeaves.map((emp) => (
                                  <OrgEmployeeCard
                                    key={emp.id}
                                    employee={emp}
                                    positionTitle={positionTitleOf(emp)}
                                    isManager={managerIds.has(emp.id)}
                                    directCount={0}
                                    palette={group.palette}
                                    onOpen={(id) => navigate(`/employees/${id}`)}
                                  />
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        /* ==================== CHẾ ĐỘ MA TRẬN PHÒNG BAN ==================== */
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {groups.map((group) => {
            const pct = employees.length
              ? Math.round((group.members.length / employees.length) * 100)
              : 0;
            return (
              <Card key={group.key} className="overflow-hidden">
                <div className={`h-1.5 w-full ${group.palette.top}`} />
                <div className="flex items-center justify-between gap-3 border-b border-zinc-100 px-5 py-3.5">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <h3 className="truncate text-[15px] font-bold text-zinc-900">
                        {group.name}
                      </h3>
                      <Badge tone="teal">{group.members.length} nhân sự</Badge>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2">
                      <div className="h-1.5 w-28 overflow-hidden rounded-full bg-zinc-100">
                        <div
                          className={`h-full rounded-full ${group.palette.top}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <span className="text-[11.5px] font-medium text-zinc-500">
                        {pct}% tổng nhân sự
                      </span>
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-2.5 p-4 sm:grid-cols-2">
                  {group.members.map((emp) => (
                    <OrgEmployeeCard
                      key={emp.id}
                      employee={emp}
                      positionTitle={positionTitleOf(emp)}
                      isManager={managerIds.has(emp.id)}
                      directCount={(childrenOf.get(emp.id) ?? []).length}
                      palette={group.palette}
                      onOpen={(id) => navigate(`/employees/${id}`)}
                      compact
                    />
                  ))}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
