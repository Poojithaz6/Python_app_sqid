import { useCallback, useEffect, useState } from 'react';
import { RotateCcw, Trash2 } from 'lucide-react';
import { linkService } from '../../services/linkService';
import { useAuth } from '../../context/AuthContext';
import { useWorkspaces } from '../../context/WorkspaceContext';
import { extractApiError } from '../../utils/errors';
import { formatDateTime } from '../../utils/formatters';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import EmptyState from '../../components/EmptyState';

export default function TrashPage() {
  const { user } = useAuth();
  const { refreshWorkspaces } = useWorkspaces();

  const [trashedLinks, setTrashedLinks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [restoringId, setRestoringId] = useState('');

  const loadTrash = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await linkService.listLinks({ includeTrashed: true });
      setTrashedLinks(data);
    } catch (err) {
      setError(extractApiError(err, 'Could not load trashed links.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTrash();
  }, [loadTrash]);

  function canRestore(link) {
    if (user?.role === 'Coordinator') return true;
    if (user?.role === 'Member' && link.created_by === user?.id) return true;
    return false;
  }

  async function handleRestore(link) {
    setError('');
    setFeedback('');
    setRestoringId(link.id);
    try {
      const res = await linkService.restoreLink(link.id);
      setFeedback(res.message || `Restored "/${link.short_code}".`);
      await Promise.all([loadTrash(), refreshWorkspaces()]);
    } catch (err) {
      setError(extractApiError(err, 'Could not restore link.'));
    } finally {
      setRestoringId('');
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Trash</h1>
          <p className="page-subtitle">
            Soft-deleted links return HTTP 410 Gone and can be restored within 30 days
          </p>
        </div>
      </div>

      <Banner variant="info">
        Coordinators can restore any link in their workspaces. Members can restore only links they created.
      </Banner>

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
        {loading ? (
          <LoadingState message="Loading Trash..." />
        ) : trashedLinks.length === 0 ? (
          <EmptyState
            icon={Trash2}
            title="Trash is empty"
            description="Deleted short links appear here for 30 days before permanent expiration."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Short Code</th>
                  <th>Destination</th>
                  <th>Workspace</th>
                  <th>Owner</th>
                  <th>Deleted At</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {trashedLinks.map((l) => {
                  const allowed = canRestore(l);
                  return (
                    <tr key={l.id}>
                      <td style={{ fontWeight: 600 }}>/{l.short_code}</td>
                      <td>
                        <span className="truncate-url" title={l.destination_url}>
                          {l.destination_url}
                        </span>
                      </td>
                      <td>{l.workspace_name || '—'}</td>
                      <td style={{ color: 'var(--text-secondary)' }}>
                        {l.owner_name || l.owner_email || '—'}
                      </td>
                      <td style={{ color: 'var(--text-muted)' }}>
                        {formatDateTime(l.deleted_at)}
                      </td>
                      <td>
                        {allowed ? (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            disabled={restoringId === l.id}
                            onClick={() => handleRestore(l)}
                          >
                            <RotateCcw size={14} />
                            {restoringId === l.id ? 'Restoring...' : 'Restore'}
                          </button>
                        ) : (
                          <span className="field-hint">Owner or Coordinator only</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
