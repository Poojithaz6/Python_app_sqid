import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, ExternalLink, QrCode, Share2 } from 'lucide-react';
import { linkService } from '../../services/linkService';
import { getShortRedirectHref } from '../../services/api';
import { extractApiError } from '../../utils/errors';
import { exportRowsToCsv, formatDateTime } from '../../utils/formatters';
import Banner from '../../components/Banner';
import LoadingState from '../../components/LoadingState';
import EmptyState from '../../components/EmptyState';

export default function SharedLinksPage() {
  const [sharedLinks, setSharedLinks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadShared = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await linkService.listSharedWithMe();
      setSharedLinks(data);
    } catch (err) {
      setError(extractApiError(err, 'Could not load shared links.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadShared();
  }, [loadShared]);

  function handleExportCsv() {
    exportRowsToCsv(
      'snip-shared-links.csv',
      ['Short Code', 'Short URL', 'Destination URL', 'Shared By', 'Share Expires At', 'Clicks'],
      sharedLinks.map((l) => [
        l.short_code,
        l.short_url,
        l.destination_url,
        l.shared_by?.email || '',
        l.share_expires_at,
        l.click_count ?? 0,
      ])
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Shared With Me</h1>
          <p className="page-subtitle">
            Links individually shared with your account with active access windows
          </p>
        </div>

        <button
          type="button"
          className="btn btn-secondary"
          onClick={handleExportCsv}
          disabled={sharedLinks.length === 0}
        >
          <Download size={16} />
          Export CSV
        </button>
      </div>

      {error && <Banner variant="error">{error}</Banner>}

      <div className="card">
        {loading ? (
          <LoadingState message="Loading shared links..." />
        ) : sharedLinks.length === 0 ? (
          <EmptyState
            icon={Share2}
            title="No shared links"
            description="Links shared directly with you by Coordinators or Members will appear here until they expire or are revoked."
          />
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Short URL</th>
                  <th>Destination</th>
                  <th>Shared By</th>
                  <th>Access Expires</th>
                  <th>Clicks</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {sharedLinks.map((l) => (
                  <tr key={l.id}>
                    <td>
                      <a
                        href={getShortRedirectHref(l)}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{ fontWeight: 600 }}
                      >
                        /{l.short_code}
                      </a>
                    </td>
                    <td>
                      <span className="truncate-url" title={l.destination_url}>
                        {l.destination_url}
                      </span>
                    </td>
                    <td>
                      <div style={{ fontWeight: 500 }}>{l.shared_by?.full_name}</div>
                      <div className="field-hint">{l.shared_by?.email}</div>
                    </td>
                    <td>{formatDateTime(l.share_expires_at)}</td>
                    <td style={{ fontWeight: 600 }}>{l.click_count ?? 0}</td>
                    <td>
                      <div className="actions-row">
                        <Link to={`/links/${l.id}`} className="btn btn-secondary btn-sm">
                          <QrCode size={14} />
                          Stats & QR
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
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
