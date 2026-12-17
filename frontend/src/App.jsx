import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { WorkspaceProvider } from './context/WorkspaceContext';
import ProtectedRoute, { getDefaultRouteForRole } from './components/ProtectedRoute';
import DashboardLayout from './components/DashboardLayout';
import LoadingState from './components/LoadingState';

import LoginPage from './pages/auth/LoginPage';
import RegisterPage from './pages/auth/RegisterPage';
import VerifyOtpPage from './pages/auth/VerifyOtpPage';
import ForgotPasswordPage from './pages/auth/ForgotPasswordPage';
import ResetPasswordPage from './pages/auth/ResetPasswordPage';
import AcceptInvitationPage from './pages/auth/AcceptInvitationPage';

import AdminUsersPage from './pages/admin/AdminUsersPage';
import WorkspacesPage from './pages/workspaces/WorkspacesPage';
import WorkspaceDetailPage from './pages/workspaces/WorkspaceDetailPage';
import LinksPage from './pages/links/LinksPage';
import LinkDetailPage from './pages/links/LinkDetailPage';
import SharedLinksPage from './pages/links/SharedLinksPage';
import TrashPage from './pages/links/TrashPage';
import SecurityPage from './pages/SecurityPage';

function HomeRedirect() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState message="Loading SNIP..." />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={getDefaultRouteForRole(user.role)} replace />;
}

function PublicOnlyRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <LoadingState message="Checking session..." />
      </div>
    );
  }
  if (user) {
    return <Navigate to={getDefaultRouteForRole(user.role)} replace />;
  }
  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <WorkspaceProvider>
          <Routes>
            <Route
              path="/login"
              element={
                <PublicOnlyRoute>
                  <LoginPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/register"
              element={
                <PublicOnlyRoute>
                  <RegisterPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/verify-otp"
              element={
                <PublicOnlyRoute>
                  <VerifyOtpPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/forgot-password"
              element={
                <PublicOnlyRoute>
                  <ForgotPasswordPage />
                </PublicOnlyRoute>
              }
            />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/accept-invitation" element={<AcceptInvitationPage />} />

            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <DashboardLayout />
                </ProtectedRoute>
              }
            >
              <Route index element={<HomeRedirect />} />

              <Route
                path="admin/users"
                element={
                  <ProtectedRoute allowedRoles={['Admin']}>
                    <AdminUsersPage />
                  </ProtectedRoute>
                }
              />

              <Route
                path="workspaces"
                element={
                  <ProtectedRoute allowedRoles={['Coordinator', 'Member', 'Viewer']}>
                    <WorkspacesPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="workspaces/:workspaceId"
                element={
                  <ProtectedRoute allowedRoles={['Coordinator', 'Member', 'Viewer']}>
                    <WorkspaceDetailPage />
                  </ProtectedRoute>
                }
              />

              <Route
                path="links"
                element={
                  <ProtectedRoute allowedRoles={['Coordinator', 'Member', 'Viewer']}>
                    <LinksPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="links/:linkId"
                element={
                  <ProtectedRoute allowedRoles={['Coordinator', 'Member', 'Viewer']}>
                    <LinkDetailPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="shared"
                element={
                  <ProtectedRoute allowedRoles={['Coordinator', 'Member', 'Viewer']}>
                    <SharedLinksPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="trash"
                element={
                  <ProtectedRoute allowedRoles={['Coordinator', 'Member']}>
                    <TrashPage />
                  </ProtectedRoute>
                }
              />

              <Route
                path="security"
                element={
                  <ProtectedRoute>
                    <SecurityPage />
                  </ProtectedRoute>
                }
              />
            </Route>

            <Route path="*" element={<HomeRedirect />} />
          </Routes>
        </WorkspaceProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
