import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  BarChart3,
  Download,
  Save,
  Share2,
  Trash2,
  UserX,
} from 'lucide-react';
import { linkService } from '../../services/linkService';
import { useAuth } from '../../context/AuthContext';
import { useWorkspaces } from '../../context/WorkspaceContext';
import { extractApiError } from '../../utils/errors';
import { isValidHttpUrl } from '../../utils/validators';
import { exportRowsToCsv, formatDateTime } from '../../utils/formatters';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import QrCodePanel from '../../components/QrCodePanel';

export default function LinkDetailPage() {
  const { linkId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { refreshWorkspaces } = useWorkspaces();

  const [link, setLink] = useState(null);
  const [stats, setStats] = useState(null);
  const [shares, setShares] = useState([]);
  const [recipients, setRecipients] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState('');

  // Edit form
  const [destinationUrl, setDestinationUrl] = useState('');
  const [title, setTitle] = useState('');
  const [tagsInput, setTagsInput] = useState('');
  const [saving, setSaving] = useState(false);

  // Share form
  const [shareUserId, setShareUserId] = useState('');
  const [shareExpiry, setShareExpiry] = useState('');
  const [sharing, setSharing] = useState(false);

  const canManage =
    link &&
    (user?.role === 'Coordinator' ||
      (user?.role === 'Member' && link.created_by === user?.id));

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [detail, linkStats] = await Promise.all([
        linkService.getLink(linkId),
        linkService.getLinkStats(linkId),
      ]);
      setLink(detail);
      setStats(linkStats);
      setDestinationUrl(detail.destination_url || '');
      setTitle(detail.title || '');
      setTagsInput(Array.isArray(detail.tags) ? detail.tags.join(', ') : '');

      const manageable =
        user?.role === 'Coordinator' ||
        (user?.role === 'Member' && detail.created_by === user?.id);

      if (manageable) {
        const [shareList, viewerList] = await Promise.all([
          linkService.listLinkShares(linkId),
          linkService.listShareRecipients(),
        ]);
        setShares(shareList);
        setRecipients(viewerList);
        setShareUserId((prev) => prev || viewerList[0]?.id || '');
      }
    } catch (err) {
      setError(extractApiError(err, 'Could not load link details.'));
    } finally {
      setLoading(false);
    }
  }, [linkId, user?.role, user?.id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleUpdate(e) {
    e.preventDefault();
    setError('');
    setFeedback('');

    const cleanedUrl = destinationUrl.trim();
    if (!isValidHttpUrl(cleanedUrl)) {
      setError('Destination URL must be a valid HTTP or HTTPS URL.');
      return;
    }

    const parsedTags = tagsInput
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean);

    setSaving(true);
    try {
      const updated = await linkService.updateLink(linkId, {
        destination_url: cleanedUrl,
        title: title.trim(),
        tags: parsedTags,
      });
      setLink((prev) => ({ ...prev, ...updated }));
      setFeedback(
        'Destination updated. Your existing short URL and QR code now redirect to the updated destination.'
      );
      const latestStats = await linkService.getLinkStats(linkId);
      setStats(latestStats);
    } catch (err) {
      setError(extractApiError(err, 'Could not update link.'));
    } finally {
      setSaving(false);
    }
  }

  async function handleShare(e) {
    e.preventDefault();
    if (!shareUserId) return;
    setError('');
    setFeedback('');
    setSharing(true);
    try {
      const payload = { user_id: shareUserId };
      if (shareExpiry) {
        payload.expires_at = new Date(shareExpiry).toISOString();
      }
      const res = await linkService.shareLink(linkId, payload);
      setFeedback(res.message || 'Link shared with Viewer.');
      setShareExpiry('');
      const updatedShares = await linkService.listLinkShares(linkId);
      setShares(updatedShares);
    } catch (err) {
      setError(extractApiError(err, 'Could not share link.'));
    } finally {
      setSharing(false);
    }
  }

  async function handleRevokeShare(userId, label) {
    if (!window.confirm(`Revoke access for ${label}?`)) return;
    setError('');
    setFeedback('');
    try {
      const res = await linkService.revokeLinkShare(linkId, userId);
      setFeedback(res.message || 'Share revoked.');
      const updatedShares = await linkService.listLinkShares(linkId);
      setShares(updatedShares);
    } catch (err) {
      setError(extractApiError(err, 'Could not revoke share.'));
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Move "/${link.short_code}" to Trash?`)) return;
    try {
      await linkService.deleteLink(linkId);
      await refreshWorkspaces();
      navigate('/links', { replace: true });
    } catch (err) {
      setError(extractApiError(err, 'Could not delete link.'));
    }
  }

  function handleExportStatsCsv() {
    if (!stats) return;
    exportRowsToCsv(
      `snip-stats-${link.short_code}.csv`,
      ['Short URL', 'Destination URL', 'Total Clicks', 'Referrer', 'Referrer Clicks'],
      (stats.top_referrers?.length ? stats.top_referrers : [{ referrer: 'Direct / None', clicks: stats.total_clicks }]).map(
        (r) => [stats.short_url, stats.destination_url, stats.total_clicks, r.referrer, r.clicks]
      )
    );
  }

  if (loading) {
    return (
      <div className="card">
        <LoadingState message="Loading link details..." />
      </div>
    );
  }

  if (!link) {
    return (
      <div className="card">
        <Banner variant="error">
          {error || 'This link is unavailable, expired, or you do not have permission to view it.'}
        </Banner>
        <div style={{ marginTop: 14 }}>
          <Link to="/links" className="btn btn-secondary btn-sm">
            <ArrowLeft size={15} />
            Back to Links
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <Link
            to="/links"
            className="field-hint"
            style={{ display: 'inline-flex', alignItems: 'center', gap: 5, marginBottom: 6 }}
          >
            <ArrowLeft size={14} />
            Back to Links
          </Link>
          <h1 className="page-title">{link.title || `/${link.short_code}`}</h1>
          <p className="page-subtitle">
            Workspace: {link.workspace_name || 'Shared'} • Owner: {link.owner_name || link.owner_email || '—'} • Created {formatDateTime(link.created_at)}
          </p>
        </div>

        <div className="actions-row">
          <button type="button" className="btn btn-secondary" onClick={handleExportStatsCsv}>
            <Download size={16} />
            Export Stats CSV
          </button>

          {canManage && (
            <button type="button" className="btn btn-danger-outline" onClick={handleDelete}>
              <Trash2 size={16} />
              Move to Trash
            </button>
          )}
        </div>
      </div>

      {error && (
        <Banner variant="error" onClose={() => setError('')}>
          {error}
        </Banner>
      )}
      {feedback && (
        <Banner variant="success" onClose={() => setFeedback('')}>
          {feedback}
        </Banner>
      )}

      <QrCodePanel
        link={link}
        showDetailsAction={false}
        heading="Short Link & QR Code"
      />

      <div className="grid-2" style={{ marginTop: 20 }}>
        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <BarChart3 size={18} />
              Click Statistics
            </h2>
            <span className="badge badge-info">{stats?.total_clicks ?? 0} total clicks</span>
          </div>

          <div className="stat-card" style={{ marginBottom: 16 }}>
            <div className="stat-label">Total Redirect Clicks</div>
            <div className="stat-value">{stats?.total_clicks ?? 0}</div>
          </div>

          <h3 style={{ fontSize: 14, margin: '12px 0 8px' }}>Top Referrers</h3>
          {!stats?.top_referrers?.length ? (
            <p className="field-hint">No referrer data recorded yet.</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Referrer</th>
                    <th>Clicks</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.top_referrers.map((r) => (
                    <tr key={r.referrer}>
                      <td style={{ wordBreak: 'break-all' }}>{r.referrer}</td>
                      <td style={{ fontWeight: 600 }}>{r.clicks}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {stats?.recent_clicks?.length > 0 && (
            <>
              <h3 style={{ fontSize: 14, margin: '18px 0 8px' }}>Recent Activity</h3>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>Referrer</th>
                    </tr>
                  </thead>
                  <tbody>
                    {stats.recent_clicks.map((c, idx) => (
                      <tr key={`${c.clicked_at}-${idx}`}>
                        <td>{formatDateTime(c.clicked_at)}</td>
                        <td style={{ color: 'var(--text-secondary)' }}>
                          {c.referrer || 'Direct'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>

        <div className="form-grid" style={{ gap: 20 }}>
          {canManage ? (
            <>
              <div className="card">
                <div className="card-header">
                  <h2 className="card-title">Edit Destination & Metadata</h2>
                </div>

                <form onSubmit={handleUpdate} className="form-grid">
                  <div className="field">
                    <label htmlFor="edit-dest">Destination URL</label>
                    <input
                      id="edit-dest"
                      type="url"
                      className="input"
                      value={destinationUrl}
                      onChange={(e) => setDestinationUrl(e.target.value)}
                      required
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="edit-title">Title</label>
                    <input
                      id="edit-title"
                      type="text"
                      className="input"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      maxLength={200}
                    />
                  </div>

                  <div className="field">
                    <label htmlFor="edit-tags">Tags (comma-separated)</label>
                    <input
                      id="edit-tags"
                      type="text"
                      className="input"
                      value={tagsInput}
                      onChange={(e) => setTagsInput(e.target.value)}
                    />
                  </div>

                  <div>
                    <button type="submit" className="btn btn-primary" disabled={saving}>
                      <Save size={16} />
                      {saving ? 'Saving...' : 'Save Changes'}
                    </button>
                  </div>
                </form>
              </div>

              <div className="card">
                <div className="card-header">
                  <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Share2 size={18} />
                    Share Link with Viewers
                  </h2>
                </div>

                {recipients.length === 0 ? (
                  <Banner variant="info">
                    No active Viewers exist in your company yet. Ask an Admin to invite a Viewer to share individual links.
                  </Banner>
                ) : (
                  <form onSubmit={handleShare} className="form-grid">
                    <div className="field">
                      <label htmlFor="share-viewer">Select Active Viewer</label>
                      <select
                        id="share-viewer"
                        className="select"
                        value={shareUserId}
                        onChange={(e) => setShareUserId(e.target.value)}
                        required
                      >
                        {recipients.map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.full_name} ({v.email})
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="field">
                      <label htmlFor="share-expiry">Share Expiry (Optional, defaults to 30 days)</label>
                      <input
                        id="share-expiry"
                        type="datetime-local"
                        className="input"
                        value={shareExpiry}
                        onChange={(e) => setShareExpiry(e.target.value)}
                      />
                    </div>

                    <div>
                      <button type="submit" className="btn btn-primary" disabled={sharing || !shareUserId}>
                        <Share2 size={15} />
                        {sharing ? 'Sharing...' : 'Grant Viewer Access'}
                      </button>
                    </div>
                  </form>
                )}

                <h3 style={{ fontSize: 14, margin: '18px 0 8px' }}>Active Shares ({shares.length})</h3>
                {shares.length === 0 ? (
                  <p className="field-hint">This link is not currently shared with individual Viewers.</p>
                ) : (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th>Viewer</th>
                          <th>Expires</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {shares.map((s) => (
                          <tr key={s.share_id}>
                            <td>
                              <div style={{ fontWeight: 600 }}>{s.full_name}</div>
                              <div className="field-hint">{s.email}</div>
                            </td>
                            <td>
                              <div>{formatDateTime(s.expires_at)}</div>
                              {s.is_expired && (
                                <span className="badge badge-danger" style={{ marginTop: 4 }}>
                                  Expired
                                </span>
                              )}
                            </td>
                            <td>
                              <button
                                type="button"
                                className="btn btn-danger-outline btn-sm"
                                onClick={() => handleRevokeShare(s.user_id, s.full_name)}
                              >
                                <UserX size={14} />
                                Revoke
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="card">
              <div className="card-header">
                <h2 className="card-title">Access & Permissions</h2>
              </div>
              <Banner variant="info">
                You have read-only access to this link. Only Coordinators or the Member who created this link can edit its destination, manage shares, or move it to Trash.
              </Banner>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
