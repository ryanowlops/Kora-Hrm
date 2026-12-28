import { useCallback, useEffect, useState } from 'react';
import {
  Alert,
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  PageHeader,
  Skeleton,
} from '../../../components/ui';
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../services';

// ============================================================
// Trung tâm thông báo — route "/notifications" — Design v4
// - Toàn bộ thông báo của người dùng hiện tại, mới nhất trước.
// - Mục chưa đọc: nền brand-50 nhẹ + chấm brand-600; bấm vào một
//   mục sẽ đánh dấu đã đọc ngay (PATCH qua notificationsApi).
// - Nút "Đánh dấu tất cả đã đọc" ở header trang.
// ============================================================

function formatDateTime(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function errorMessage(error, fallback) {
  return error?.response?.data?.error?.message || fallback;
}

export default function NotificationsPage() {
  const [items, setItems] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [markingAll, setMarkingAll] = useState(false);
  const [filter, setFilter] = useState('all');

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const { items: rows, unreadCount: count } = await fetchNotifications();
      setItems(Array.isArray(rows) ? rows : []);
      setUnreadCount(count || 0);
    } catch (error) {
      setLoadError(errorMessage(error, 'Không tải được danh sách thông báo.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleMarkRead = async (item) => {
    if (item.isRead) return;
    // Cập nhật lạc quan để giao diện phản hồi ngay.
    setItems((prev) => prev.map((n) => (n.id === item.id ? { ...n, isRead: true } : n)));
    setUnreadCount((prev) => Math.max(0, prev - 1));
    try {
      await markNotificationRead(item.id);
    } catch {
      // Nếu lỗi, tải lại để đồng bộ trạng thái thật từ server.
      load();
    }
  };

  const handleMarkAll = async () => {
    setMarkingAll(true);
    try {
      await markAllNotificationsRead();
      setItems((prev) => prev.map((n) => ({ ...n, isRead: true })));
      setUnreadCount(0);
    } catch (error) {
      setLoadError(errorMessage(error, 'Không đánh dấu được tất cả thông báo.'));
    } finally {
      setMarkingAll(false);
    }
  };

  return (
    <div className="page-shell">
      <PageHeader
        title="Thông báo"
        subtitle={
          unreadCount > 0 ? `Bạn có ${unreadCount} thông báo chưa đọc.` : 'Tất cả thông báo của bạn ở một nơi.'
        }
        actions={
          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-lg border border-zinc-200/90 bg-zinc-50 p-0.5 text-xs">
              {[
                { id: 'all', label: `Tất cả (${items.length})` },
                { id: 'unread', label: `Chưa đọc (${unreadCount})` },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setFilter(t.id)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                    filter === t.id ? 'bg-white text-zinc-950 shadow-card' : 'text-zinc-500 hover:text-zinc-900'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={handleMarkAll}
              disabled={markingAll || unreadCount === 0}
            >
              {markingAll ? 'Đang đánh dấu...' : 'Đọc tất cả'}
            </Button>
          </div>
        }
      />

      {loading ? (
        <Card aria-hidden="true">
          <div className="divide-y divide-gray-100 px-5">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="py-4">
                <Skeleton className="h-4 w-64 max-w-full" />
                <Skeleton className="mt-2 h-3.5 w-96 max-w-full" />
              </div>
            ))}
          </div>
        </Card>
      ) : loadError ? (
        <Card>
          <CardBody className="py-5">
            <Alert tone="error">{loadError}</Alert>
            <Button variant="secondary" size="sm" className="mt-4" onClick={load}>
              Thử lại
            </Button>
          </CardBody>
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState
            title="Chưa có thông báo nào"
            description="Khi có thông báo mới — duyệt phép, chốt lương, thông báo công ty — chúng sẽ hiện ở đây."
          />
        </Card>
      ) : (
        <Card>
          <ul className="divide-y divide-zinc-100">
            {(filter === 'unread' ? items.filter((n) => !n.isRead) : items).map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => handleMarkRead(item)}
                  className={`flex w-full items-start gap-2.5 px-4 py-3 text-left transition-colors ${
                    item.isRead ? 'bg-white hover:bg-zinc-50/70' : 'bg-teal-50/40 hover:bg-teal-50/70'
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
                      item.isRead ? 'bg-transparent' : 'bg-teal-600'
                    }`}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                      <span
                        className={`text-[13.5px] text-zinc-950 ${item.isRead ? 'font-medium' : 'font-semibold'}`}
                      >
                        {item.title}
                      </span>
                      {!item.isRead ? (
                        <Badge tone="teal" dot>
                          Mới
                        </Badge>
                      ) : null}
                      <span className="ml-auto shrink-0 text-[11.5px] tabular-nums text-zinc-400">
                        {formatDateTime(item.createdAt)}
                      </span>
                    </span>
                    {item.content ? (
                      <span className="mt-0.5 block text-[13px] leading-relaxed text-zinc-500">
                        {item.content}
                      </span>
                    ) : null}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
