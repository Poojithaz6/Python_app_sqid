import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Archive, ArrowRight, FolderKanban, Plus } from 'lucide-react';
import { workspaceService } from '../../services/workspaceService';
import { useAuth } from '../../context/AuthContext';
import { useWorkspaces } from '../../context/WorkspaceContext';
import { extractApiError } from '../../utils/errors';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import EmptyState from '../../components/EmptyState';
import Modal from '../../components/Modal';
import { StatusBadge } from '../../components/RoleBadge';

export default function WorkspacesPage() {
  const { user } = useAuth();
  const {
    workspaces,
    loadingWorkspaces,
    workspaceError,
    refreshWorkspaces,
    setSelectedWorkspaceId,
  } = useWorkspaces();
  const navigate = useNavigate();

  const isCoordinator = user?.role === 'Coordinator';

  const [createOpen, setCreateOpen] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  const [actionError, setActionError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [archivingId, setArchivingId] = useState('');

  async function handleCreate(e) {
    e.preventDefault();
    setCreateError('');
    setCreating(true);
    try {
      const created = await workspaceService.createWorkspace({
        name: name.trim(),
        description: description.trim() || null,
      });
      setCreateOpen(false);
      setName('');
      setDescription('');
      await refreshWorkspaces();
      setSelectedWorkspaceId(created.id);
      navigate(`/workspaces/${created.id}`);
    } catch (err) {
      setCreateError(extractApiError(err, 'Could not create workspace.'));
    } finally {
      setCreating(false);
    }
  }

  async function handleArchive(ws) {
    if (!window.confirm(`Archive workspace "${ws.name}"? Active members will no longer see it.`)) {
      return;
    }
    setActionError('');
    setFeedback('');
    setArchivingId(ws.id);
    try {
      const res = await workspaceService.archiveWorkspace(ws.id);
      setFeedback(res.message || 'Workspace archived.');
      await refreshWorkspaces();
    } catch (err) {
      setActionError(extractApiError(err, 'Could not archive workspace.'));
    } finally {
      setArchivingId('');
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Workspaces</h1>
          <p className="page-subtitle">
            {isCoordinator
              ? 'Create workspaces, manage team membership, and organize shortened links'
              : 'Workspaces you are assigned to'}
          </p>
        </div>

        {isCoordinator && (
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setCreateError('');
              setCreateOpen(true);
            }}
          >
            <Plus size={16} />
            Create Workspace
          </button>
        )}
      </div>

      {workspaceError && <Banner variant="error">{workspaceError}</Banner>}
      {actionError && <Banner variant="error">{actionError}</Banner>}
      {feedback && (
        <Banner variant="success" onClose={() => setFeedback('')}>
          {feedback}
        </Banner>
      )}

      {loadingWorkspaces ? (
        <div className="card">
          <LoadingState message="Loading workspaces..." />
        </div>
      ) : workspaces.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={FolderKanban}
            title="No workspaces yet"
            description={
              isCoordinator
                ? 'Create your first workspace to start organizing short links and inviting team members.'
                : 'Ask your company Coordinator to assign you to a workspace.'
            }
            action={
              isCoordinator && (
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => setCreateOpen(true)}
                >
                  <Plus size={16} />
                  Create Workspace
                </button>
              )
            }
          />
        </div>
      ) : (
        <div className="grid-3">
          {workspaces.map((ws) => (
            <div key={ws.id} className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                <h2 className="card-title">{ws.name}</h2>
                <StatusBadge status={ws.status} />
              </div>

              <p style={{ margin: 0, color: 'var(--text-secondary)', flex: 1 }}>
                {ws.description || 'No description provided.'}
              </p>

              <div className="field-hint">
                <strong>{ws.link_count ?? 0}</strong> active {ws.link_count === 1 ? 'link' : 'links'}
              </div>

              <div className="actions-row" style={{ marginTop: 4 }}>
                <Link to={`/workspaces/${ws.id}`} className="btn btn-secondary btn-sm">
                  Details & Members
                  <ArrowRight size={14} />
                </Link>

                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={() => {
                    setSelectedWorkspaceId(ws.id);
                    navigate('/links');
                  }}
                >
                  Open Links
                </button>

                {isCoordinator && (
                  <button
                    type="button"
                    className="btn btn-danger-outline btn-sm"
                    disabled={archivingId === ws.id}
                    onClick={() => handleArchive(ws)}
                  >
                    <Archive size={14} />
                    {archivingId === ws.id ? 'Archiving...' : 'Archive'}
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Workspace"
      >
        <form onSubmit={handleCreate} className="form-grid">
          {createError && <Banner variant="error">{createError}</Banner>}

          <div className="field">
            <label htmlFor="ws-name">Workspace Name</label>
            <input
              id="ws-name"
              type="text"
              className="input"
              placeholder="e.g. Marketing Campaigns"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              minLength={2}
              maxLength={100}
            />
          </div>

          <div className="field">
            <label htmlFor="ws-desc">Description (Optional)</label>
            <textarea
              id="ws-desc"
              className="textarea"
              rows={3}
              placeholder="Purpose of this workspace..."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={1000}
            />
          </div>

          <div className="actions-row" style={{ justifyContent: 'flex-end' }}>
            <button type="button" className="btn btn-secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={creating}>
              {creating ? 'Creating...' : 'Create Workspace'}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
