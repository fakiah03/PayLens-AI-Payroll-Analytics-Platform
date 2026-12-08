import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Plus,
  Search,
  Upload,
  Download,
  Eye,
  Edit2,
  Archive,
  X,
  Users,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import { apiFetch, downloadFile } from '../lib/api';
import { formatMYR } from '../lib/format';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, EmptyState, Skeleton, riskTone, statusTone } from '../components/ui';

export default function EmployeesPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const [searchParams] = useSearchParams();
  const canWrite = user?.role === 'admin' || user?.role === 'payroll_officer';

  const [departments, setDepartments] = useState<any[]>([]);
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState(searchParams.get('search') || '');
  const [deptId, setDeptId] = useState('');
  const [empType, setEmpType] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);

  const [profile, setProfile] = useState<any>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<any>(null);
  const [form, setForm] = useState({
    employee_code: '',
    full_name: '',
    email: '',
    department_id: '',
    job_title: '',
    employment_type: 'Full-Time',
    joining_date: '2026-01-15',
    basic_salary: '5500',
    allowances: '400',
    status: 'Active',
  });

  const loadEmployees = () => {
    setLoading(true);
    const p = new URLSearchParams({ page: String(page), page_size: '15' });
    if (search.trim()) p.set('search', search.trim());
    if (deptId) p.set('department_id', deptId);
    if (empType) p.set('employment_type', empType);
    if (statusFilter) p.set('status', statusFilter);
    apiFetch(`/api/employees?${p.toString()}`)
      .then(setData)
      .catch((e) => toast('Failed to load employees', 'error', e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    apiFetch<any[]>('/api/employees/departments').then(setDepartments).catch(() => {});
  }, []);

  useEffect(() => {
    loadEmployees();
  }, [page, deptId, empType, statusFilter]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    loadEmployees();
  };

  const openCreate = () => {
    setEditing(null);
    setForm({
      employee_code: `EMP-${Math.floor(2000 + Math.random() * 7000)}`,
      full_name: '',
      email: '',
      department_id: departments[0]?.id ? String(departments[0].id) : '',
      job_title: '',
      employment_type: 'Full-Time',
      joining_date: new Date().toISOString().slice(0, 10),
      basic_salary: '5000',
      allowances: '400',
      status: 'Active',
    });
    setModalOpen(true);
  };

  const openEdit = (emp: any) => {
    setEditing(emp);
    setForm({
      employee_code: emp.employee_code,
      full_name: emp.full_name,
      email: emp.email,
      department_id: String(emp.department_id),
      job_title: emp.job_title,
      employment_type: emp.employment_type,
      joining_date: emp.joining_date,
      basic_salary: String(emp.basic_salary),
      allowances: String(emp.allowances),
      status: emp.status,
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const body = {
        ...form,
        department_id: Number(form.department_id),
        basic_salary: Number(form.basic_salary),
        allowances: Number(form.allowances),
      };
      if (editing) {
        await apiFetch(`/api/employees/${editing.id}`, { method: 'PUT', body: JSON.stringify(body) });
        toast('Employee updated', 'success');
      } else {
        await apiFetch('/api/employees', { method: 'POST', body: JSON.stringify(body) });
        toast('Employee added', 'success');
      }
      setModalOpen(false);
      loadEmployees();
    } catch (err: any) {
      toast('Save failed', 'error', err.message);
    }
  };

  const handleArchive = async (emp: any) => {
    if (!confirm(`Archive employee ${emp.full_name} (${emp.employee_code})?`)) return;
    try {
      await apiFetch(`/api/employees/${emp.id}`, { method: 'DELETE' });
      toast('Employee archived', 'success');
      loadEmployees();
    } catch (err: any) {
      toast('Archive failed', 'error', err.message);
    }
  };

  const handleCsvImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const res = await apiFetch('/api/employees/import-csv', { method: 'POST', body: fd });
      toast('CSV import complete', 'success', `Created ${res.created}, skipped ${res.skipped}`);
      loadEmployees();
    } catch (err: any) {
      toast('Import failed', 'error', err.message);
    } finally {
      e.target.value = '';
    }
  };

  const openProfile = async (empId: number) => {
    try {
      const p = await apiFetch(`/api/employees/${empId}`);
      setProfile(p);
    } catch (err: any) {
      toast('Could not load profile', 'error', err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Employee Directory</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            {data?.total ?? 0} total workforce records across {departments.length} departments
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => downloadFile('/api/employees/export-csv', 'paylens_employees.csv').catch((e) => toast('Export failed', 'error', e.message))}
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </Button>
          {canWrite && (
            <>
              <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-50 cursor-pointer">
                <Upload className="h-3.5 w-3.5" /> Import CSV
                <input type="file" accept=".csv" onChange={handleCsvImport} className="hidden" />
              </label>
              <Button size="sm" onClick={openCreate}>
                <Plus className="h-3.5 w-3.5" /> Add Employee
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Filters */}
      <Card className="p-3.5">
        <form onSubmit={handleSearchSubmit} className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by ID, name, email, or title..."
              className="w-full pl-9 pr-3 py-1.5 text-sm rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950"
            />
          </div>
          <select value={deptId} onChange={(e) => { setDeptId(e.target.value); setPage(1); }} className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-2">
            <option value="">All Departments</option>
            {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <select value={empType} onChange={(e) => { setEmpType(e.target.value); setPage(1); }} className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-2">
            <option value="">All Employment Types</option>
            <option value="Full-Time">Full-Time</option>
            <option value="Contract">Contract</option>
            <option value="Part-Time">Part-Time</option>
            <option value="Executive">Executive</option>
          </select>
          <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }} className="text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-2">
            <option value="">All Statuses</option>
            <option value="Active">Active</option>
            <option value="On Leave">On Leave</option>
            <option value="Archived">Archived</option>
          </select>
          <Button type="submit" size="sm" variant="outline">Search</Button>
        </form>
      </Card>

      {/* Table */}
      <Card className="overflow-hidden">
        {loading ? (
          <div className="p-5 space-y-3">
            {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-10" />)}
          </div>
        ) : !data?.items?.length ? (
          <EmptyState icon={Users} title="No employees found" description="Try adjusting your search or filter criteria." />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 border-b border-slate-200/80 dark:border-slate-800">
                  <tr>
                    <th className="px-4 py-3 font-semibold">Employee</th>
                    <th className="px-4 py-3 font-semibold">Department</th>
                    <th className="px-4 py-3 font-semibold">Job Title</th>
                    <th className="px-4 py-3 font-semibold">Type</th>
                    <th className="px-4 py-3 font-semibold text-right">Basic Salary</th>
                    <th className="px-4 py-3 font-semibold text-right">Allowances</th>
                    <th className="px-4 py-3 font-semibold">Status</th>
                    <th className="px-4 py-3 font-semibold text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.items.map((emp: any) => (
                    <tr key={emp.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900 dark:text-slate-100">{emp.full_name}</p>
                        <p className="text-[11px] text-slate-500">{emp.employee_code} · {emp.email}</p>
                      </td>
                      <td className="px-4 py-3">{emp.department_name}</td>
                      <td className="px-4 py-3">{emp.job_title}</td>
                      <td className="px-4 py-3"><Badge tone="indigo">{emp.employment_type}</Badge></td>
                      <td className="px-4 py-3 text-right font-medium">{formatMYR(emp.basic_salary)}</td>
                      <td className="px-4 py-3 text-right text-slate-500">{formatMYR(emp.allowances)}</td>
                      <td className="px-4 py-3"><Badge tone={statusTone(emp.status)}>{emp.status}</Badge></td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1">
                          <button onClick={() => openProfile(emp.id)} className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500" title="View profile">
                            <Eye className="h-3.5 w-3.5" />
                          </button>
                          {canWrite && (
                            <>
                              <button onClick={() => openEdit(emp)} className="p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500" title="Edit">
                                <Edit2 className="h-3.5 w-3.5" />
                              </button>
                              {emp.status !== 'Archived' && (
                                <button onClick={() => handleArchive(emp)} className="p-1.5 rounded-md hover:bg-red-50 text-red-500" title="Archive">
                                  <Archive className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="px-4 py-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs text-slate-500">
              <span>Page {data.page} of {data.total_pages} ({data.total} records)</span>
              <div className="flex items-center gap-1.5">
                <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  <ChevronLeft className="h-3.5 w-3.5" /> Prev
                </Button>
                <Button size="sm" variant="outline" disabled={page >= data.total_pages} onClick={() => setPage((p) => p + 1)}>
                  Next <ChevronRight className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>

      {/* Employee Profile Drawer */}
      {profile && (
        <div className="fixed inset-0 z-40 flex justify-end">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setProfile(null)} />
          <div className="relative z-10 w-full max-w-2xl bg-white dark:bg-slate-900 h-full overflow-y-auto p-6 shadow-2xl space-y-5">
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-lg font-semibold">{profile.employee.full_name}</h2>
                <p className="text-xs text-slate-500">
                  {profile.employee.employee_code} · {profile.employee.job_title} · {profile.employee.department_name}
                </p>
              </div>
              <button onClick={() => setProfile(null)} className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800">
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Basic Salary</p>
                <p className="font-semibold mt-0.5">{formatMYR(profile.employee.basic_salary)}</p>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Allowances</p>
                <p className="font-semibold mt-0.5">{formatMYR(profile.employee.allowances)}</p>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Joined</p>
                <p className="font-semibold mt-0.5">{profile.employee.joining_date}</p>
              </div>
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/50">
                <p className="text-slate-500">Bank (Masked)</p>
                <p className="font-mono font-semibold mt-0.5">{profile.employee.bank_account_masked}</p>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Salary Trend (MYR)</h3>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={profile.salary_trend || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
                    <XAxis dataKey="period_code" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} width={64} />
                    <Tooltip formatter={(v: any) => formatMYR(v)} />
                    <Line type="monotone" dataKey="gross_salary" name="Gross" stroke="#6366F1" strokeWidth={2} dot={false} />
                    <Line type="monotone" dataKey="net_salary" name="Net" stroke="#10B981" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            {profile.alerts?.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Payroll Anomaly Alerts</h3>
                <div className="space-y-2">
                  {profile.alerts.map((a: any) => (
                    <div key={a.id} className="p-3 rounded-lg border border-amber-200 dark:border-amber-900/60 bg-amber-50/40 dark:bg-amber-950/20 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold">{a.period_code} · {a.anomaly_type}</span>
                        <Badge tone={riskTone(a.risk_level)}>{a.risk_level}</Badge>
                      </div>
                      <p className="text-slate-600 dark:text-slate-400 mt-1">{a.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2">Payroll History</h3>
              <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Period</th>
                      <th className="px-3 py-2 text-right">Basic</th>
                      <th className="px-3 py-2 text-right">OT</th>
                      <th className="px-3 py-2 text-right">Bonus</th>
                      <th className="px-3 py-2 text-right">Net</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(profile.payroll_history || []).slice(0, 12).map((r: any) => (
                      <tr key={r.id}>
                        <td className="px-3 py-2 font-medium">{r.period_code}</td>
                        <td className="px-3 py-2 text-right">{formatMYR(r.basic_salary)}</td>
                        <td className="px-3 py-2 text-right">{formatMYR(r.overtime_pay)}</td>
                        <td className="px-3 py-2 text-right">{formatMYR(r.bonuses)}</td>
                        <td className="px-3 py-2 text-right font-semibold">{formatMYR(r.net_salary)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Add/Edit Employee Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setModalOpen(false)} />
          <Card className="relative z-10 w-full max-w-lg p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold">{editing ? 'Edit Employee' : 'Add New Employee'}</h2>
              <button onClick={() => setModalOpen(false)}><X className="h-4 w-4 text-slate-400" /></button>
            </div>
            <form onSubmit={handleSave} className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 text-xs">
              <div>
                <label className="block font-medium mb-1">Employee ID</label>
                <input disabled={!!editing} required value={form.employee_code} onChange={(e) => setForm({ ...form, employee_code: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 disabled:opacity-60" />
              </div>
              <div>
                <label className="block font-medium mb-1">Full Name</label>
                <input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div className="sm:col-span-2">
                <label className="block font-medium mb-1">Email</label>
                <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Department</label>
                <select required value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                  {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
              <div>
                <label className="block font-medium mb-1">Job Title</label>
                <input required value={form.job_title} onChange={(e) => setForm({ ...form, job_title: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Employment Type</label>
                <select value={form.employment_type} onChange={(e) => setForm({ ...form, employment_type: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                  <option value="Full-Time">Full-Time</option>
                  <option value="Contract">Contract</option>
                  <option value="Part-Time">Part-Time</option>
                  <option value="Executive">Executive</option>
                </select>
              </div>
              <div>
                <label className="block font-medium mb-1">Joining Date</label>
                <input type="date" required value={form.joining_date} onChange={(e) => setForm({ ...form, joining_date: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Basic Salary (MYR)</label>
                <input type="number" step="0.01" min="1" required value={form.basic_salary} onChange={(e) => setForm({ ...form, basic_salary: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Allowances (MYR)</label>
                <input type="number" step="0.01" min="0" required value={form.allowances} onChange={(e) => setForm({ ...form, allowances: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div className="sm:col-span-2 flex justify-end gap-2 pt-3">
                <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
                <Button type="submit">{editing ? 'Save Changes' : 'Create Employee'}</Button>
              </div>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
