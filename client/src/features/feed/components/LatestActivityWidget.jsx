import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Card, CardHeader, Skeleton } from '../../../components/ui';
import { Icon } from '../../../components/icons.jsx';
import { ACTIVITY_ICON_NAMES, getActivity, timeAgo } from '../services';

export default function LatestActivityWidget({ embedded = false }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['feed', 'activity-latest'],
    queryFn: () => getActivity({ limit: 5 }),
    staleTime: 60_000,
    retry: 1,
  });

  if (isError) {
    return embedded ? (
      <p className="px-4 py-6 text-center text-xs text-zinc-400">Không tải được hoạt động gần đây.</p>
    ) : null;
  }

  const items = Array.isArray(data) ? data : [];

  const body = isLoading ? (
    <div className="space-y-2.5 px-4 py-3" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} className="h-9 w-full rounded-lg" />
      ))}
    </div>
  ) : items.length > 0 ? (
    <ul className="nice-scroll max-h-[212px] divide-y divide-zinc-100 overflow-y-auto">
      {items.map((item, idx) => (
        <li key={`${item.type}-${item.at || idx}-${idx}`}>
          <Link
            to={item.link || '/feed'}
            className="flex items-start gap-2.5 px-4 py-2.5 transition-colors hover:bg-zinc-50/80"
          >
            <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-600">
              <Icon name={ACTIVITY_ICON_NAMES[item.type] || 'bell'} size={14} />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-xs font-medium text-zinc-800">
                {item.text}
              </span>
              <span className="mt-0.5 block text-[11px] text-zinc-400">
                {timeAgo(item.at)}
              </span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  ) : (
    <p className="px-4 py-6 text-center text-xs text-zinc-400">
      Chưa có hoạt động nào gần đây.
    </p>
  );

  if (embedded) return body;

  return (
    <section className="mt-4">
      <Card>
        <CardHeader
          title="Hoạt động mới nhất"
          subtitle="Diễn biến gần đây trên toàn công ty"
          actions={
            <Link
              to="/feed"
              className="text-xs font-medium text-teal-700 transition-colors hover:text-teal-800"
            >
              Xem bảng tin →
            </Link>
          }
        />
        {body}
      </Card>
    </section>
  );
}
