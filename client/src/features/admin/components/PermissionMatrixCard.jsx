import { useCallback, useEffect, useMemo, useState } from 'react';
import { Check, Lock, RotateCcw, Save, ShieldCheck } from 'lucide-react';
import {
  getPermissionsMatrix,
  savePermissionsMatrix,
  resetPermissionsMatrix,
  friendlyError,
} from '../services';
import { Alert, Badge, Button, Card, CardHeader, TableSkeleton } from '../../../components/ui';

export default function PermissionMatrixCard() {
  const [roles, setRoles] = useState([]);
  const [catalog, setCatalog] = useState([]);
  const [matrix, setMatrix] = useState({});
  const [savedSnapshot, setSavedSnapshot] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await getPermissionsMatrix();
      setRoles(data?.roles || []);
      setCatalog(data?.catalog || []);
      const m = data?.matrix || {};
      setMatrix(m);
      setSavedSnapshot(JSON.stringify(m));
    } catch (err) {
      setError(friendlyError(err, 'Không tải được ma trận phân quyền.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const groups = useMemo(() => {
    const map = new Map();
    for (const item of catalog) {
      const g = item.group || 'Khác';
      if (!map.has(g)) map.set(g, []);
      map.get(g).push(item);
    }
    return Array.from(map.entries());
  }, [catalog]);

  const dirty = useMemo(() => JSON.stringify(matrix) !== savedSnapshot, [matrix, savedSnapshot]);

  const togglePerm = (roleKey, permKey) => {
    if (roleKey === 'admin' || permKey === 'system.admin') return;
    setNotice('');
    setMatrix((prev) => {
      const cur = new Set(prev[roleKey] || []);
      if (cur.has(permKey)) cur.delete(permKey);
      else cur.add(permKey);
      return { ...prev, [roleKey]: Array.from(cur).sort() };
    });
  };

  const handleSave = async () => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const data = await savePermissionsMatrix(matrix);
      const next = data?.matrix || matrix;
      setMatrix(next);
      setSavedSnapshot(JSON.stringify(next));
      setNotice('Đã lưu ma trận phân quyền. Quyền mới có hiệu lực ngay lập tức trên toàn hệ thống & Kora AI.');
    } catch (err) {
      setError(friendlyError(err, 'Lưu phân quyền thất bại.'));
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const data = await resetPermissionsMatrix();
      const next = data?.matrix || {};
      setMatrix(next);
      setSavedSnapshot(JSON.stringify(next));
      setNotice('Đã khôi phục ma trận phân quyền về cấu hình mặc định chuẩn doanh nghiệp.');
    } catch (err) {
      setError(friendlyError(err, 'Khôi phục phân quyền thất bại.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title="Ma trận phân quyền chi tiết (RBAC)"
        subtitle="Bật/tắt từng quyền cụ thể cho HR, Trưởng phòng và Nhân viên. Thay đổi áp dụng ngay vào API & Kora AI."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="secondary" size="sm" disabled={saving || loading} onClick={handleReset}>
              <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
              Mặc định
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              loading={saving}
              disabled={!dirty || loading}
              onClick={handleSave}
            >
              <Save className="mr-1.5 h-3.5 w-3.5" />
              {dirty ? 'Lưu thay đổi' : 'Đã đồng bộ'}
            </Button>
          </div>
        }
      />

      {(error || notice) && (
        <div className="space-y-2 border-b border-zinc-100 px-5 py-3">
          {error && <Alert tone="error">{error}</Alert>}
          {notice && <Alert tone="success">{notice}</Alert>}
        </div>
      )}

      {loading ? (
        <TableSkeleton rows={8} cols={5} />
      ) : (
        <div className="overflow-x-auto nice-scroll">
          <table className="ui-table min-w-[680px]">
            <thead>
              <tr>
                <th className="ui-th w-[44%]">Quyền hạn chức năng</th>
                {roles.map((r) => (
                  <th key={r.key} className="ui-th text-center">
                    <div className="inline-flex items-center gap-1">
                      <span>{r.label}</span>
                      {r.locked && <Lock className="h-3 w-3 text-zinc-400" />}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {groups.map(([groupName, items]) => (
                <GroupRows
                  key={groupName}
                  groupName={groupName}
                  items={items}
                  roles={roles}
                  matrix={matrix}
                  onToggle={togglePerm}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-zinc-100 bg-[#FAF9F6] px-5 py-2.5 text-xs text-zinc-500">
        <span className="inline-flex items-center gap-1.5">
          <ShieldCheck className="h-4 w-4 text-teal-700" />
          Mọi thay đổi phân quyền đều được ghi vết vào AuditLog và có hiệu lực tức thời.
        </span>
        <Badge tone="teal">{catalog.length} quyền · {roles.length} vai trò</Badge>
      </div>
    </Card>
  );
}

function GroupRows({ groupName, items, roles, matrix, onToggle }) {
  return (
    <>
      <tr className="bg-zinc-50/90">
        <td
          colSpan={roles.length + 1}
          className="px-4 py-2 text-[11px] font-bold uppercase tracking-wider text-zinc-500"
        >
          {groupName}
        </td>
      </tr>
      {items.map((perm) => (
        <tr key={perm.key} className="ui-tr">
          <td className="ui-td">
            <div className="text-sm font-medium text-zinc-900">{perm.label}</div>
            <div className="font-mono text-[11px] text-zinc-400">{perm.key}</div>
          </td>
          {roles.map((r) => {
            const granted = (matrix[r.key] || []).includes(perm.key);
            const locked = r.locked || perm.key === 'system.admin';
            return (
              <td key={r.key} className="ui-td text-center">
                <button
                  type="button"
                  disabled={locked}
                  onClick={() => onToggle(r.key, perm.key)}
                  aria-label={`${perm.label} — ${r.label}`}
                  className={`inline-flex h-6 w-6 items-center justify-center rounded-md border transition-all ${
                    granted
                      ? locked
                        ? 'border-zinc-300 bg-zinc-200 text-zinc-600'
                        : 'border-teal-700 bg-teal-700 text-white hover:bg-teal-800'
                      : locked
                        ? 'border-zinc-200 bg-zinc-100 text-transparent'
                        : 'border-zinc-300 bg-white text-transparent hover:border-teal-600'
                  }`}
                >
                  <Check className="h-3.5 w-3.5" />
                </button>
              </td>
            );
          })}
        </tr>
      ))}
    </>
  );
}
