import React, { useEffect, useState } from 'react';
import { ClipboardList } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, EmptyState, Skeleton, statusTone } from '../components/ui';

export default function AuditLogsPage() {
  const { toast } = useToast();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);

  const loadLogs = () => {
    setLoading(true);
    const p = new URLSearchParams({ page: String(page), page_size: '25' });
    if (action.trim()) p.set('action', action.trim());
    if (statusFilter) p.set('status', statusFilter);
    apiFetch(`/api/admin/audit-logs?${p.toString()}`)
      .then(setData)
      .catch((e) => toast('Failed to load audit logs', 'error', e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadLogs();
  }, [page, statusFilter]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Security & Audit Logs</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Immutable trail of authentication attempts, payroll modifications, approvals, anomaly reviews, ML runs, and exports
        </p>
      </div>

      <Card className="p-3.5 flex flex-wrap items-center gap-2.5 text-xs">
        <input
          type="text"
          placeholder="Filter by action (e.g. LOGIN, PAYROLL, ANOMALY)..."
          value={action}
          onChange={(e) => setAction(e.target.value)}
          className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 min-w-[260px]"
        />
        <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
          <option value="">All Outcomes</option>
          <option value="success">Success</option>
          <option value="failure">Failure</option>
          <option value="denied">Denied (RBAC)</option>
        </select>
        <Button size="sm" variant="outline" onClick={() => { setPage(1); loadLogs(); }}>Apply Filter</Button>
      </Card>

      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-5 space-y-2.5">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-9" />)}</div>
        ) : !data?.items?.length ? (
          <EmptyState icon={ClipboardList} title="No audit events found" description="Try clearing your filter criteria." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 border-b border-slate-200/80 dark:border-slate-800">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Timestamp</th>
                    <th className="px-4 py-3 font-semibold">User</th>
                    <th className="px-4 py-3 font-semibold">Action</th>
                    <th className="px-4 py-3 font-semibold">Resource</th>
                    <th className="px-4 py-3 font-semibold">IP</th>
                    <th className="px-4 py-3 font-semibold">Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.items.map((l: any) => (
                    <tr key={l.id}>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">{new Date(l.created_at).toLocaleString()}</td>
                      <td className="px-4 py-2.5">
                        <p className="font-medium">{l.user_email}</p>
                        <p className="text-[11px] text-slate-400">{l.user_role}</p>
                      </td>
                      <td className="px-4 py-2.5 font-mono font-semibold">{l.action}</td>
                      <td className="px-4 py-2.5">{l.resource_type} {l.resource_id ? `(${l.resource_id})` : ''}</td>
                      <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500">{l.ip_address}</td>
                      <td className="px-4 py-2.5"><Badge tone={statusTone(l.status)}>{l.status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="px-4 py-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
              <span>Page {data.page} of {data.total_pages} ({data.total} events)</span>
              <div className="flex gap-1.5">
                <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                <Button size="sm" variant="outline" disabled={page >= data.total_pages} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
