import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ToastProvider } from './context/ToastContext';
import Layout from './components/Layout';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import EmployeesPage from './pages/EmployeesPage';
import PayrollPage from './pages/PayrollPage';
import MyPayslipsPage from './pages/MyPayslipsPage';
import AnomaliesPage from './pages/AnomaliesPage';
import ForecastingPage from './pages/ForecastingPage';
import AnalyticsPage from './pages/AnalyticsPage';
import AssistantPage from './pages/AssistantPage';
import ReportsPage from './pages/ReportsPage';
import AuditLogsPage from './pages/AuditLogsPage';
import SettingsPage from './pages/SettingsPage';

function ProtectedRoute({ children, roles }: { children: React.ReactNode; roles?: string[] }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] dark:bg-slate-950 text-sm text-slate-500">
        Loading PayLens AI...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) {
    return <Navigate to={user.role === 'employee' ? '/my-payslips' : '/'} replace />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><DashboardPage /></ProtectedRoute>} />
              <Route path="employees" element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><EmployeesPage /></ProtectedRoute>} />
              <Route path="payroll" element={<ProtectedRoute roles={['admin', 'payroll_officer']}><PayrollPage /></ProtectedRoute>} />
              <Route path="my-payslips" element={<ProtectedRoute roles={['employee']}><MyPayslipsPage /></ProtectedRoute>} />
              <Route path="analytics" element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><AnalyticsPage /></ProtectedRoute>} />
              <Route path="anomalies" element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><AnomaliesPage /></ProtectedRoute>} />
              <Route path="forecasting" element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><ForecastingPage /></ProtectedRoute>} />
              <Route path="assistant" element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><AssistantPage /></ProtectedRoute>} />
              <Route path="reports" element={<ProtectedRoute roles={['admin', 'payroll_officer', 'data_analyst']}><ReportsPage /></ProtectedRoute>} />
              <Route path="audit-logs" element={<ProtectedRoute roles={['admin']}><AuditLogsPage /></ProtectedRoute>} />
              <Route path="settings" element={<ProtectedRoute roles={['admin', 'payroll_officer']}><SettingsPage /></ProtectedRoute>} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
