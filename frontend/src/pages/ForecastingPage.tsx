import React, { useEffect, useState } from 'react';
import { TrendingUp, RefreshCw, AlertTriangle } from 'lucide-react';
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { apiFetch } from '../lib/api';
import { formatCompactMYR, formatMYR } from '../lib/format';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, Skeleton } from '../components/ui';

export default function ForecastingPage() {
  const { toast } = useToast();
  const [metric, setMetric] = useState('total_payroll');
  const [horizon, setHorizon] = useState(6);
  const [deptId, setDeptId] = useState('');
  const [departments, setDepartments] = useState<any[]>([]);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiFetch<any[]>('/api/employees/departments').then(setDepartments).catch(() => {});
  }, []);

  const loadForecast = () => {
    setLoading(true);
    const p = new URLSearchParams({ target_metric: metric, horizon_months: String(horizon) });
    if (deptId) p.set('department_id', deptId);
    apiFetch(`/api/forecasts?${p.toString()}`)
      .then(setData)
      .catch((e) => toast('Failed to compute forecast', 'error', e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadForecast();
  }, [metric, horizon, deptId]);

  const handleSaveForecast = async () => {
    setSaving(true);
    try {
      const res = await apiFetch('/api/forecasts/run', {
        method: 'POST',
        body: JSON.stringify({
          target_metric: metric,
          horizon_months: horizon,
          department_id: deptId ? Number(deptId) : null,
        }),
      });
      setData(res);
      toast('Forecast saved to database', 'success', `Model run #${res.model_run_id} recorded`);
    } catch (e: any) {
      toast('Forecast run failed', 'error', e.message);
    } finally {
      setSaving(false);
    }
  };

  const chartData = [
    ...(data?.historical || []).map((h: any) => ({
      period: h.period_code,
      actual: h.actual,
      fitted: h.fitted,
      predicted: null,
      lower: null,
      upper: null,
      baseline: null,
    })),
    ...(data?.forecast || []).map((f: any) => ({
      period: f.period_code,
      actual: null,
      fitted: null,
      predicted: f.predicted,
      lower: f.lower_bound,
      upper: f.upper_bound,
      baseline: f.baseline,
    })),
  ];

  const m = data?.metrics || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Payroll Forecasting</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Chronological train-test split time-series forecasting (Seasonal Ridge Regression vs Naive Last-Period Baseline)
          </p>
        </div>
        <Button size="sm" disabled={saving} onClick={handleSaveForecast}>
          <RefreshCw className={`h-3.5 w-3.5 ${saving ? 'animate-spin' : ''}`} /> Run & Persist Forecast
        </Button>
      </div>

      {/* Controls */}
      <Card className="p-3.5 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2 text-xs">
          <span className="font-medium text-slate-500">Metric:</span>
          <select value={metric} onChange={(e) => setMetric(e.target.value)} className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-1.5">
            <option value="total_payroll">Total Gross Payroll</option>
            <option value="department_payroll">Department Payroll</option>
            <option value="overtime">Overtime Expenses</option>
            <option value="bonuses">Bonus Expenses</option>
            <option value="workforce_cost">Total Workforce Cost (Incl. Employer Statutory)</option>
          </select>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className="font-medium text-slate-500">Department:</span>
          <select value={deptId} onChange={(e) => setDeptId(e.target.value)} className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-1.5">
            <option value="">All Departments</option>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </div>

        <div className="flex items-center gap-1.5 text-xs ml-auto">
          <span className="font-medium text-slate-500">Horizon:</span>
          {[1, 3, 6, 12].map((h) => (
            <button
              key={h}
              onClick={() => setHorizon(h)}
              className={`px-2.5 py-1 rounded-md font-medium cursor-pointer ${horizon === h ? 'bg-[#6366F1] text-white' : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'}`}
            >
              {h}M
            </button>
          ))}
        </div>
      </Card>

      {data?.warning && (
        <div className="flex items-start gap-2.5 p-3 rounded-xl border border-amber-200 bg-amber-50 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
          <p>{data.warning}</p>
        </div>
      )}

      {/* Model Performance KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <Card className="p-4">
          <p className="text-xs text-slate-500">Next Month Prediction</p>
          <p className="text-xl font-bold text-[#6366F1] mt-1">{formatCompactMYR(data?.forecast?.[0]?.predicted)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">{data?.forecast?.[0]?.period_code || '—'}</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Forecast Accuracy</p>
          <p className="text-xl font-bold text-emerald-600 mt-1">{m.forecast_accuracy_pct != null ? `${m.forecast_accuracy_pct}%` : '—'}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Held-out {m.test_months || 0}M test split</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Model MAE</p>
          <p className="text-xl font-bold mt-1">{formatCompactMYR(m.mae)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">MAPE: {m.mape ?? 0}%</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Model RMSE</p>
          <p className="text-xl font-bold mt-1">{formatCompactMYR(m.rmse)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Seasonal Ridge (α=0.05)</p>
        </Card>
        <Card className="p-4">
          <p className="text-xs text-slate-500">Naive Baseline MAE</p>
          <p className="text-xl font-bold text-slate-600 dark:text-slate-300 mt-1">{formatCompactMYR(m.baseline_mae)}</p>
          <p className="text-[11px] text-slate-400 mt-0.5">Baseline Acc: {m.baseline_accuracy_pct ?? 0}%</p>
        </Card>
      </div>

      {/* Main Forecast Chart */}
      <Card className="p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-sm font-semibold">Historical Actuals & {horizon}-Month Projection</h3>
            <p className="text-xs text-slate-500">Includes 95% empirical prediction interval and naive last-period baseline</p>
          </div>
          <Badge tone="indigo">Chronological Split: {m.train_months}M Train / {m.test_months}M Test</Badge>
        </div>
        {loading ? (
          <Skeleton className="h-80" />
        ) : (
          <div className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactMYR(v)} tick={{ fontSize: 11 }} width={74} />
                <Tooltip formatter={(v: any) => (v != null ? formatMYR(v) : '—')} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="upper" name="Upper 95% CI" stroke="none" fill="#6366F1" fillOpacity={0.12} />
                <Area type="monotone" dataKey="lower" name="Lower 95% CI" stroke="none" fill="#FFFFFF" fillOpacity={0.8} />
                <Line type="monotone" dataKey="actual" name="Historical Actual" stroke="#0F172A" strokeWidth={2} dot={{ r: 2.5 }} />
                <Line type="monotone" dataKey="predicted" name="ML Forecast" stroke="#6366F1" strokeWidth={2.5} dot={{ r: 3.5 }} />
                <Line type="monotone" dataKey="baseline" name="Naive Baseline" stroke="#94A3B8" strokeDasharray="4 4" strokeWidth={1.5} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      {/* Forecast Table */}
      <Card className="overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 dark:border-slate-800">
          <h3 className="text-sm font-semibold">Predicted Monthly Breakdown</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
              <tr>
                <th className="px-4 py-3 font-semibold">Forecast Period</th>
                <th className="px-4 py-3 font-semibold text-right">Predicted Value</th>
                <th className="px-4 py-3 font-semibold text-right">Lower 95% Bound</th>
                <th className="px-4 py-3 font-semibold text-right">Upper 95% Bound</th>
                <th className="px-4 py-3 font-semibold text-right">Naive Baseline</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {(data?.forecast || []).map((f: any) => (
                <tr key={f.period_code}>
                  <td className="px-4 py-3 font-mono font-semibold">{f.period_code}</td>
                  <td className="px-4 py-3 text-right font-semibold text-[#6366F1]">{formatMYR(f.predicted)}</td>
                  <td className="px-4 py-3 text-right text-slate-500">{formatMYR(f.lower_bound)}</td>
                  <td className="px-4 py-3 text-right text-slate-500">{formatMYR(f.upper_bound)}</td>
                  <td className="px-4 py-3 text-right text-slate-500">{formatMYR(f.baseline)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
