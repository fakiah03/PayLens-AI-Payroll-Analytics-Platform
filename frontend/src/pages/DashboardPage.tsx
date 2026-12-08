import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Wallet,
  Users,
  Banknote,
  Clock,
  ShieldAlert,
  TrendingUp,
  Sparkles,
  Calendar,
  ArrowUpRight,
  ArrowDownRight,
  Filter,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { apiFetch } from '../lib/api';
import { formatCompactMYR, formatMYR, formatPercent } from '../lib/format';
import { Badge, Card, Skeleton, riskTone, statusTone } from '../components/ui';

const RISK_COLORS: Record<string, string> = {
  Critical: '#EF4444',
  High: '#F59E0B',
  Medium: '#6366F1',
  Low: '#10B981',
};

export default function DashboardPage() {
  const [data, setData] = useState<any>(null);
  const [departments, setDepartments] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState({
    start_period: '',
    end_period: '',
    department_id: '',
    employment_type: '',
    payroll_status: '',
  });

  useEffect(() => {
    apiFetch<any[]>('/api/employees/departments').then(setDepartments).catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([k, v]) => {
      if (v) params.set(k, v);
    });
    apiFetch(`/api/dashboard/executive?${params.toString()}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [filters]);

  if (loading && !data) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Skeleton className="h-80" />
          <Skeleton className="h-80" />
        </div>
      </div>
    );
  }

  const kpis = data?.kpis || {};
  const charts = data?.charts || {};

  const kpiCards = [
    {
      label: 'Total Payroll Expenses',
      value: formatCompactMYR(kpis.total_payroll_expenses),
      sub: `${formatPercent(kpis.mom_change_pct)} vs prev month`,
      positive: kpis.mom_change_pct <= 5,
      icon: Wallet,
      color: 'text-[#6366F1] bg-indigo-50 dark:bg-indigo-950/60',
    },
    {
      label: 'Active Employees',
      value: String(kpis.total_employees ?? 0),
      sub: `Period ${kpis.latest_period || '—'}`,
      icon: Users,
      color: 'text-[#8B5CF6] bg-violet-50 dark:bg-violet-950/60',
    },
    {
      label: 'Average Basic Salary',
      value: formatMYR(kpis.average_salary, 0),
      sub: 'Across filtered workforce',
      icon: Banknote,
      color: 'text-emerald-600 bg-emerald-50 dark:bg-emerald-950/60',
    },
    {
      label: 'Overtime Expenses',
      value: formatCompactMYR(kpis.total_overtime_expenses),
      sub: `Latest period (${kpis.latest_period || '—'})`,
      icon: Clock,
      color: 'text-amber-600 bg-amber-50 dark:bg-amber-950/60',
    },
    {
      label: 'Anomalies Detected',
      value: String(kpis.anomalies_detected ?? 0),
      sub: `${kpis.open_anomalies ?? 0} open for review`,
      icon: ShieldAlert,
      color: 'text-red-600 bg-red-50 dark:bg-red-950/60',
    },
    {
      label: 'Predicted Next Month',
      value: formatCompactMYR(kpis.predicted_next_month_payroll),
      sub: 'Seasonal Ridge ML Forecast',
      icon: TrendingUp,
      color: 'text-indigo-600 bg-indigo-50 dark:bg-indigo-950/60',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header + Filters */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900 dark:text-white">
            Executive Payroll Overview
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Live database metrics, ML anomaly intelligence, and payroll forecasting (MYR)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Filter className="h-4 w-4 text-slate-400 hidden sm:block" />
          <select
            value={filters.start_period}
            onChange={(e) => setFilters((f) => ({ ...f, start_period: e.target.value }))}
            className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">From: All</option>
            {(data?.available_periods || []).map((p: string) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
          <select
            value={filters.end_period}
            onChange={(e) => setFilters((f) => ({ ...f, end_period: e.target.value }))}
            className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">To: Latest</option>
            {(data?.available_periods || []).map((p: string) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
          <select
            value={filters.department_id}
            onChange={(e) => setFilters((f) => ({ ...f, department_id: e.target.value }))}
            className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
          <select
            value={filters.employment_type}
            onChange={(e) => setFilters((f) => ({ ...f, employment_type: e.target.value }))}
            className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Types</option>
            <option value="Full-Time">Full-Time</option>
            <option value="Contract">Contract</option>
            <option value="Part-Time">Part-Time</option>
            <option value="Executive">Executive</option>
          </select>
          <select
            value={filters.payroll_status}
            onChange={(e) => setFilters((f) => ({ ...f, payroll_status: e.target.value }))}
            className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5"
          >
            <option value="">All Statuses</option>
            <option value="Paid">Paid</option>
            <option value="Under Review">Under Review</option>
            <option value="Approved">Approved</option>
            <option value="Processing">Processing</option>
          </select>
        </div>
      </div>

      {/* 6 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {kpiCards.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{kpi.label}</span>
                <div className={`h-8 w-8 rounded-lg flex items-center justify-center ${kpi.color}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <p className="text-xl font-bold text-slate-900 dark:text-white mt-2 tracking-tight">{kpi.value}</p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 flex items-center gap-1">
                {kpi.positive !== undefined &&
                  (kpis.mom_change_pct >= 0 ? (
                    <ArrowUpRight className="h-3 w-3 text-indigo-500" />
                  ) : (
                    <ArrowDownRight className="h-3 w-3 text-emerald-500" />
                  ))}
                {kpi.sub}
              </p>
            </Card>
          );
        })}
      </div>

      {/* AI-Generated Insights Strip */}
      {data?.ai_insights?.length > 0 && (
        <Card className="p-4">
          <div className="flex items-center gap-2 mb-3">
            <Sparkles className="h-4 w-4 text-[#6366F1]" />
            <h2 className="text-sm font-semibold">AI-Generated Payroll Insights</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
            {data.ai_insights.map((ins: any, idx: number) => (
              <div
                key={idx}
                className="rounded-lg border border-slate-200/70 dark:border-slate-800 bg-slate-50/60 dark:bg-slate-800/40 p-3"
              >
                <p className="text-xs font-semibold text-slate-900 dark:text-slate-100">{ins.title}</p>
                <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">{ins.detail}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Row 1 Charts: Monthly Payroll Trends + Department Cost */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Monthly Payroll Trends</h3>
          <p className="text-xs text-slate-500 mb-4">Gross vs Net monthly disbursement across periods</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts.monthly_trends || []}>
                <defs>
                  <linearGradient id="grossFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#6366F1" stopOpacity={0.25} />
                    <stop offset="95%" stopColor="#6366F1" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={72} />
                <Tooltip formatter={(v: any) => formatMYR(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="gross" name="Gross Payroll" stroke="#6366F1" fill="url(#grossFill)" strokeWidth={2} />
                <Area type="monotone" dataKey="net" name="Net Payroll" stroke="#8B5CF6" fill="none" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Payroll Cost by Department</h3>
          <p className="text-xs text-slate-500 mb-4">Actual gross payroll vs monthly budget ({kpis.latest_period})</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.department_costs || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="code" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={72} />
                <Tooltip formatter={(v: any) => formatMYR(v)} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="gross" name="Actual Gross" fill="#6366F1" radius={[4, 4, 0, 0]} />
                <Bar dataKey="budget" name="Budget" fill="#CBD5E1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Row 2 Charts: Actual vs Forecast + Overtime Analysis */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <div className="flex items-center justify-between mb-1">
            <h3 className="text-sm font-semibold">Actual vs Forecast Payroll</h3>
            <Link to="/forecasting" className="text-xs text-[#6366F1] hover:underline">Open Forecasting →</Link>
          </div>
          <p className="text-xs text-slate-500 mb-4">Recent 6 months actuals with 6-month ML projection</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={charts.actual_vs_forecast || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={72} />
                <Tooltip formatter={(v: any) => (v != null ? formatMYR(v) : '—')} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Line type="monotone" dataKey="actual" name="Actual Payroll" stroke="#0F172A" strokeWidth={2} dot={{ r: 3 }} />
                <Line type="monotone" dataKey="forecast" name="ML Forecast" stroke="#6366F1" strokeWidth={2} strokeDasharray="5 5" dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Overtime Analysis by Department</h3>
          <p className="text-xs text-slate-500 mb-4">Overtime expenditure ranked across departments</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.overtime_by_department || []} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="code" tick={{ fontSize: 11 }} width={48} />
                <Tooltip formatter={(v: any) => formatMYR(v)} />
                <Bar dataKey="overtime" name="Overtime (MYR)" fill="#F59E0B" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Row 3 Charts: Salary Distribution + Anomaly Risk Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-1">Salary Distribution</h3>
          <p className="text-xs text-slate-500 mb-4">Active employee count by basic salary bracket (MYR)</p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.salary_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="range" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" name="Employees" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between mb-1">
            <h3 className="text-sm font-semibold">Anomaly Risk Distribution</h3>
            <Link to="/anomalies" className="text-xs text-[#6366F1] hover:underline">Investigate →</Link>
          </div>
          <p className="text-xs text-slate-500 mb-4">Isolation Forest + deterministic validation risk tiers</p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={(charts.anomaly_risk_distribution || []).filter((d: any) => d.count > 0)}
                  dataKey="count"
                  nameKey="risk"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={84}
                  paddingAngle={3}
                >
                  {(charts.anomaly_risk_distribution || []).map((entry: any) => (
                    <Cell key={entry.risk} fill={RISK_COLORS[entry.risk] || '#6366F1'} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Bottom Operational Widgets: High-Risk Alerts, Pending Approvals, Schedule & Activities */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold flex items-center gap-1.5">
              <AlertTriangle className="h-4 w-4 text-red-500" />
              High-Risk Anomaly Alerts
            </h3>
            <Link to="/anomalies" className="text-xs text-[#6366F1] hover:underline">View all</Link>
          </div>
          <div className="space-y-2.5">
            {(data?.high_risk_alerts || []).slice(0, 5).map((a: any) => (
              <div key={a.id} className="p-2.5 rounded-lg border border-slate-100 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-800/30">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold">{a.employee_code} · {a.anomaly_type}</span>
                  <Badge tone={riskTone(a.risk_level)}>{a.risk_level}</Badge>
                </div>
                <p className="text-[11px] text-slate-500 mt-1 line-clamp-2">{a.explanation}</p>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-indigo-500" />
              Pending Approvals & Schedule
            </h3>
            <Link to="/payroll" className="text-xs text-[#6366F1] hover:underline">Manage</Link>
          </div>
          <div className="space-y-2.5 mb-4">
            {(data?.pending_approvals || []).map((p: any) => (
              <div key={p.id} className="flex items-center justify-between p-2.5 rounded-lg border border-slate-100 dark:border-slate-800">
                <div>
                  <p className="text-xs font-semibold">Period {p.period_code}</p>
                  <p className="text-[11px] text-slate-500">{p.employee_count} staff · {formatCompactMYR(p.total_gross)}</p>
                </div>
                <Badge tone={statusTone(p.status)}>{p.status}</Badge>
              </div>
            ))}
          </div>
          <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">Upcoming Payroll Schedule</p>
          <div className="space-y-2">
            {(data?.upcoming_schedule || []).map((s: any, i: number) => (
              <div key={i} className="flex items-center justify-between text-xs">
                <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                  <Calendar className="h-3.5 w-3.5 text-slate-400" />
                  {s.milestone}
                </span>
                <span className="font-mono text-[11px] text-slate-500">{s.date}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-semibold mb-3">Recent Payroll Activities</h3>
          <div className="space-y-2.5">
            {(data?.recent_activities || []).slice(0, 6).map((act: any) => (
              <div key={act.id} className="flex items-start justify-between gap-2 text-xs pb-2 border-b border-slate-100 dark:border-slate-800 last:border-0">
                <div className="min-w-0">
                  <p className="font-medium text-slate-800 dark:text-slate-200 truncate">{act.action.replace(/_/g, ' ')}</p>
                  <p className="text-[11px] text-slate-500 truncate">{act.user_email} · {act.resource_id || act.resource_type}</p>
                </div>
                <Badge tone={statusTone(act.status)}>{act.status}</Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
