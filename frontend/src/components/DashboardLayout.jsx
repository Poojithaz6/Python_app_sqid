import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  FolderKanban,
  Link2,
  LogOut,
  Menu,
  Share2,
  ShieldCheck,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useWorkspaces } from '../context/WorkspaceContext';
import { getInitials } from '../utils/formatters';
import { RoleBadge } from './RoleBadge';

export default function DashboardLayout() {
  const { user, logout } = useAuth();
  const { workspaces, selectedWorkspaceId, setSelectedWorkspaceId } = useWorkspaces();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const role = user?.role;
  const isAdmin = role === 'Admin';

  async function handleLogout() {
    await logout();
    navigate('/login', { replace: true });
  }

  const navItems = [];
  if (isAdmin) {
    navItems.push({ to: '/admin/users', label: 'Company Users', icon: Users });
  } else {
    navItems.push({ to: '/links', label: 'Links', icon: Link2 });
    navItems.push({ to: '/workspaces', label: 'Workspaces', icon: FolderKanban });
    navItems.push({ to: '/shared', label: 'Shared With Me', icon: Share2 });
    if (role === 'Coordinator' || role === 'Member') {
      navItems.push({ to: '/trash', label: 'Trash', icon: Trash2 });
    }
  }
  navItems.push({ to: '/security', label: 'Account & Security', icon: ShieldCheck });

  return (
    <div className="app-shell">
      <div
        className={`sidebar-overlay ${sidebarOpen ? 'open' : ''}`}
        onClick={() => setSidebarOpen(false)}
      />

      <aside className={`sidebar ${sidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
          <div className="brand-mark">
            <span className="brand-badge">S</span>
            <span>SNIP</span>
          </div>
          <button
            type="button"
            className="mobile-menu-btn"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <div className="sidebar-company">
          <div className="sidebar-company-name">{user?.company_name || 'Company Workspace'}</div>
          <div className="sidebar-company-domain">{user?.company_domain || user?.email}</div>
        </div>

        <nav className="sidebar-nav" aria-label="Primary Navigation">
          <div className="nav-section-label">
            {isAdmin ? 'Administration' : 'Workspace'}
          </div>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <button
            type="button"
            className="btn btn-secondary"
            style={{ width: '100%' }}
            onClick={handleLogout}
          >
            <LogOut size={16} />
            Sign Out
          </button>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>

            {!isAdmin && (
              <div className="workspace-switcher">
                <label
                  htmlFor="topbar-workspace-select"
                  style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--text-muted)' }}
                >
                  Workspace:
                </label>
                <select
                  id="topbar-workspace-select"
                  value={selectedWorkspaceId}
                  onChange={(e) => setSelectedWorkspaceId(e.target.value)}
                  disabled={workspaces.length === 0}
                >
                  {workspaces.length === 0 ? (
                    <option value="">No assigned workspaces</option>
                  ) : (
                    workspaces.map((ws) => (
                      <option key={ws.id} value={ws.id}>
                        {ws.name} ({ws.link_count ?? 0})
                      </option>
                    ))
                  )}
                </select>
              </div>
            )}
          </div>

          <div className="topbar-right">
            <div className="user-chip">
              <div className="user-avatar">{getInitials(user?.full_name)}</div>
              <div className="user-meta">
                <span className="user-name">{user?.full_name}</span>
                <span className="user-role">{user?.email}</span>
              </div>
              <RoleBadge role={role} />
            </div>
          </div>
        </header>

        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
