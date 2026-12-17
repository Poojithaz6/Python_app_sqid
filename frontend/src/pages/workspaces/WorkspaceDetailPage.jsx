import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Archive, ArrowLeft, Link2, Trash2, UserPlus } from 'lucide-react';
import { workspaceService } from '../../services/workspaceService';
import { useAuth } from '../../context/AuthContext';
import { useWorkspaces } from '../../context/WorkspaceContext';
import { extractApiError } from '../../utils/errors';
import { formatDateTime } from '../../utils/formatters';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import { RoleBadge, StatusBadge } from '../../components/RoleBadge';

export default function WorkspaceDetailPage() {
  const { workspaceId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { refreshWorkspaces, setSelectedWorkspaceId } = useWorkspaces();

  const isCoordinator = user?.role === 'Coordinator';

  const [workspace, setWorkspace] = useState(null);
  const [members, setMembers] = useState([]);
  const [availableUsers, setAvailableUsers] = useState([]);
  const [selectedUserId, setSelectedUserId] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [busy, setBusy] = useState(false);

  const loadDetail = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [ws, memberList] = await Promise.all([
        workspaceService.getWorkspace(workspaceId),
        workspaceService.listMembers(workspaceId),
      ]);
      setWorkspace(ws);
      setMembers(memberList);

      if (isCoordinator) {
        const candidates = await workspaceService.listAvailableUsers(workspaceId);
        setAvailableUsers(candidates);
        setSelectedUserId(candidates[0]?.id || '');
      }
    } catch (err) {
      setError(extractApiError(err, 'Could not load workspace details.'));
    } finally {
      setLoading(false);
    }
  }, [workspaceId, isCoordinator]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  async function handleAddMember(e) {
    e.preventDefault();
    if (!selectedUserId) return;
    setError('');
    setFeedback('');
    setBusy(true);
    try {
      const res = await workspaceService.addMember(workspaceId, selectedUserId);
      setFeedback(res.message || 'User added to workspace.');
      await Promise.all([loadDetail(), refreshWorkspaces()]);
    } catch (err) {
      setError(extractApiError(err, 'Could not add user to workspace.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleRemoveMember(member) {
    if (!window.confirm(`Remove ${member.full_name} from this workspace?`)) return;
    setError('');
    setFeedback('');
    setBusy(true);
    try {
      const res = await workspaceService.removeMember(workspaceId, member.id);
      setFeedback(res.message || 'Member removed.');
      await Promise.all([loadDetail(), refreshWorkspaces()]);
    } catch (err) {
      setError(extractApiError(err, 'Could not remove member.'));
    } finally {
      setBusy(false);
    }
  }

  async function handleArchive() {
    if (!window.confirm(`Archive "${workspace.name}"?`)) return;
    setBusy(true);
    setError('');
    try {
      await workspaceService.archiveWorkspace(workspaceId);
      await refreshWorkspaces();
      navigate('/workspaces', { replace: true });
    } catch (err) {
      setError(extractApiError(err, 'Could not archive workspace.'));
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="card">
        <LoadingState message="Loading workspace details..." />
      </div>
    );
  }

  if (!workspace) {
    return (
      <div className="card">
        <Banner variant="error">{error || 'Workspace not found.'}</Banner>
        <div style={{ marginTop: 14 }}>
          <Link to="/workspaces" className="btn btn-secondary btn-sm">
            <ArrowLeft size={15} />
            Back to Workspaces
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <Link to="/workspaces" className="field-hint" style={{ display: 'inline-flex', alignItems: 'center', gap: 5, marginBottom: 6 }}>
            <ArrowLeft size={14} />
            All Workspaces
          </Link>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <h1 className="page-title">{workspace.name}</h1>
            <StatusBadge status={workspace.status} />
          </div>
          <p className="page-subtitle">
            {workspace.description || 'No description'} • {workspace.link_count} active links
          </p>
        </div>

        <div className="actions-row">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setSelectedWorkspaceId(workspace.id);
              navigate('/links');
            }}
          >
            <Link2 size={16} />
            View Workspace Links
          </button>

          {isCoordinator && (
            <button
              type="button"
              className="btn btn-danger-outline"
              onClick={handleArchive}
              disabled={busy}
            >
              <Archive size={16} />
              Archive Workspace
            </button>
          )}
        </div>
      </div>

      {error && <Banner variant="error">{error}</Banner>}
      {feedback && (
        <Banner variant="success" onClose={() => setFeedback('')}>
          {feedback}
        </Banner>
      )}

      {isCoordinator && (
        <div className="card" style={{ marginBottom: 20 }}>
          <div className="card-header">
            <h2 className="card-title">Add Workspace Member or Viewer</h2>
          </div>

          {availableUsers.length === 0 ? (
            <Banner variant="info">
              All active eligible company users (Coordinators, Members, and Viewers) are already members of this workspace.
            </Banner>
          ) : (
            <form onSubmit={handleAddMember} className="actions-row">
              <select
                className="select"
                style={{ flex: 1, minWidth: 260 }}
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(e.target.value)}
                aria-label="Select user to add"
              >
                {availableUsers.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.email}) — {u.role}
                  </option>
                ))}
              </select>

              <button type="submit" className="btn btn-primary" disabled={busy || !selectedUserId}>
                <UserPlus size={16} />
                Add to Workspace
              </button>
            </form>
          )}
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Workspace Members ({members.length})</h2>
        </div>

        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Role</th>
                <th>Added</th>
                {isCoordinator && <th>Actions</th>}
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.id}>
                  <td style={{ fontWeight: 600 }}>
                    {m.full_name} {m.id === user?.id && <span className="field-hint">(You)</span>}
                  </td>
                  <td style={{ color: 'var(--text-secondary)' }}>{m.email}</td>
                  <td>
                    <RoleBadge role={m.role} />
                  </td>
                  <td style={{ color: 'var(--text-muted)' }}>{formatDateTime(m.added_at)}</td>
                  {isCoordinator && (
                    <td>
                      <button
                        type="button"
                        className="btn btn-danger-outline btn-sm"
                        disabled={busy || m.id === user?.id}
                        title={m.id === user?.id ? 'You cannot remove yourself here' : 'Remove member'}
                        onClick={() => handleRemoveMember(m)}
                      >
                        <Trash2 size={14} />
                        Remove
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
