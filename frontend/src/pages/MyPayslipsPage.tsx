import React, { useEffect, useState } from 'react';
import { Printer, FileText, X } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { formatMYR } from '../lib/format';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, EmptyState, Skeleton, statusTone } from '../components/ui';

export default function MyPayslipsPage() {
  const { toast } = useToast();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<any>(null);

  useEffect(() => {
    apiFetch('/api/payroll/my-payslips')
      .then(setData)
      .catch((e) => toast('Failed to load payslips', 'error', e.message))
      .finally(() => setLoading(false));
  }, []);

  const openPayslip = async (id: number) => {
    try {
      const res = await apiFetch(`/api/payroll/records/${id}/payslip`);
      setSelected(res);
    } catch (e: any) {
      toast('Could not load payslip', 'error', e.message);
    }
  };

  if (loading) return <Skeleton className="h-72" />;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">My Payslips</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Self-service payroll portal · Access restricted strictly to your own compensation records
        </p>
      </div>

      {data?.employee && (
        <Card className="p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div><span className="text-slate-500 block">Employee</span><strong>{data.employee.full_name} ({data.employee.employee_code})</strong></div>
          <div><span className="text-slate-500 block">Department</span><strong>{data.employee.department}</strong></div>
          <div><span className="text-slate-500 block">Job Title</span><strong>{data.employee.job_title}</strong></div>
          <div><span className="text-slate-500 block">Bank Account</span><strong className="font-mono">{data.employee.bank_account_masked}</strong></div>
        </Card>
      )}

      <Card className="overflow-hidden">
        {!data?.payslips?.length ? (
          <EmptyState icon={FileText} title="No payslips available" description="Your monthly payslips will appear here once payroll is processed." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3 font-semibold">Period</th>
                  <th className="px-4 py-3 font-semibold">Pay Date</th>
                  <th className="px-4 py-3 font-semibold text-right">Basic</th>
                  <th className="px-4 py-3 font-semibold text-right">Overtime</th>
                  <th className="px-4 py-3 font-semibold text-right">Bonuses</th>
                  <th className="px-4 py-3 font-semibold text-right">Gross</th>
                  <th className="px-4 py-3 font-semibold text-right">Net Pay</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold text-right">Payslip</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.payslips.map((p: any) => (
                  <tr key={p.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                    <td className="px-4 py-3 font-semibold">{p.period_code}</td>
                    <td className="px-4 py-3 text-slate-500">{p.pay_date}</td>
                    <td className="px-4 py-3 text-right">{formatMYR(p.basic_salary)}</td>
                    <td className="px-4 py-3 text-right">{formatMYR(p.overtime_pay)}</td>
                    <td className="px-4 py-3 text-right">{formatMYR(p.bonuses)}</td>
                    <td className="px-4 py-3 text-right">{formatMYR(p.gross_salary)}</td>
                    <td className="px-4 py-3 text-right font-semibold text-emerald-600">{formatMYR(p.net_salary)}</td>
                    <td className="px-4 py-3"><Badge tone={statusTone(p.status)}>{p.status}</Badge></td>
                    <td className="px-4 py-3 text-right">
                      <Button size="sm" variant="outline" onClick={() => openPayslip(p.id)}>
                        <Printer className="h-3.5 w-3.5" /> View / Print
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-900/50 no-print" onClick={() => setSelected(null)} />
          <Card className="relative z-10 w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between border-b border-slate-200 dark:border-slate-800 pb-4 mb-4">
              <div>
                <h2 className="text-lg font-bold">{selected.company_name}</h2>
                <p className="text-xs text-slate-500">Payslip · Period {selected.period_code} · Pay Date {selected.pay_date}</p>
              </div>
              <div className="flex gap-2 no-print">
                <Button size="sm" onClick={() => window.print()}><Printer className="h-3.5 w-3.5" /> Print / Save PDF</Button>
                <button onClick={() => setSelected(null)} className="p-1.5 rounded-lg"><X className="h-4 w-4" /></button>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <div className="space-y-1.5 border border-slate-200 dark:border-slate-800 rounded-lg p-3">
                <p className="font-semibold mb-1">Earnings</p>
                <div className="flex justify-between"><span>Basic Salary</span><span>{formatMYR(selected.earnings.basic_salary)}</span></div>
                <div className="flex justify-between"><span>Allowances</span><span>{formatMYR(selected.earnings.allowances)}</span></div>
                <div className="flex justify-between"><span>Overtime</span><span>{formatMYR(selected.earnings.overtime_pay)}</span></div>
                <div className="flex justify-between"><span>Bonuses</span><span>{formatMYR(selected.earnings.bonuses)}</span></div>
                <div className="flex justify-between font-bold pt-2 border-t border-slate-100"><span>Gross Salary</span><span>{formatMYR(selected.earnings.gross_salary)}</span></div>
              </div>
              <div className="space-y-1.5 border border-slate-200 dark:border-slate-800 rounded-lg p-3">
                <p className="font-semibold mb-1">Deductions</p>
                {selected.deductions.map((d: any, i: number) => (
                  <div key={i} className="flex justify-between"><span>{d.component_name}</span><span>{formatMYR(d.employee_amount)}</span></div>
                ))}
                <div className="flex justify-between font-bold pt-2 border-t border-slate-100"><span>Total Deductions</span><span>{formatMYR(selected.summary.total_deductions)}</span></div>
              </div>
            </div>
            <div className="mt-4 p-4 rounded-xl bg-indigo-50 dark:bg-indigo-950/50 flex justify-between items-center">
              <span className="text-sm font-semibold">Net Pay</span>
              <span className="text-xl font-bold text-[#6366F1]">{formatMYR(selected.summary.net_salary)}</span>
            </div>
            <p className="text-[11px] text-slate-400 mt-3">{selected.disclaimer}</p>
          </Card>
        </div>
      )}
    </div>
  );
}
