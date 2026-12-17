import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Copy,
  Check,
  Download,
  ExternalLink,
  Link2,
  Plus,
  QrCode,
  Search,
  Trash2,
} from 'lucide-react';
import { linkService } from '../../services/linkService';
import { getShortRedirectHref } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { useWorkspaces } from '../../context/WorkspaceContext';
import { extractApiError } from '../../utils/errors';
import { isValidHttpUrl, validateAlias } from '../../utils/validators';
import { exportRowsToCsv, formatDateTime } from '../../utils/formatters';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import EmptyState from '../../components/EmptyState';
import QrCodePanel from '../../components/QrCodePanel';

export default function LinksPage() {
  const { user } = useAuth();
  const { workspaces, selectedWorkspaceId, refreshWorkspaces } = useWorkspaces();

  const role = user?.role;
  const canCreate = role === 'Coordinator' || role === 'Member';
  const isViewer = role === 'Viewer';

  const [filterWorkspace, setFilterWorkspace] = useState('ALL');
  const [searchTerm, setSearchTerm] = useState('');
  const [links, setLinks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');
  const [copiedId, setCopiedId] = useState('');

  // Quick-create state
  const [createWorkspaceId, setCreateWorkspaceId] = useState('');
  const [destinationUrl, setDestinationUrl] = useState('');
  const [customAlias, setCustomAlias] = useState('');
  const [title, setTitle] = useState('');
  const [tagsInput, setTagsInput] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  const [createdLink, setCreatedLink] = useState(null);

  useEffect(() => {
    if (selectedWorkspaceId) {
      setCreateWorkspaceId((prev) => prev || selectedWorkspaceId);
    }
  }, [selectedWorkspaceId]);

  const loadLinks = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await linkService.listLinks({
        workspaceId: filterWorkspace !== 'ALL' ? filterWorkspace : undefined,
        search: searchTerm.trim() || undefined,
      });
      setLinks(data);
    } catch (err) {
      setError(extractApiError(err, 'Could not load links.'));
    } finally {
      setLoading(false);
    }
  }, [filterWorkspace, searchTerm]);

  useEffect(() => {
    loadLinks();
  }, [loadLinks]);

  function canManageLink(link) {
    if (role === 'Coordinator') return true;
    if (role === 'Member' && link.created_by === user?.id) return true;
    return false;
  }

  async function handleCreateLink(e) {
    e.preventDefault();
    setCreateError('');
    setFeedback('');

    const targetWs = createWorkspaceId || selectedWorkspaceId || workspaces[0]?.id;
    if (!targetWs) {
      setCreateError('Please select a workspace first.');
      return;
    }

    const cleanedUrl = destinationUrl.trim();
    if (!isValidHttpUrl(cleanedUrl)) {
      setCreateError('Destination URL must be a valid HTTP or HTTPS URL.');
      return;
    }

    const aliasError = validateAlias(customAlias, role);
    if (aliasError) {
      setCreateError(aliasError);
      return;
    }

    const parsedTags = tagsInput
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);

    setCreating(true);
    try {
      const result = await linkService.createLink({
        workspace_id: targetWs,
        destination_url: cleanedUrl,
        custom_alias: customAlias.trim() || null,
        title: title.trim() || null,
        tags: parsedTags.length > 0 ? parsedTags : null,
      });
      setCreatedLink(result);
      setDestinationUrl('');
      setCustomAlias('');
      setTitle('');
      setTagsInput('');
      await Promise.all([loadLinks(), refreshWorkspaces()]);
    } catch (err) {
      setCreateError(extractApiError(err, 'Could not create short link.'));
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(link) {
    if (!window.confirm(`Move short link "/${link.short_code}" to Trash?`)) return;
    setError('');
    setFeedback('');
    try {
      const res = await linkService.deleteLink(link.id);
      setFeedback(res.message || 'Link moved to Trash.');
      if (createdLink?.id === link.id) setCreatedLink(null);
      await Promise.all([loadLinks(), refreshWorkspaces()]);
    } catch (err) {
      setError(extractApiError(err, 'Could not delete link.'));
    }
  }

  async function handleCopyShortUrl(link) {
    try {
      await navigator.clipboard.writeText(link.short_url);
      setCopiedId(link.id);
      setTimeout(() => setCopiedId(''), 1800);
    } catch {
      setCopiedId('');
    }
  }

  function handleExportCsv() {
    exportRowsToCsv(
      'snip-links.csv',
      ['Short Code', 'Short URL', 'Destination URL', 'Title', 'Workspace', 'Owner', 'Clicks', 'Created At'],
      links.map((l) => [
        l.short_code,
        l.short_url,
        l.destination_url,
        l.title || '',
        l.workspace_name || '',
        l.owner_name || l.owner_email || '',
        l.click_count ?? 0,
        l.created_at,
      ])
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Links</h1>
          <p className="page-subtitle">
            {canCreate
              ? 'Shorten URLs, generate QR codes, and track link performance'
              : 'Read-only access to workspace and shared links'}
          </p>
        </div>

        {(isViewer || links.length > 0) && (
          <button type="button" className="btn btn-secondary" onClick={handleExportCsv} disabled={links.length === 0}>
            <Download size={16} />
            Export CSV
          </button>
        )}
      </div>

      {canCreate && (
        <div className="card" style={{ marginBottom: 22 }}>
          <div className="card-header">
            <h2 className="card-title">Create Short Link</h2>
            <span className="field-hint">
              {role === 'Coordinator'
                ? 'Coordinators may choose any alias (1–40 chars)'
                : 'Members may use custom aliases of 4–40 characters'}
            </span>
          </div>

          {workspaces.length === 0 ? (
            <Banner variant="warning">
              You are not a member of any active workspace.{' '}
              {role === 'Coordinator' ? (
                <Link to="/workspaces">Create a workspace first.</Link>
              ) : (
                'Ask a Coordinator to add you to a workspace.'
              )}
            </Banner>
          ) : (
            <form onSubmit={handleCreateLink} className="form-grid">
              {createError && <Banner variant="error">{createError}</Banner>}

              <div className="form-row">
                <div className="field">
                  <label htmlFor="create-dest">Destination URL</label>
                  <input
                    id="create-dest"
                    type="url"
                    className="input"
                    placeholder="https://example.com/products/diwali"
                    value={destinationUrl}
                    onChange={(e) => setDestinationUrl(e.target.value)}
                    required
                  />
                </div>

                <div className="field">
                  <label htmlFor="create-ws">Workspace</label>
                  <select
                    id="create-ws"
                    className="select"
                    value={createWorkspaceId || selectedWorkspaceId || workspaces[0]?.id || ''}
                    onChange={(e) => setCreateWorkspaceId(e.target.value)}
                    required
                  >
                    {workspaces.map((ws) => (
                      <option key={ws.id} value={ws.id}>
                        {ws.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="form-row">
                <div className="field">
                  <label htmlFor="create-alias">Custom Short Alias (Optional)</label>
                  <input
                    id="create-alias"
                    type="text"
                    className="input"
                    placeholder="diwali-sale"
                    value={customAlias}
                    onChange={(e) => setCustomAlias(e.target.value)}
                    maxLength={40}
                  />
                </div>

                <div className="field">
                  <label htmlFor="create-title">Title (Optional)</label>
                  <input
                    id="create-title"
                    type="text"
                    className="input"
                    placeholder="Diwali Campaign Landing Page"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    maxLength={200}
                  />
                </div>
              </div>

              <div className="field">
                <label htmlFor="create-tags">Tags (Optional, comma-separated)</label>
                <input
                  id="create-tags"
                  type="text"
                  className="input"
                  placeholder="campaign, q4, retail"
                  value={tagsInput}
                  onChange={(e) => setTagsInput(e.target.value)}
                />
              </div>

              <div>
                <button type="submit" className="btn btn-primary" disabled={creating}>
                  <Plus size={16} />
                  {creating ? 'Creating Link & QR...' : 'Create Short Link'}
                </button>
              </div>
            </form>
          )}

          {createdLink && (
            <QrCodePanel
              link={createdLink}
              onCreateAnother={() => {
                setCreatedLink(null);
                document.getElementById('create-dest')?.focus();
              }}
            />
          )}
        </div>
      )}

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
            <div style={{ position: 'relative', minWidth: 230, flex: 1, maxWidth: 360 }}>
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
                placeholder="Search short code, destination, or title..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <select
              className="select"
              style={{ width: 'auto', minWidth: 180 }}
              value={filterWorkspace}
              onChange={(e) => setFilterWorkspace(e.target.value)}
              aria-label="Filter by workspace"
            >
              <option value="ALL">All Accessible Links</option>
              {workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {loading ? (
          <LoadingState message="Loading links..." />
        ) : links.length === 0 ? (
          <EmptyState
            icon={Link2}
            title="No links found"
            description={
              canCreate
                ? 'Create a short link above or adjust your search filter.'
                : 'No links are currently visible in your workspaces or shares.'
            }
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Short URL</th>
                  <th>Destination</th>
                  <th>Workspace</th>
                  <th>Owner</th>
                  <th>Clicks</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {links.map((l) => {
                  const manageable = canManageLink(l);
                  return (
                    <tr key={l.id}>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <a
                            href={getShortRedirectHref(l)}
                            target="_blank"
                            rel="noopener noreferrer"
                            style={{ fontWeight: 600 }}
                          >
                            /{l.short_code}
                          </a>
                          <button
                            type="button"
                            className="btn btn-ghost btn-sm"
                            style={{ padding: '3px 6px' }}
                            title="Copy short URL"
                            onClick={() => handleCopyShortUrl(l)}
                          >
                            {copiedId === l.id ? <Check size={14} color="#047857" /> : <Copy size={14} />}
                          </button>
                        </div>
                        {l.title && <div className="field-hint">{l.title}</div>}
                      </td>
                      <td>
                        <span className="truncate-url" title={l.destination_url}>
                          {l.destination_url}
                        </span>
                      </td>
                      <td>{l.workspace_name || 'Shared'}</td>
                      <td style={{ color: 'var(--text-secondary)' }}>
                        {l.owner_name || l.owner_email || '—'}
                      </td>
                      <td style={{ fontWeight: 600 }}>{l.click_count ?? 0}</td>
                      <td style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                        {formatDateTime(l.created_at)}
                      </td>
                      <td>
                        <div className="actions-row">
                          <Link to={`/links/${l.id}`} className="btn btn-secondary btn-sm">
                            <QrCode size={14} />
                            {manageable ? 'Details & Manage' : 'Details & QR'}
                          </Link>

                          <a
                            href={getShortRedirectHref(l)}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="btn btn-ghost btn-sm"
                            title="Open short URL"
                          >
                            <ExternalLink size={14} />
                          </a>

                          {manageable && (
                            <button
                              type="button"
                              className="btn btn-danger-outline btn-sm"
                              onClick={() => handleDelete(l)}
                              title="Move to Trash"
                            >
                              <Trash2 size={14} />
                              Delete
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
    </div>
  );
}
