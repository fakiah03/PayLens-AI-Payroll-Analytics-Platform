import React, { useEffect, useState } from 'react';
import { Download } from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from 'recharts';
import { apiFetch, downloadFile } from '../lib/api';
import { formatCompactMYR, formatMYR, formatPercent } from '../lib/format';
import { useToast } from '../context/ToastContext';
import { Button, Card, Skeleton } from '../components/ui';

export default function AnalyticsPage() {
  const { toast } = useToast();
  const [data, setData] = useState<any>(null);
  const [departments, setDepartments] = useState<any[]>([]);
  const [deptId, setDeptId] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiFetch<any[]>('/api/employees/departments').then(setDepartments).catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    const q = deptId ? `?department_id=${deptId}` : '';
    apiFetch(`/api/analytics/overview${q}`)
      .then(setData)
      .catch((e) => toast('Failed to load analytics', 'error', e.message))
      .finally(() => setLoading(false));
  }, [deptId]);

  if (loading && !data) return <Skeleton className="h-96" />;

  const s = data?.summary || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Advanced Payroll Analytics</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Growth rates, budget variance, overtime trends, compensation structure, and ML anomaly performance
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select value={deptId} onChange={(e) => setDeptId(e.target.value)} className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5">
            <option value="">All Departments</option>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <Button
            size="sm"
            variant="outline"
            onClick={() => downloadFile('/api/reports/export/department_cost?format=xlsx', 'paylens_analytics_department.xlsx').catch((e) => toast('Export failed', 'error', e.message))}
          >
            <Download className="h-3.5 w-3.5" /> Export Excel
          </Button>
        </div>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="p-4">
          <p className="text-xs text-slate-500">YoY Payroll Growth</p>
          <p className="text-2xl font-bold text-[#6366F1] mt-1">{formatPercent(s.yoy_growth_pct)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">12-month comparison</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Processing Error / Flag Rate</p>
          <p className="text-2xl font-bold text-amber-600 mt-1">{s.processing_error_rate_pct ?? 0}%</p>
          <p className="text-[11px] text-slate-400 mt-0.5">{s.total_anomalies} of {s.total_records_analysed?.toLocaleString()} records</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Anomaly Resolution Rate</p>
          <p className="text-2xl font-bold text-emerald-600 mt-1">{s.anomaly_resolution_rate_pct ?? 0}%</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Resolved or marked false positive</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Anomaly Model F1-Score</p>
          <p className="text-2xl font-bold text-[#8B5CF6] mt-1">{s.model_f1 != null ? `${(s.model_f1 * 100).toFixed(1)}%` : '—'}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Precision {s.model_precision != null ? `${(s.model_precision * 100).toFixed(1)}%` : '—'} · Recall {s.model_recall != null ? `${(s.model_recall * 100).toFixed(1)}%` : '—'}</p>
        </Card>
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Payroll Growth Rate (MoM %)</h3>
          <p className="text-xs text-slate-500 mb-4">Month-over-month percentage change highlighting festive bonus peaks</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data?.growth_series || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => `${v}%`} tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v: any) => `${v}%`} />
                <ReferenceLine y={0} stroke="#94A3B8" strokeDasharray="3 3" />
                <Line type="monotone" dataKey="growth_rate_pct" name="MoM Growth %" stroke="#6366F1" strokeWidth={2} dot={{ r: 2.5 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Monthly Overtime Expenditure</h3>
          <p className="text-xs text-slate-500 mb-4">Seasonal overtime pay trajectory across 24 months</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data?.overtime_trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={72} />
                <Tooltip formatter={(v: any) => formatMYR(v)} />
                <Area type="monotone" dataKey="overtime_pay" name="Overtime Pay" stroke="#F59E0B" fill="#F59E0B" fillOpacity={0.18} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Compensation Component Breakdown</h3>
          <p className="text-xs text-slate-500 mb-4">Basic salary, allowances, overtime, and bonuses over time</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(data?.compensation_trends || []).slice(-12)}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={72} />
                <Tooltip formatter={(v: any) => formatMYR(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="basic" stackId="a" name="Basic" fill="#6366F1" />
                <Bar dataKey="allowances" stackId="a" name="Allowances" fill="#8B5CF6" />
                <Bar dataKey="overtime" stackId="a" name="Overtime" fill="#F59E0B" />
                <Bar dataKey="bonuses" stackId="a" name="Bonuses" fill="#10B981" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Average Salary by Department</h3>
          <p className="text-xs text-slate-500 mb-4">Mean basic salary per department ({data?.latest_period})</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.department_analytics || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={72} />
                <Tooltip formatter={(v: any) => formatMYR(v)} />
                <Bar dataKey="avg_salary" name="Avg Basic Salary" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Budget Variance Table */}
      <Card className="overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 dark:border-slate-800">
          <h3 className="text-sm font-semibold">Department Payroll Budget Variance ({data?.latest_period})</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
              <tr>
                <th className="px-4 py-3 font-semibold">Department</th>
                <th className="px-4 py-3 font-semibold text-right">Headcount</th>
                <th className="px-4 py-3 font-semibold text-right">Monthly Budget</th>
                <th className="px-4 py-3 font-semibold text-right">Actual Gross</th>
                <th className="px-4 py-3 font-semibold text-right">Variance</th>
                <th className="px-4 py-3 font-semibold text-right">Salary Range (Min–Max)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(data?.department_analytics || []).map((d: any) => (
                <tr key={d.code}>
                  <td className="px-4 py-3 font-semibold">{d.name} <span className="text-slate-400 font-normal">({d.code})</span></td>
                  <td className="px-4 py-3 text-right">{d.headcount}</td>
                  <td className="px-4 py-3 text-right">{formatMYR(d.monthly_budget)}</td>
                  <td className="px-4 py-3 text-right font-medium">{formatMYR(d.actual_gross)}</td>
                  <td className={`px-4 py-3 text-right font-semibold ${d.variance > 0 ? 'text-red-600' : 'text-emerald-600'}`}>
                    {d.variance > 0 ? '+' : ''}{formatMYR(d.variance)} ({formatPercent(d.variance_pct)})
                  </td>
                  <td className="px-4 py-3 text-right text-slate-500">
                    {formatMYR(d.min_salary, 0)} – {formatMYR(d.max_salary, 0)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
