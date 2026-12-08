import React, { useEffect, useState } from 'react';
import { FileSpreadsheet, FileText, Download } from 'lucide-react';
import { apiFetch, downloadFile } from '../lib/api';
import { useToast } from '../context/ToastContext';
import { Button, Card } from '../components/ui';

export default function ReportsPage() {
  const { toast } = useToast();
  const [catalog, setCatalog] = useState<any[]>([]);
  const [departments, setDepartments] = useState<any[]>([]);
  const [periodCode, setPeriodCode] = useState('');
  const [deptId, setDeptId] = useState('');
  const [busyKey, setBusyKey] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<any[]>('/api/reports/catalog').then(setCatalog).catch(() => {});
    apiFetch<any[]>('/api/employees/departments').then(setDepartments).catch(() => {});
  }, []);

  const handleExport = async (key: string, fmt: string) => {
    setBusyKey(`${key}-${fmt}`);
    try {
      const p = new URLSearchParams({ format: fmt });
      if (periodCode) p.set('period_code', periodCode);
      if (deptId) p.set('department_id', deptId);
      await downloadFile(`/api/reports/export/${key}?${p.toString()}`, `paylens_${key}.${fmt}`);
      toast('Report downloaded', 'success', `${key}.${fmt.toUpperCase()}`);
    } catch (e: any) {
      toast('Export failed', 'error', e.message);
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Reports & Export Centre</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Generate role-authorised payroll, department, anomaly, forecast, and overtime reports in PDF, Excel, or CSV
        </p>
      </div>

      <Card className="p-4 flex flex-wrap items-center gap-3 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-medium text-slate-500">Period Filter (YYYY-MM):</span>
          <input
            type="text"
            placeholder="e.g. 2026-11 (optional)"
            value={periodCode}
            onChange={(e) => setPeriodCode(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
          />
        </div>
        <div className="flex items-center gap-2">
          <span className="font-medium text-slate-500">Department:</span>
          <select value={deptId} onChange={(e) => setDeptId(e.target.value)} className="px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
            <option value="">All Departments</option>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </div>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {catalog.map((rep) => (
          <Card key={rep.key} className="p-5 flex flex-col justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="h-10 w-10 rounded-xl bg-indigo-50 dark:bg-indigo-950/60 text-[#6366F1] flex items-center justify-center shrink-0">
                <FileSpreadsheet className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold">{rep.name}</h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Includes generation timestamp, applied filters, and RBAC audit logging.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
              {rep.formats.map((fmt: string) => (
                <Button
                  key={fmt}
                  size="sm"
                  variant={fmt === 'pdf' ? 'primary' : 'outline'}
                  disabled={busyKey === `${rep.key}-${fmt}`}
                  onClick={() => handleExport(rep.key, fmt)}
                >
                  {fmt === 'pdf' ? <FileText className="h-3.5 w-3.5" /> : <Download className="h-3.5 w-3.5" />}
                  {fmt.toUpperCase()}
                </Button>
              ))}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
