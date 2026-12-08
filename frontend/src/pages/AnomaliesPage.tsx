import React, { useEffect, useState } from 'react';
import { ShieldAlert, Play, Activity, CheckCircle2, X, Info } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { formatMYR } from '../lib/format';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, EmptyState, Skeleton, riskTone, statusTone } from '../components/ui';

export default function AnomaliesPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const canReview = user?.role === 'admin' || user?.role === 'payroll_officer';

  const [tab, setTab] = useState<'alerts' | 'evaluation'>('alerts');
  const [data, setData] = useState<any>(null);
  const [evalData, setEvalData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [riskFilter, setRiskFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);

  const [selected, setSelected] = useState<any>(null);
  const [reviewStatus, setReviewStatus] = useState('Investigating');
  const [notes, setNotes] = useState('');

  const loadAnomalies = () => {
    setLoading(true);
    const p = new URLSearchParams({ page: String(page), page_size: '15' });
    if (riskFilter) p.set('risk_level', riskFilter);
    if (statusFilter) p.set('review_status', statusFilter);
    apiFetch(`/api/anomalies?${p.toString()}`)
      .then(setData)
      .catch((e) => toast('Failed to load anomalies', 'error', e.message))
      .finally(() => setLoading(false));
  };

  const loadEvaluation = () => {
    apiFetch('/api/anomalies/evaluation').then(setEvalData).catch(() => {});
  };

  useEffect(() => {
    loadAnomalies();
  }, [page, riskFilter, statusFilter]);

  useEffect(() => {
    loadEvaluation();
  }, []);

  const handleRunModel = async () => {
    setRunning(true);
    try {
      const res = await apiFetch('/api/anomalies/run', {
        method: 'POST',
        body: JSON.stringify({ contamination: 0.018 }),
      });
      toast('Isolation Forest Scan Complete', 'success', `Scanned ${res.dataset_size} records · ${res.flagged_count} flagged`);
      loadAnomalies();
      loadEvaluation();
    } catch (e: any) {
      toast('Model run failed', 'error', e.message);
    } finally {
      setRunning(false);
    }
  };

  const handleSaveReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    try {
      await apiFetch(`/api/anomalies/${selected.id}/review`, {
        method: 'PUT',
        body: JSON.stringify({ review_status: reviewStatus, investigation_notes: notes }),
      });
      toast('Investigation updated', 'success', `Marked as ${reviewStatus}`);
      setSelected(null);
      loadAnomalies();
    } catch (e: any) {
      toast('Review update failed', 'error', e.message);
    }
  };

  const metrics = evalData?.anomaly_model?.metrics || {};
  const cm = metrics.confusion_matrix || {};

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">AI Payroll Anomaly Detection</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Hybrid Scikit-learn Isolation Forest + deterministic payroll integrity rules with transparent feature explanations
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 p-0.5 bg-white dark:bg-slate-900 text-xs">
            <button
              onClick={() => setTab('alerts')}
              className={`px-3 py-1.5 rounded-md font-medium cursor-pointer ${tab === 'alerts' ? 'bg-[#6366F1] text-white' : 'text-slate-600 dark:text-slate-300'}`}
            >
              Flagged Records
            </button>
            <button
              onClick={() => setTab('evaluation')}
              className={`px-3 py-1.5 rounded-md font-medium cursor-pointer ${tab === 'evaluation' ? 'bg-[#6366F1] text-white' : 'text-slate-600 dark:text-slate-300'}`}
            >
              ML Model Evaluation
            </button>
          </div>
          <Button size="sm" disabled={running} onClick={handleRunModel}>
            <Play className="h-3.5 w-3.5" /> {running ? 'Scanning...' : 'Run Isolation Forest'}
          </Button>
        </div>
      </div>

      {/* Ethical AI Notice */}
      <div className="flex items-start gap-2.5 p-3 rounded-xl border border-amber-200/80 dark:border-amber-900 bg-amber-50/50 dark:bg-amber-950/20 text-xs text-amber-900 dark:text-amber-200">
        <Info className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
        <p>
          <strong>Decision-Support Only:</strong> Anomaly scores highlight statistical deviations or rule exceptions for human payroll verification. Scores never confirm fraud or automatically penalise employees.
        </p>
      </div>

      {tab === 'alerts' ? (
        <>
          {/* Risk Summary Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {(['Critical', 'High', 'Medium', 'Low'] as const).map((lvl) => (
              <Card key={lvl} className="p-4 flex items-center justify-between">
                <div>
                  <p className="text-xs text-slate-500">{lvl} Risk</p>
                  <p className="text-2xl font-bold mt-1">{data?.summary?.by_risk?.[lvl] ?? 0}</p>
                </div>
                <Badge tone={riskTone(lvl)}>{lvl}</Badge>
              </Card>
            ))}
          </div>

          {/* Filters */}
          <Card className="p-3.5 flex flex-wrap items-center gap-2.5">
            <select value={riskFilter} onChange={(e) => { setRiskFilter(e.target.value); setPage(1); }} className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-2">
              <option value="">All Risk Levels</option>
              <option value="Critical">Critical</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
            <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-2">
              <option value="">All Review Statuses</option>
              <option value="Open">Open</option>
              <option value="Investigating">Investigating</option>
              <option value="Resolved">Resolved</option>
              <option value="False Positive">False Positive</option>
              <option value="Escalated">Escalated</option>
            </select>
          </Card>

          {/* Table */}
          <Card className="overflow-hidden">
            {loading ? (
              <div className="p-5 space-y-2.5">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10" />)}</div>
            ) : !data?.items?.length ? (
              <EmptyState icon={ShieldAlert} title="No anomalies match your filters" description="Run Isolation Forest or clear filters to inspect flagged records." />
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 border-b border-slate-200/80 dark:border-slate-800">
                      <tr>
                        <th className="px-4 py-3 font-semibold">Employee ID</th>
                        <th className="px-4 py-3 font-semibold">Period</th>
                        <th className="px-4 py-3 font-semibold">Anomaly Type</th>
                        <th className="px-4 py-3 font-semibold">Score</th>
                        <th className="px-4 py-3 font-semibold">Risk</th>
                        <th className="px-4 py-3 font-semibold">Review Status</th>
                        <th className="px-4 py-3 font-semibold text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {data.items.map((a: any) => (
                        <tr key={a.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                          <td className="px-4 py-3">
                            <p className="font-semibold">{a.employee_code}</p>
                            <p className="text-[11px] text-slate-500">{a.department_name}</p>
                          </td>
                          <td className="px-4 py-3 font-mono">{a.period_code}</td>
                          <td className="px-4 py-3 font-medium">{a.anomaly_type}</td>
                          <td className="px-4 py-3 font-mono font-semibold">{a.anomaly_score.toFixed(3)}</td>
                          <td className="px-4 py-3"><Badge tone={riskTone(a.risk_level)}>{a.risk_level}</Badge></td>
                          <td className="px-4 py-3"><Badge tone={statusTone(a.review_status)}>{a.review_status}</Badge></td>
                          <td className="px-4 py-3 text-right">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => {
                                setSelected(a);
                                setReviewStatus(a.review_status);
                                setNotes(a.investigation_notes || '');
                              }}
                            >
                              Investigate
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="px-4 py-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
                  <span>Page {data.page} of {data.total_pages} ({data.total} flagged records)</span>
                  <div className="flex gap-1.5">
                    <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                    <Button size="sm" variant="outline" disabled={page >= data.total_pages} onClick={() => setPage((p) => p + 1)}>Next</Button>
                  </div>
                </div>
              </>
            )}
          </Card>
        </>
      ) : (
        /* ML Model Evaluation Tab */
        <div className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            <Card className="p-4">
              <p className="text-xs text-slate-500">Precision</p>
              <p className="text-2xl font-bold text-[#6366F1] mt-1">{metrics.precision != null ? `${(metrics.precision * 100).toFixed(2)}%` : '—'}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Recall</p>
              <p className="text-2xl font-bold text-emerald-600 mt-1">{metrics.recall != null ? `${(metrics.recall * 100).toFixed(2)}%` : '—'}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">F1-Score</p>
              <p className="text-2xl font-bold text-[#8B5CF6] mt-1">{metrics.f1_score != null ? `${(metrics.f1_score * 100).toFixed(2)}%` : '—'}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">False Positive Rate</p>
              <p className="text-2xl font-bold text-amber-600 mt-1">{metrics.false_positive_rate != null ? `${(metrics.false_positive_rate * 100).toFixed(2)}%` : '—'}</p>
            </Card>
            <Card className="p-4">
              <p className="text-xs text-slate-500">Dataset Size</p>
              <p className="text-2xl font-bold mt-1">{evalData?.anomaly_model?.dataset_size?.toLocaleString() ?? '—'}</p>
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card className="p-5">
              <h3 className="text-sm font-semibold mb-1">Confusion Matrix (Evaluated vs Ground Truth CSV)</h3>
              <p className="text-xs text-slate-500 mb-4">
                Model: {evalData?.anomaly_model?.model_name} · Version {evalData?.anomaly_model?.model_version}
              </p>
              <div className="grid grid-cols-2 gap-3 text-center">
                <div className="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900">
                  <p className="text-xs text-emerald-700 dark:text-emerald-300 font-medium">True Positives (TP)</p>
                  <p className="text-2xl font-bold text-emerald-700 dark:text-emerald-300 mt-1">{cm.tp ?? 0}</p>
                </div>
                <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-900">
                  <p className="text-xs text-amber-700 dark:text-amber-300 font-medium">False Positives (FP)</p>
                  <p className="text-2xl font-bold text-amber-700 dark:text-amber-300 mt-1">{cm.fp ?? 0}</p>
                </div>
                <div className="p-4 rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900">
                  <p className="text-xs text-red-700 dark:text-red-300 font-medium">False Negatives (FN)</p>
                  <p className="text-2xl font-bold text-red-700 dark:text-red-300 mt-1">{cm.fn ?? 0}</p>
                </div>
                <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700">
                  <p className="text-xs text-slate-600 dark:text-slate-300 font-medium">True Negatives (TN)</p>
                  <p className="text-2xl font-bold mt-1">{cm.tn?.toLocaleString() ?? 0}</p>
                </div>
              </div>
              <p className="text-[11px] text-slate-400 mt-4">
                Trained at: {evalData?.anomaly_model?.trained_at ? new Date(evalData.anomaly_model.trained_at).toLocaleString() : '—'} · Ground-truth synthetic labels are strictly excluded from input features.
              </p>
            </Card>

            <Card className="p-5">
              <h3 className="text-sm font-semibold mb-1">Detection Recall by Injected Anomaly Category</h3>
              <p className="text-xs text-slate-500 mb-4">Post-hoc evaluation across all 6 synthetic anomaly types</p>
              <div className="space-y-3">
                {Object.entries(metrics.per_type_recall || {}).map(([atype, st]: [string, any]) => (
                  <div key={atype} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-medium capitalize">{atype.replace(/_/g, ' ')}</span>
                      <span className="font-mono text-slate-500">{st.detected}/{st.total} ({(st.recall * 100).toFixed(1)}%)</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div className="h-full bg-[#6366F1] rounded-full" style={{ width: `${st.recall * 100}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* Investigation Drawer */}
      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setSelected(null)} />
          <div className="relative z-10 w-full max-w-lg bg-white dark:bg-slate-900 h-full overflow-y-auto p-6 shadow-2xl space-y-5">
            <div className="flex items-start justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-semibold">{selected.anomaly_type}</h2>
                  <Badge tone={riskTone(selected.risk_level)}>{selected.risk_level}</Badge>
                </div>
                <p className="text-xs text-slate-500 mt-0.5">
                  {selected.employee_code} · {selected.department_name} · Period {selected.period_code}
                </p>
              </div>
              <button onClick={() => setSelected(null)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>

            <div className="grid grid-cols-3 gap-2.5 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Anomaly Score</p>
                <p className="text-base font-bold font-mono mt-0.5">{selected.anomaly_score.toFixed(3)}</p>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Gross Pay</p>
                <p className="text-base font-bold mt-0.5">{formatMYR(selected.gross_salary)}</p>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Net Pay</p>
                <p className="text-base font-bold mt-0.5">{formatMYR(selected.net_salary)}</p>
              </div>
            </div>

            <div className="p-3.5 rounded-lg bg-slate-50 dark:bg-slate-800/40 text-xs space-y-1.5">
              <p className="font-semibold">Transparent Explanation</p>
              <p className="text-slate-600 dark:text-slate-300 leading-relaxed">{selected.explanation}</p>
              <p className="font-semibold pt-2">Recommended Action</p>
              <p className="text-indigo-700 dark:text-indigo-300">{selected.recommended_action}</p>
            </div>

            {selected.contributing_features?.length > 0 && (
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Contributing Features</p>
                <div className="border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden text-xs">
                  <table className="w-full text-left">
                    <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Feature</th>
                        <th className="px-3 py-2">Observed</th>
                        <th className="px-3 py-2">Baseline</th>
                        <th className="px-3 py-2">Deviation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {selected.contributing_features.map((cf: any, i: number) => (
                        <tr key={i}>
                          <td className="px-3 py-2 font-mono">{cf.feature}</td>
                          <td className="px-3 py-2 font-semibold">{String(cf.value)}</td>
                          <td className="px-3 py-2 text-slate-500">{String(cf.baseline)}</td>
                          <td className="px-3 py-2 text-amber-600 font-medium">{cf.deviation}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {canReview ? (
              <form onSubmit={handleSaveReview} className="space-y-3 pt-3 border-t border-slate-100 dark:border-slate-800 text-xs">
                <div>
                  <label className="block font-medium mb-1">Review Decision</label>
                  <select value={reviewStatus} onChange={(e) => setReviewStatus(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                    <option value="Open">Open</option>
                    <option value="Investigating">Investigating</option>
                    <option value="Resolved">Resolved</option>
                    <option value="False Positive">False Positive</option>
                    <option value="Escalated">Escalated for Audit</option>
                  </select>
                </div>
                <div>
                  <label className="block font-medium mb-1">Investigation Notes</label>
                  <textarea rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Record verification details, timesheet reference, or HR confirmation..." className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
                </div>
                <div className="flex justify-end gap-2">
                  <Button type="button" variant="outline" onClick={() => setSelected(null)}>Cancel</Button>
                  <Button type="submit"><CheckCircle2 className="h-3.5 w-3.5" /> Save Investigation</Button>
                </div>
              </form>
            ) : (
              <p className="text-xs text-slate-500 italic">Read-only view. Only Payroll Officers and Admins can update investigation statuses.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
