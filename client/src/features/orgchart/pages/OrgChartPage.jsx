import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Building2,
  ChevronDown,
  ChevronRight,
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
        isManager ? 'border-brand-200/90' : 'border-gray-200/90'
      } ${compact ? 'w-full p-3.5' : 'w-[244px] p-3.5'}`}
    >
      {/* Dải màu định danh phòng ban ở đỉnh thẻ */}
      <span className={`absolute inset-x-0 top-0 h-1 ${palette.top}`} aria-hidden="true" />

      <div className="flex items-start gap-3 pt-0.5">
        <div className="relative shrink-0">
          {employee.avatar_url ? (
            <img
              src={employee.avatar_url}
              alt={employee.full_name}
              className="h-11 w-11 rounded-xl object-cover ring-2 ring-gray-100"
            />
          ) : (
            <span
              className={`flex h-11 w-11 items-center justify-center rounded-xl text-xs font-bold shadow-sm ${
                isManager ? palette.avatar : 'bg-gray-100 text-gray-700 ring-1 ring-inset ring-gray-200'
              }`}
            >
              {initials(employee.full_name)}
            </span>
          )}
          {isManager && (
            <span
              className="absolute -right-1 -top-1 flex h-5 w-5 items-center justify-center rounded-full bg-amber-400 text-slate-950 ring-2 ring-white"
              title="Trưởng phòng / Quản lý"
            >
              <Crown className="h-3 w-3" />
            </span>
          )}
        </div>

        <div className="min-w-0 flex-1">
          <div className="truncate text-[13.5px] font-semibold text-gray-900 group-hover:text-brand-700">
            {employee.full_name}
          </div>
          <div className="mt-0.5 truncate text-xs font-medium text-gray-500">
            {positionTitle}
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="rounded-md bg-gray-100 px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-gray-600">
              {employee.code}
            </span>
            {isManager && (
              <span className={`rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold ring-1 ring-inset ${palette.soft}`}>
                Trưởng phòng
              </span>
            )}
            {directCount > 0 && (
              <span className="rounded-md bg-slate-900 px-1.5 py-0.5 text-[10.5px] font-semibold text-white">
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
function TreeBranch({ employee, palette, context }) {
  const { childrenOf, positionTitleOf, managerIds, onOpen } = context;
  const children = childrenOf.get(employee.id) ?? [];
  const [expanded, setExpanded] = useState(true);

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
            className="-mt-2.5 z-10 inline-flex h-5 items-center gap-0.5 rounded-full border border-gray-200 bg-white px-2 text-[10px] font-semibold text-gray-600 shadow-sm transition hover:border-brand-400 hover:text-brand-700"
            title={expanded ? 'Thu gọn nhánh' : 'Mở rộng nhánh'}
          >
            {expanded ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
            {children.length}
          </button>
        )}
      </div>

      {children.length > 0 && expanded && (
        <div className="flex flex-col items-center">
          {/* Đường dọc nối từ node cha xuống thanh ngang */}
          <div className="h-6 w-px bg-slate-300" />
          <div className="relative flex items-start justify-center gap-5">
            {children.map((child, idx) => {
              const isOnly = children.length === 1;
              const isFirst = idx === 0;
              const isLast = idx === children.length - 1;
              return (
                <div key={child.id} className="relative flex flex-col items-center pt-5">
                  {/* Đường ngang nối các node con */}
                  {!isOnly && (
                    <div
                      className={`absolute top-0 h-px bg-slate-300 ${
                        isFirst ? 'left-1/2 right-0' : isLast ? 'left-0 right-1/2' : 'inset-x-0'
                      }`}
                    />
                  )}
                  {/* Đường dọc xuống từng node con */}
                  <div className="absolute top-0 left-1/2 h-5 w-px -translate-x-1/2 bg-slate-300" />
                  <TreeBranch employee={child} palette={palette} context={context} />
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

/* --------------------- Main Enterprise OrgChartPage --------------------- */
export default function OrgChartPage() {
  const navigate = useNavigate();
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [positions, setPositions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [viewMode, setViewMode] = useState('tree'); // 'tree' | 'matrix'
  const [search, setSearch] = useState('');
  const [selectedDept, setSelectedDept] = useState('all');
  const [zoom, setZoom] = useState(100);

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

  const childrenOf = useMemo(() => {
    const visibleIds = new Set(filteredEmployees.map((e) => e.id));
    const map = new Map();
    filteredEmployees.forEach((emp) => {
      if (emp.manager_id && visibleIds.has(emp.manager_id) && emp.manager_id !== emp.id) {
        if (!map.has(emp.manager_id)) map.set(emp.manager_id, []);
        map.get(emp.manager_id).push(emp);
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
    <div className="page-shell">
      <PageHeader
        eyebrow="Cơ cấu doanh nghiệp"
        title="Sơ đồ tổ chức"
        subtitle="Trực quan hoá cấu trúc phòng ban, cấp quản lý và quan hệ báo cáo toàn công ty. Bấm vào từng nhân sự để xem hồ sơ chi tiết."
        actions={
          <div className="inline-flex rounded-xl border border-gray-200 bg-white p-1 shadow-card">
            <button
              type="button"
              onClick={() => setViewMode('tree')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                viewMode === 'tree'
                  ? 'bg-[#0B1324] text-white shadow-sm'
                  : 'text-gray-600 hover:text-gray-900'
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
                  ? 'bg-[#0B1324] text-white shadow-sm'
                  : 'text-gray-600 hover:text-gray-900'
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" />
              Ma trận phòng ban
            </button>
          </div>
        }
      />

      {/* Hàng 4 KPI điều hành */}
      <section className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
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

      {/* Thanh bộ lọc + điều khiển Zoom */}
      <Card className="mb-6 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-1 flex-wrap items-center gap-2.5">
            <div className="relative min-w-[220px] flex-1 max-w-sm">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm nhân viên, mã NV, chức vụ..."
                className="ui-input pl-9"
              />
            </div>

            <select
              value={selectedDept}
              onChange={(e) => setSelectedDept(e.target.value)}
              className="ui-select w-auto min-w-[190px]"
              aria-label="Lọc theo phòng ban"
            >
              <option value="all">Tất cả phòng ban ({departments.length})</option>
              {departments.map((d) => (
                <option key={d.id} value={String(d.id)}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>

          {viewMode === 'tree' && (
            <div className="flex items-center gap-1.5 rounded-xl border border-gray-200 bg-gray-50 p-1">
              <button
                type="button"
                onClick={() => setZoom((z) => Math.max(65, z - 10))}
                className="flex h-7 w-7 items-center justify-center rounded-lg text-gray-600 hover:bg-white hover:text-gray-900"
                title="Thu nhỏ"
              >
                <Minus className="h-3.5 w-3.5" />
              </button>
              <span className="min-w-[44px] text-center text-xs font-semibold tabular-nums text-gray-700">
                {zoom}%
              </span>
              <button
                type="button"
                onClick={() => setZoom((z) => Math.min(125, z + 10))}
                className="flex h-7 w-7 items-center justify-center rounded-lg text-gray-600 hover:bg-white hover:text-gray-900"
                title="Phóng to"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setZoom(100)}
                className="flex h-7 w-7 items-center justify-center rounded-lg text-gray-500 hover:bg-white hover:text-gray-900"
                title="Mặc định 100%"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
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
            icon={<Building2 className="h-7 w-7 text-gray-400" />}
            title="Không tìm thấy nhân sự phù hợp"
            description="Thử xoá bộ lọc tìm kiếm hoặc thêm nhân viên vào phòng ban."
          />
        </Card>
      ) : viewMode === 'tree' ? (
        /* ==================== CHẾ ĐỘ SƠ ĐỒ CÂY TRỰC QUAN ==================== */
        <div className="overflow-x-auto rounded-2xl border border-gray-200/90 bg-[radial-gradient(#cbd5e1_1px,transparent_1px)] [background-size:20px_20px] bg-white p-8 shadow-card">
          <div
            className="mx-auto flex w-max min-w-full flex-col items-center transition-transform duration-150 origin-top"
            style={{ transform: `scale(${zoom / 100})` }}
          >
            {/* Node gốc Công ty */}
            <div className="relative flex items-center gap-3.5 rounded-xl border border-zinc-800 bg-[#141413] px-5 py-3.5 text-white shadow-lift">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-white/10 text-zinc-100">
                <Building2 className="h-5 w-5" />
              </div>
              <div>
                <div className="text-[10.5px] font-medium uppercase tracking-widest text-zinc-400">
                  Ban Điều Hành
                </div>
                <div className="text-sm font-semibold tracking-tight">Kora Enterprise</div>
                <div className="mt-0.5 text-xs text-zinc-400">
                  {filteredEmployees.length} nhân sự · {groups.length} phòng ban
                </div>
              </div>
            </div>

            {/* Đường nối từ Ban Điều Hành xuống các Khối/Phòng ban */}
            <div className="h-8 w-px bg-slate-300" />

            <div className="relative flex items-start justify-center gap-8">
              {groups.map((group, idx) => {
                const isOnly = groups.length === 1;
                const isFirst = idx === 0;
                const isLast = idx === groups.length - 1;
                return (
                  <div key={group.key} className="relative flex flex-col items-center pt-6">
                    {!isOnly && (
                      <div
                        className={`absolute top-0 h-px bg-slate-300 ${
                          isFirst ? 'left-1/2 right-0' : isLast ? 'left-0 right-1/2' : 'inset-x-0'
                        }`}
                      />
                    )}
                    <div className="absolute top-0 left-1/2 h-6 w-px -translate-x-1/2 bg-slate-300" />

                    {/* Header Khối / Phòng ban */}
                    <div className="flex items-center gap-2.5 rounded-xl border border-gray-200 bg-white px-4 py-2.5 shadow-card">
                      <span className={`h-2.5 w-2.5 rounded-full ${group.palette.dot}`} />
                      <span className="text-sm font-bold text-gray-900">{group.name}</span>
                      <Badge tone="slate">{group.members.length}</Badge>
                    </div>

                    <div className="h-6 w-px bg-slate-300" />

                    {/* Nhánh nhân sự trong phòng ban */}
                    <div className="flex items-start justify-center gap-5">
                      {group.roots.map((root) => (
                        <TreeBranch
                          key={root.id}
                          employee={root}
                          palette={group.palette}
                          context={context}
                        />
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        /* ==================== CHẾ ĐỘ MA TRẬN PHÒNG BAN ==================== */
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {groups.map((group) => {
            const pct = employees.length
              ? Math.round((group.members.length / employees.length) * 100)
              : 0;
            return (
              <Card key={group.key} className="overflow-hidden">
                <div className={`h-1.5 w-full ${group.palette.top}`} />
                <div className="flex items-center justify-between gap-3 border-b border-gray-100 px-5 py-4">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <h3 className="truncate text-[15px] font-bold text-gray-900">
                        {group.name}
                      </h3>
                      <Badge tone="blue">{group.members.length} nhân sự</Badge>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2">
                      <div className="h-1.5 w-28 overflow-hidden rounded-full bg-gray-100">
                        <div
                          className={`h-full rounded-full ${group.palette.top}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <span className="text-[11.5px] font-medium text-gray-500">
                        {pct}% tổng nhân sự
                      </span>
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-1 gap-3 p-4 sm:grid-cols-2">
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
