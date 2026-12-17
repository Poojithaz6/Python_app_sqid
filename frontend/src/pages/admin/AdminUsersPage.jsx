import { useCallback, useEffect, useMemo, useState } from 'react';
import { Mail, RefreshCw, Search, ShieldOff, UserPlus, XCircle, KeyRound } from 'lucide-react';
import { userService } from '../../services/userService';
import { useAuth } from '../../context/AuthContext';
import { extractApiError } from '../../utils/errors';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import EmptyState from '../../components/EmptyState';
import Modal from '../../components/Modal';
import { RoleBadge, StatusBadge } from '../../components/RoleBadge';

export default function AdminUsersPage() {
  const { user: currentUser } = useAuth();

  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('ALL');
  const [busyUserId, setBusyUserId] = useState('');

  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteForm, setInviteForm] = useState({
    full_name: '',
    email: '',
    role: 'Member',
    invitation_expiry_hours: 24,
  });
  const [inviting, setInviting] = useState(false);
  const [inviteError, setInviteError] = useState('');

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await userService.listUsers();
      setUsers(data);
    } catch (err) {
      setError(extractApiError(err, 'Could not load company users.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase();
    return users.filter((u) => {
      if (roleFilter !== 'ALL' && u.role !== roleFilter) return false;
      if (!q) return true;
      return (
        u.full_name.toLowerCase().includes(q) ||
        u.email.toLowerCase().includes(q) ||
        u.status.toLowerCase().includes(q)
      );
    });
  }, [users, search, roleFilter]);

  const counts = useMemo(() => {
    const total = users.length;
    const active = users.filter((u) => u.status.toLowerCase() === 'active').length;
    const pending = users.filter((u) => u.status.toLowerCase().includes('invite')).length;
    const disabled = users.filter((u) => u.status.toLowerCase() === 'disabled').length;
    return { total, active, pending, disabled };
  }, [users]);

  async function handleInviteSubmit(e) {
    e.preventDefault();
    setInviteError('');
    setInviting(true);
    try {
      const res = await userService.inviteUser({
        full_name: inviteForm.full_name.trim(),
        email: inviteForm.email.trim(),
        role: inviteForm.role,
        invitation_expiry_hours: Number(inviteForm.invitation_expiry_hours),
      });
      setInviteOpen(false);
      setInviteForm({ full_name: '', email: '', role: 'Member', invitation_expiry_hours: 24 });
      setFeedback(res.message || 'Invitation sent successfully.');
      await loadUsers();
    } catch (err) {
      setInviteError(extractApiError(err, 'Could not send invitation.'));
    } finally {
      setInviting(false);
    }
  }

  async function runAction(userId, actionFn, fallbackErr) {
    setError('');
    setFeedback('');
    setBusyUserId(userId);
    try {
      const res = await actionFn();
      setFeedback(res.message || 'Action completed.');
      await loadUsers();
    } catch (err) {
      setError(extractApiError(err, fallbackErr));
    } finally {
      setBusyUserId('');
    }
  }

  function isPendingStatus(status) {
    const s = (status || '').toLowerCase();
    return s.includes('invite') || s === 'pending_confirmation';
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Company Users & Invitations</h1>
          <p className="page-subtitle">
            Invite team members using @{currentUser?.company_domain}, manage roles, and control access
          </p>
        </div>

        <button
          type="button"
          className="btn btn-primary"
          onClick={() => {
            setInviteError('');
            setInviteOpen(true);
          }}
        >
          <UserPlus size={16} />
          Invite User
        </button>
      </div>

      <Banner variant="info">
        Admins manage company users, roles, and invitations. Workspaces and shortened links are managed separately by Coordinators and Members.
      </Banner>

      <div className="grid-4" style={{ marginTop: 18, marginBottom: 20 }}>
        <div className="stat-card">
          <div className="stat-label">Total Users</div>
          <div className="stat-value">{counts.total}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Active Users</div>
          <div className="stat-value" style={{ color: 'var(--success-text)' }}>{counts.active}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Pending Invitations</div>
          <div className="stat-value" style={{ color: 'var(--warning-text)' }}>{counts.pending}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Disabled Accounts</div>
          <div className="stat-value" style={{ color: 'var(--danger-text)' }}>{counts.disabled}</div>
        </div>
      </div>

      {feedback && (
        <Banner variant="success" onClose={() => setFeedback('')}>
          {feedback}
        </Banner>
      )}
      {error && (
        <Banner variant="error" onClose={() => setError('')}>
          {error}
        </Banner>
      )}

      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-header">
          <div className="actions-row" style={{ flex: 1 }}>
            <div style={{ position: 'relative', minWidth: 240, flex: 1, maxWidth: 340 }}>
              <Search
                size={16}
                style={{
                  position: 'absolute',
                  left: 11,
                  top: '50%',
                  transform: 'translateY(-50%)',
                  color: 'var(--text-muted)',
                }}
              />
              <input
                type="search"
                className="input"
                style={{ paddingLeft: 34 }}
                placeholder="Search by name, email, or status..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>

            <select
              className="select"
              style={{ width: 'auto', minWidth: 150 }}
              value={roleFilter}
              onChange={(e) => setRoleFilter(e.target.value)}
            >
              <option value="ALL">All Roles</option>
              <option value="Admin">Admin</option>
              <option value="Coordinator">Coordinator</option>
              <option value="Member">Member</option>
              <option value="Viewer">Viewer</option>
            </select>
          </div>

          <button type="button" className="btn btn-secondary btn-sm" onClick={loadUsers}>
            <RefreshCw size={14} />
            Refresh
          </button>
        </div>

        {loading ? (
          <LoadingState message="Loading company directory..." />
        ) : filteredUsers.length === 0 ? (
          <EmptyState
            title="No users match your filter"
            description="Invite team members or adjust your search criteria."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredUsers.map((u) => {
                  const isSelf = u.id === currentUser?.id;
                  const isAdmin = u.role === 'Admin';
                  const pending = isPendingStatus(u.status);
                  const isDisabled = u.status.toLowerCase() === 'disabled';
                  const isBusy = busyUserId === u.id;

                  return (
                    <tr key={u.id}>
                      <td style={{ fontWeight: 600 }}>
                        {u.full_name} {isSelf && <span className="field-hint">(You)</span>}
                      </td>
                      <td style={{ color: 'var(--text-secondary)' }}>{u.email}</td>
                      <td>
                        {isAdmin ? (
                          <RoleBadge role={u.role} />
                        ) : (
                          <select
                            className="select"
                            style={{ width: 'auto', padding: '5px 8px', fontSize: 13 }}
                            value={u.role}
                            disabled={isBusy}
                            aria-label={`Role for ${u.full_name}`}
                            onChange={(e) =>
                              runAction(
                                u.id,
                                () => userService.updateUserRole(u.id, e.target.value),
                                'Could not update role.'
                              )
                            }
                          >
                            <option value="Coordinator">Coordinator</option>
                            <option value="Member">Member</option>
                            <option value="Viewer">Viewer</option>
                          </select>
                        )}
                      </td>
                      <td>
                        <StatusBadge status={u.status} />
                      </td>
                      <td>
                        <div className="actions-row">
                          {pending && (
                            <>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={isBusy}
                                onClick={() =>
                                  runAction(
                                    u.id,
                                    () => userService.resendInvitation(u.id),
                                    'Could not resend invitation.'
                                  )
                                }
                              >
                                <Mail size={14} />
                                Resend Invite
                              </button>
                              {u.status !== 'Invite revoked' && (
                                <button
                                  type="button"
                                  className="btn btn-danger-outline btn-sm"
                                  disabled={isBusy}
                                  onClick={() =>
                                    runAction(
                                      u.id,
                                      () => userService.revokeInvitation(u.id),
                                      'Could not revoke invitation.'
                                    )
                                  }
                                >
                                  <XCircle size={14} />
                                  Revoke
                                </button>
                              )}
                            </>
                          )}

                          {u.status.toLowerCase() === 'active' && (
                            <>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={isBusy}
                                onClick={() =>
                                  runAction(
                                    u.id,
                                    () => userService.sendResetLink(u.id),
                                    'Could not send password reset link.'
                                  )
                                }
                              >
                                <KeyRound size={14} />
                                Send Reset Link
                              </button>

                              {!isSelf && (
                                <button
                                  type="button"
                                  className="btn btn-danger-outline btn-sm"
                                  disabled={isBusy}
                                  onClick={() =>
                                    runAction(
                                      u.id,
                                      () => userService.updateUserStatus(u.id, 'disabled'),
                                      'Could not disable user.'
                                    )
                                  }
                                >
                                  <ShieldOff size={14} />
                                  Disable
                                </button>
                              )}
                            </>
                          )}

                          {isDisabled && (
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              disabled={isBusy}
                              onClick={() =>
                                runAction(
                                  u.id,
                                  () => userService.updateUserStatus(u.id, 'active'),
                                  'Could not activate user.'
                                )
                              }
                            >
                              Reactivate
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite Company User"
      >
        <form onSubmit={handleInviteSubmit} className="form-grid">
          <Banner variant="info">
            Invited email must use your company domain (<strong>@{currentUser?.company_domain}</strong>).
          </Banner>

          {inviteError && <Banner variant="error">{inviteError}</Banner>}

          <div className="field">
            <label htmlFor="inv-name">Full Name</label>
            <input
              id="inv-name"
              type="text"
              className="input"
              placeholder="Alex Rivera"
              value={inviteForm.full_name}
              onChange={(e) => setInviteForm((p) => ({ ...p, full_name: e.target.value }))}
              required
              minLength={2}
            />
          </div>

          <div className="field">
            <label htmlFor="inv-email">Work Email</label>
            <input
              id="inv-email"
              type="email"
              className="input"
              placeholder={`alex@${currentUser?.company_domain || 'company.com'}`}
              value={inviteForm.email}
              onChange={(e) => setInviteForm((p) => ({ ...p, email: e.target.value }))}
              required
            />
          </div>

          <div className="form-row">
            <div className="field">
              <label htmlFor="inv-role">Company Role</label>
              <select
                id="inv-role"
                className="select"
                value={inviteForm.role}
                onChange={(e) => setInviteForm((p) => ({ ...p, role: e.target.value }))}
              >
                <option value="Coordinator">Coordinator</option>
                <option value="Member">Member</option>
                <option value="Viewer">Viewer</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="inv-expiry">Invitation Expiry</label>
              <select
                id="inv-expiry"
                className="select"
                value={inviteForm.invitation_expiry_hours}
                onChange={(e) =>
                  setInviteForm((p) => ({
                    ...p,
                    invitation_expiry_hours: Number(e.target.value),
                  }))
                }
              >
                <option value={24}>24 hours</option>
                <option value={48}>48 hours (2 days)</option>
                <option value={168}>168 hours (7 days)</option>
              </select>
            </div>
          </div>

          <div className="actions-row" style={{ justifyContent: 'flex-end', marginTop: 6 }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setInviteOpen(false)}
            >
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={inviting}>
              {inviting ? 'Sending Invite...' : 'Send Invitation'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
