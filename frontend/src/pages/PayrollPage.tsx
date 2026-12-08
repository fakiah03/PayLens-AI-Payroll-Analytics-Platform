import React, { useEffect, useState } from 'react';
import {
  Plus,
  Calculator,
  CheckCircle2,
  ShieldAlert,
  Send,
  ThumbsUp,
  ThumbsDown,
  Banknote,
  Printer,
  X,
  Info,
  Edit2,
} from 'lucide-react';
import { apiFetch } from '../lib/api';
import { formatMYR } from '../lib/format';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, Skeleton, statusTone } from '../components/ui';

export default function PayrollPage() {
  const { toast } = useToast();
  const [periods, setPeriods] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [recordsData, setRecordsData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [validation, setValidation] = useState<any>(null);
  const [payslip, setPayslip] = useState<any>(null);
  const [editRec, setEditRec] = useState<any>(null);
  const [editForm, setEditForm] = useState({ overtime_hours: '0', bonuses: '0', unpaid_leave_days: '0', other_deductions: '0' });
  const [newPeriodOpen, setNewPeriodOpen] = useState(false);
  const [newYear, setNewYear] = useState(2026);
  const [newMonth, setNewMonth] = useState(12);
  const [page, setPage] = useState(1);

  const loadPeriods = async (selectId?: number) => {
    const list = await apiFetch<any[]>('/api/payroll/periods');
    setPeriods(list);
    if (selectId) setSelectedId(selectId);
    else if (!selectedId && list.length > 0) setSelectedId(list[0].id);
  };

  const loadRecords = async (pid: number, pg = 1) => {
    setLoading(true);
    try {
      const res = await apiFetch(`/api/payroll/periods/${pid}/records?page=${pg}&page_size=20`);
      setRecordsData(res);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPeriods().catch((e) => toast('Failed to load periods', 'error', e.message));
  }, []);

  useEffect(() => {
    if (selectedId) {
      setValidation(null);
      loadRecords(selectedId, page);
    }
  }, [selectedId, page]);

  const currentPeriod = periods.find((p) => p.id === selectedId);

  const runAction = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch (e: any) {
      toast('Operation failed', 'error', e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCreatePeriod = async (e: React.FormEvent) => {
    e.preventDefault();
    await runAction(async () => {
      const created = await apiFetch('/api/payroll/periods', {
        method: 'POST',
        body: JSON.stringify({ year: Number(newYear), month: Number(newMonth) }),
      });
      toast('Payroll period created', 'success', `Period ${created.period_code}`);
      setNewPeriodOpen(false);
      await loadPeriods(created.id);
    });
  };

  const handleCalculate = () =>
    runAction(async () => {
      if (!selectedId) return;
      const res = await apiFetch(`/api/payroll/periods/${selectedId}/calculate`, { method: 'POST' });
      toast('Payroll calculated', 'success', `Created ${res.records_created} records using Decimal precision`);
      await loadPeriods(selectedId);
      await loadRecords(selectedId, 1);
    });

  const handleValidate = () =>
    runAction(async () => {
      if (!selectedId) return;
      const res = await apiFetch(`/api/payroll/periods/${selectedId}/validate`, { method: 'POST' });
      setValidation(res);
      toast(res.valid ? 'Validation passed' : 'Validation found issues', res.valid ? 'success' : 'warning');
    });

  const handleScanAnomalies = () =>
    runAction(async () => {
      if (!selectedId) return;
      const res = await apiFetch(`/api/payroll/periods/${selectedId}/scan-anomalies`, { method: 'POST' });
      toast('AI Anomaly Scan Complete', res.flagged_count > 0 ? 'warning' : 'success', `${res.flagged_count} flagged record(s) in this period`);
    });

  const handleWorkflow = (action: 'submit' | 'approve' | 'reject' | 'pay') =>
    runAction(async () => {
      if (!selectedId) return;
      const res = await apiFetch(`/api/payroll/periods/${selectedId}/workflow/${action}`, {
        method: 'POST',
        body: JSON.stringify({ comment: `Action '${action}' executed from Payroll Management` }),
      });
      toast(`Period ${res.period_code} → ${res.status}`, 'success');
      await loadPeriods(selectedId);
      await loadRecords(selectedId, page);
    });

  const openPayslip = async (recordId: number) => {
    try {
      const ps = await apiFetch(`/api/payroll/records/${recordId}/payslip`);
      setPayslip(ps);
    } catch (e: any) {
      toast('Failed to open payslip', 'error', e.message);
    }
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editRec || !selectedId) return;
    await runAction(async () => {
      await apiFetch(`/api/payroll/records/${editRec.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          overtime_hours: Number(editForm.overtime_hours),
          bonuses: Number(editForm.bonuses),
          unpaid_leave_days: Number(editForm.unpaid_leave_days),
          other_deductions: Number(editForm.other_deductions),
        }),
      });
      toast('Payroll record recalculated', 'success');
      setEditRec(null);
      await loadPeriods(selectedId);
      await loadRecords(selectedId, page);
    });
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Payroll Management</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Decimal-precision Malaysian payroll processing, statutory estimates (EPF, SOCSO, EIS, PCB) & approval workflow
          </p>
        </div>
        <Button size="sm" onClick={() => setNewPeriodOpen(true)}>
          <Plus className="h-3.5 w-3.5" /> New Payroll Period
        </Button>
      </div>

      {/* Statutory Estimate Disclaimer */}
      <div className="flex items-start gap-2.5 p-3 rounded-xl border border-indigo-200/80 dark:border-indigo-900 bg-indigo-50/50 dark:bg-indigo-950/30 text-xs text-indigo-900 dark:text-indigo-200">
        <Info className="h-4 w-4 text-[#6366F1] shrink-0 mt-0.5" />
        <p>
          <strong>Demonstration Statutory Estimates:</strong> EPF/KWSP, SOCSO/PERKESO, EIS/SIP, and PCB deductions use configurable, effective-dated rules in Settings and are clearly labelled as demonstration estimates.
        </p>
      </div>

      {/* Period Selector + Workflow Toolbar */}
      <Card className="p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <label className="text-xs font-semibold text-slate-600 dark:text-slate-300">Payroll Period:</label>
            <select
              value={selectedId || ''}
              onChange={(e) => { setSelectedId(Number(e.target.value)); setPage(1); }}
              className="text-sm font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5"
            >
              {periods.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.period_code} ({p.status}) — {p.employee_count} staff
                </option>
              ))}
            </select>
            {currentPeriod && <Badge tone={statusTone(currentPeriod.status)}>{currentPeriod.status}</Badge>}
          </div>

          {currentPeriod && (
            <div className="flex flex-wrap items-center gap-2">
              {['Draft', 'Processing', 'Rejected'].includes(currentPeriod.status) && (
                <Button size="sm" variant="outline" disabled={busy} onClick={handleCalculate}>
                  <Calculator className="h-3.5 w-3.5" /> Calculate Payroll
                </Button>
              )}
              <Button size="sm" variant="outline" disabled={busy} onClick={handleValidate}>
                <CheckCircle2 className="h-3.5 w-3.5" /> Validate
              </Button>
              <Button size="sm" variant="secondary" disabled={busy} onClick={handleScanAnomalies}>
                <ShieldAlert className="h-3.5 w-3.5" /> Run AI Scan
              </Button>
              {['Draft', 'Processing', 'Rejected'].includes(currentPeriod.status) && (
                <Button size="sm" disabled={busy} onClick={() => handleWorkflow('submit')}>
                  <Send className="h-3.5 w-3.5" /> Submit for Approval
                </Button>
              )}
              {currentPeriod.status === 'Under Review' && (
                <>
                  <Button size="sm" disabled={busy} onClick={() => handleWorkflow('approve')}>
                    <ThumbsUp className="h-3.5 w-3.5" /> Approve
                  </Button>
                  <Button size="sm" variant="danger" disabled={busy} onClick={() => handleWorkflow('reject')}>
                    <ThumbsDown className="h-3.5 w-3.5" /> Reject
                  </Button>
                </>
              )}
              {currentPeriod.status === 'Approved' && (
                <Button size="sm" disabled={busy} onClick={() => handleWorkflow('pay')}>
                  <Banknote className="h-3.5 w-3.5" /> Mark as Paid
                </Button>
              )}
            </div>
          )}
        </div>

        {currentPeriod && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-3 border-t border-slate-100 dark:border-slate-800 text-xs">
            <div>
              <p className="text-slate-500">Total Gross</p>
              <p className="text-base font-bold mt-0.5">{formatMYR(currentPeriod.total_gross)}</p>
            </div>
            <div>
              <p className="text-slate-500">Total Deductions</p>
              <p className="text-base font-bold mt-0.5 text-amber-600">{formatMYR(currentPeriod.total_deductions)}</p>
            </div>
            <div>
              <p className="text-slate-500">Total Net Disbursement</p>
              <p className="text-base font-bold mt-0.5 text-emerald-600">{formatMYR(currentPeriod.total_net)}</p>
            </div>
            <div>
              <p className="text-slate-500">Pay Date</p>
              <p className="text-base font-bold mt-0.5">{currentPeriod.pay_date}</p>
            </div>
          </div>
        )}

        {validation && (
          <div className={`p-3 rounded-lg text-xs border ${validation.valid ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-amber-50 border-amber-200 text-amber-900'}`}>
            <p className="font-semibold">
              Validation Result ({validation.checked_records} records checked): {validation.valid ? 'All deterministic checks passed.' : 'Issues detected:'}
            </p>
            {validation.issues?.length > 0 && (
              <ul className="list-disc pl-5 mt-1 space-y-0.5">
                {validation.issues.map((iss: string, i: number) => <li key={i}>{iss}</li>)}
              </ul>
            )}
          </div>
        )}
      </Card>

      {/* Payroll Records Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-5 space-y-2.5">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-9" />)}</div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 border-b border-slate-200/80 dark:border-slate-800">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Employee</th>
                    <th className="px-4 py-3 font-semibold">Department</th>
                    <th className="px-4 py-3 font-semibold text-right">Basic</th>
                    <th className="px-4 py-3 font-semibold text-right">Overtime</th>
                    <th className="px-4 py-3 font-semibold text-right">Bonuses</th>
                    <th className="px-4 py-3 font-semibold text-right">Statutory</th>
                    <th className="px-4 py-3 font-semibold text-right">Gross</th>
                    <th className="px-4 py-3 font-semibold text-right">Net Pay</th>
                    <th className="px-4 py-3 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(recordsData?.items || []).map((r: any) => (
                    <tr key={r.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="px-4 py-2.5">
                        <p className="font-semibold">{r.full_name}</p>
                        <p className="text-[11px] text-slate-500">{r.employee_code}{r.payment_sequence > 1 ? ` (Seq #${r.payment_sequence})` : ''}</p>
                      </td>
                      <td className="px-4 py-2.5">{r.department_name}</td>
                      <td className="px-4 py-2.5 text-right">{formatMYR(r.basic_salary)}</td>
                      <td className="px-4 py-2.5 text-right">{formatMYR(r.overtime_pay)}</td>
                      <td className="px-4 py-2.5 text-right">{formatMYR(r.bonuses)}</td>
                      <td className="px-4 py-2.5 text-right text-amber-600">{formatMYR(r.statutory_deductions)}</td>
                      <td className="px-4 py-2.5 text-right font-medium">{formatMYR(r.gross_salary)}</td>
                      <td className={`px-4 py-2.5 text-right font-semibold ${r.net_salary < 0 ? 'text-red-600' : 'text-emerald-600'}`}>
                        {formatMYR(r.net_salary)}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex gap-1">
                          {currentPeriod && !['Approved', 'Paid'].includes(currentPeriod.status) && (
                            <button
                              onClick={() => {
                                setEditRec(r);
                                setEditForm({
                                  overtime_hours: String(r.overtime_hours),
                                  bonuses: String(r.bonuses),
                                  unpaid_leave_days: String(r.unpaid_leave_days),
                                  other_deductions: String(r.other_deductions),
                                });
                              }}
                              className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500"
                              title="Edit payroll components"
                            >
                              <Edit2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                          <button
                            onClick={() => openPayslip(r.id)}
                            className="p-1.5 rounded-md hover:bg-indigo-50 text-[#6366F1]"
                            title="View printable payslip"
                          >
                            <Printer className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {recordsData && (
              <div className="px-4 py-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
                <span>Page {recordsData.page} of {recordsData.total_pages} ({recordsData.total} records)</span>
                <div className="flex gap-1.5">
                  <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                  <Button size="sm" variant="outline" disabled={page >= recordsData.total_pages} onClick={() => setPage((p) => p + 1)}>Next</Button>
                </div>
              </div>
            )}
          </>
        )}
      </Card>

      {/* New Period Modal */}
      {newPeriodOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setNewPeriodOpen(false)} />
          <Card className="relative z-10 w-full max-w-sm p-6">
            <h2 className="text-base font-semibold mb-4">Create Payroll Period</h2>
            <form onSubmit={handleCreatePeriod} className="space-y-3 text-xs">
              <div>
                <label className="block font-medium mb-1">Year</label>
                <input type="number" min={2024} max={2035} value={newYear} onChange={(e) => setNewYear(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Month (1–12)</label>
                <input type="number" min={1} max={12} value={newMonth} onChange={(e) => setNewMonth(Number(e.target.value))} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setNewPeriodOpen(false)}>Cancel</Button>
                <Button type="submit" disabled={busy}>Create Period</Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {/* Edit Record Modal */}
      {editRec && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setEditRec(null)} />
          <Card className="relative z-10 w-full max-w-md p-6">
            <h2 className="text-base font-semibold mb-1">Edit Payroll — {editRec.full_name}</h2>
            <p className="text-xs text-slate-500 mb-4">{editRec.employee_code} · Recalculates Decimal totals & statutory deductions</p>
            <form onSubmit={handleSaveEdit} className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="block font-medium mb-1">Overtime Hours</label>
                <input type="number" step="0.5" min="0" value={editForm.overtime_hours} onChange={(e) => setEditForm({ ...editForm, overtime_hours: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Bonuses (MYR)</label>
                <input type="number" step="0.01" min="0" value={editForm.bonuses} onChange={(e) => setEditForm({ ...editForm, bonuses: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Unpaid Leave Days</label>
                <input type="number" step="0.5" min="0" value={editForm.unpaid_leave_days} onChange={(e) => setEditForm({ ...editForm, unpaid_leave_days: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Other Deductions (MYR)</label>
                <input type="number" step="0.01" min="0" value={editForm.other_deductions} onChange={(e) => setEditForm({ ...editForm, other_deductions: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div className="col-span-2 flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setEditRec(null)}>Cancel</Button>
                <Button type="submit" disabled={busy}>Recalculate & Save</Button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {/* Printable Payslip Modal */}
      {payslip && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-900/50 no-print" onClick={() => setPayslip(null)} />
          <Card className="relative z-10 w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between border-b border-slate-200 dark:border-slate-800 pb-4 mb-4">
              <div>
                <h2 className="text-lg font-bold">{payslip.company_name}</h2>
                <p className="text-xs text-slate-500">Official Electronic Payslip · Period {payslip.period_code} · Pay Date {payslip.pay_date}</p>
              </div>
              <div className="flex items-center gap-2 no-print">
                <Button size="sm" onClick={() => window.print()}><Printer className="h-3.5 w-3.5" /> Print / PDF</Button>
                <button onClick={() => setPayslip(null)} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"><X className="h-4 w-4" /></button>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs mb-5 bg-slate-50 dark:bg-slate-800/50 p-3.5 rounded-lg">
              <div><span className="text-slate-500">Employee:</span> <strong>{payslip.employee.full_name}</strong> ({payslip.employee.employee_code})</div>
              <div><span className="text-slate-500">Department:</span> <strong>{payslip.employee.department}</strong></div>
              <div><span className="text-slate-500">Job Title:</span> {payslip.employee.job_title}</div>
              <div><span className="text-slate-500">Bank Account:</span> <span className="font-mono">{payslip.employee.bank_account_masked}</span></div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <div>
                <h3 className="font-semibold text-slate-700 dark:text-slate-300 mb-2">Earnings</h3>
                <div className="space-y-1.5 border border-slate-200 dark:border-slate-800 rounded-lg p-3">
                  <div className="flex justify-between"><span>Basic Salary</span><span>{formatMYR(payslip.earnings.basic_salary)}</span></div>
                  <div className="flex justify-between"><span>Allowances</span><span>{formatMYR(payslip.earnings.allowances)}</span></div>
                  <div className="flex justify-between"><span>Overtime ({payslip.earnings.overtime_hours} hrs)</span><span>{formatMYR(payslip.earnings.overtime_pay)}</span></div>
                  <div className="flex justify-between"><span>Bonuses</span><span>{formatMYR(payslip.earnings.bonuses)}</span></div>
                  <div className="flex justify-between font-bold pt-2 border-t border-slate-100 dark:border-slate-800">
                    <span>Gross Salary</span><span>{formatMYR(payslip.earnings.gross_salary)}</span>
                  </div>
                </div>
              </div>

              <div>
                <h3 className="font-semibold text-slate-700 dark:text-slate-300 mb-2">Deductions</h3>
                <div className="space-y-1.5 border border-slate-200 dark:border-slate-800 rounded-lg p-3">
                  {payslip.deductions.map((d: any, i: number) => (
                    <div key={i} className="flex justify-between">
                      <span>{d.component_name}</span>
                      <span>{formatMYR(d.employee_amount)}</span>
                    </div>
                  ))}
                  <div className="flex justify-between font-bold pt-2 border-t border-slate-100 dark:border-slate-800">
                    <span>Total Deductions</span><span>{formatMYR(payslip.summary.total_deductions)}</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="mt-5 p-4 rounded-xl bg-indigo-50 dark:bg-indigo-950/50 flex items-center justify-between">
              <span className="text-sm font-semibold text-indigo-950 dark:text-indigo-200">Net Take-Home Pay</span>
              <span className="text-xl font-bold text-[#6366F1]">{formatMYR(payslip.summary.net_salary)}</span>
            </div>
            <p className="text-[11px] text-slate-400 mt-3">{payslip.disclaimer}</p>
          </Card>
        </div>
      )}
    </div>
  );
}
