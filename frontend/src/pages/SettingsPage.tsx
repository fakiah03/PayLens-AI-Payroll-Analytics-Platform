import React, { useEffect, useState } from 'react';
import { Save, Shield, UserPlus } from 'lucide-react';
import { apiFetch } from '../lib/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { Badge, Button, Card, Skeleton } from '../components/ui';

export default function SettingsPage() {
  const { user } = useAuth();
  const { toast } = useToast();
  const isAdmin = user?.role === 'admin';

  const [settings, setSettings] = useState<any[]>([]);
  const [users, setUsers] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [epfRate, setEpfRate] = useState('0.11');
  const [socsoRate, setSocsoRate] = useState('0.005');
  const [eisRate, setEisRate] = useState('0.002');
  const [effDate, setEffDate] = useState('2025-01-01');
  const [newUser, setNewUser] = useState({ email: '', full_name: '', password: '', role_name: 'payroll_officer' });

  const loadAll = async () => {
    setLoading(true);
    try {
      const s = await apiFetch<any[]>('/api/admin/settings');
      setSettings(s);
      const stat = s.find((x) => x.key === 'malaysia_statutory_rules');
      if (stat?.value) {
        setEpfRate(String(stat.value.epf?.employee_rate ?? '0.11'));
        setSocsoRate(String(stat.value.socso?.employee_rate ?? '0.005'));
        setEisRate(String(stat.value.eis?.employee_rate ?? '0.002'));
        setEffDate(stat.effective_date || '2025-01-01');
      }
      if (isAdmin) {
        const u = await apiFetch<any[]>('/api/admin/users');
        setUsers(u);
      }
    } catch (e: any) {
      toast('Failed to load settings', 'error', e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [isAdmin]);

  const handleSaveStatutory = async (e: React.FormEvent) => {
    e.preventDefault();
    const stat = settings.find((x) => x.key === 'malaysia_statutory_rules');
    if (!stat) return;
    const updated = {
      ...stat.value,
      effective_date: effDate,
      epf: { ...stat.value.epf, employee_rate: epfRate },
      socso: { ...stat.value.socso, employee_rate: socsoRate },
      eis: { ...stat.value.eis, employee_rate: eisRate },
    };
    try {
      await apiFetch('/api/admin/settings/malaysia_statutory_rules', {
        method: 'PUT',
        body: JSON.stringify({ value: updated, effective_date: effDate }),
      });
      toast('Statutory rules updated', 'success', `Effective date ${effDate}`);
      loadAll();
    } catch (err: any) {
      toast('Update failed', 'error', err.message);
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/api/admin/users', { method: 'POST', body: JSON.stringify(newUser) });
      toast('User account created', 'success');
      setNewUser({ email: '', full_name: '', password: '', role_name: 'payroll_officer' });
      loadAll();
    } catch (err: any) {
      toast('Create user failed', 'error', err.message);
    }
  };

  if (loading) return <Skeleton className="h-80" />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">System Settings & Access Control</h1>
        <p className="text-xs text-slate-500 mt-0.5">
          Configure effective-dated Malaysian statutory payroll deduction estimates and role-based user accounts
        </p>
      </div>

      {/* Statutory Rules */}
      <Card className="p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-sm font-semibold">Malaysian Statutory Deduction Rules (Demo Estimates)</h2>
            <p className="text-xs text-slate-500">Configurable effective-dated rates applied during Decimal payroll calculation</p>
          </div>
          <Badge tone="indigo">Effective {effDate}</Badge>
        </div>
        <form onSubmit={handleSaveStatutory} className="grid grid-cols-1 sm:grid-cols-4 gap-4 text-xs">
          <div>
            <label className="block font-medium mb-1">Effective Date</label>
            <input type="date" disabled={!isAdmin} value={effDate} onChange={(e) => setEffDate(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 disabled:opacity-60" />
          </div>
          <div>
            <label className="block font-medium mb-1">EPF / KWSP Employee Rate</label>
            <input type="text" disabled={!isAdmin} value={epfRate} onChange={(e) => setEpfRate(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 disabled:opacity-60" />
          </div>
          <div>
            <label className="block font-medium mb-1">SOCSO / PERKESO Rate</label>
            <input type="text" disabled={!isAdmin} value={socsoRate} onChange={(e) => setSocsoRate(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 disabled:opacity-60" />
          </div>
          <div>
            <label className="block font-medium mb-1">EIS / SIP Employee Rate</label>
            <input type="text" disabled={!isAdmin} value={eisRate} onChange={(e) => setEisRate(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950 disabled:opacity-60" />
          </div>
          {isAdmin && (
            <div className="sm:col-span-4 flex justify-end">
              <Button type="submit" size="sm"><Save className="h-3.5 w-3.5" /> Save Statutory Rules</Button>
            </div>
          )}
        </form>
      </Card>

      {/* Admin User Management */}
      {isAdmin && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card className="p-5 lg:col-span-2 overflow-hidden">
            <h2 className="text-sm font-semibold mb-3 flex items-center gap-1.5">
              <Shield className="h-4 w-4 text-[#6366F1]" /> Authorised Users & Roles
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Name</th>
                    <th className="px-3 py-2.5 font-semibold">Email</th>
                    <th className="px-3 py-2.5 font-semibold">Role</th>
                    <th className="px-3 py-2.5 font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="px-3 py-2.5 font-medium">{u.full_name}</td>
                      <td className="px-3 py-2.5 text-slate-500">{u.email}</td>
                      <td className="px-3 py-2.5"><Badge tone="indigo">{u.role.replace('_', ' ')}</Badge></td>
                      <td className="px-3 py-2.5"><Badge tone={u.is_active ? 'success' : 'danger'}>{u.is_active ? 'Active' : 'Inactive'}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card className="p-5">
            <h2 className="text-sm font-semibold mb-3 flex items-center gap-1.5">
              <UserPlus className="h-4 w-4 text-[#6366F1]" /> Provision New User
            </h2>
            <form onSubmit={handleCreateUser} className="space-y-3 text-xs">
              <div>
                <label className="block font-medium mb-1">Full Name</label>
                <input required value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Work Email</label>
                <input type="email" required value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Temporary Password (min 8 chars)</label>
                <input type="password" minLength={8} required value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950" />
              </div>
              <div>
                <label className="block font-medium mb-1">Role</label>
                <select value={newUser.role_name} onChange={(e) => setNewUser({ ...newUser, role_name: e.target.value })} className="w-full px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-950">
                  <option value="admin">Admin</option>
                  <option value="payroll_officer">Payroll Officer</option>
                  <option value="data_analyst">Data Analyst</option>
                  <option value="employee">Employee</option>
                </select>
              </div>
              <Button type="submit" size="sm" className="w-full">Create Account</Button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
