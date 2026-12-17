import { useEffect, useState } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import { Check, Copy, Download, ExternalLink, Plus, ArrowRight } from 'lucide-react';
import { linkService } from '../services/linkService';
import { getShortRedirectHref } from '../services/api';
import { extractApiError } from '../utils/errors';
import Banner from './Banner';

export default function QrCodePanel({
  link,
  onCreateAnother,
  showDetailsAction = true,
  heading = 'Short Link & QR Code Ready',
}) {
  const [qrImageUrl, setQrImageUrl] = useState('');
  const [qrLoading, setQrLoading] = useState(true);
  const [qrError, setQrError] = useState('');
  const [copied, setCopied] = useState(false);
  const [downloading, setDownloading] = useState('');

  useEffect(() => {
    if (!link?.id) return undefined;
    let active = true;
    let objectUrl = '';

    async function loadQr() {
      setQrLoading(true);
      setQrError('');
      try {
        const blob = await linkService.fetchQrBlob(link.id, 'png');
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setQrImageUrl(objectUrl);
      } catch (err) {
        if (!active) return;
        setQrError(extractApiError(err, 'QR code image could not be loaded from storage.'));
      } finally {
        if (active) setQrLoading(false);
      }
    }

    loadQr();

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [link?.id]);

  if (!link) return null;

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(link.short_url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  async function handleDownload(format) {
    setDownloading(format);
    setQrError('');
    try {
      const blob = await linkService.fetchQrBlob(link.id, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${link.short_code}.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setQrError(extractApiError(err, `Could not download ${format.toUpperCase()} QR code.`));
    } finally {
      setDownloading('');
    }
  }

  return (
    <div className="qr-result-panel">
      <div className="card-header" style={{ marginBottom: 14 }}>
        <div>
          <h3 className="card-title">{heading}</h3>
          <span className="field-hint">
            This QR code encodes your short URL so destination updates keep working automatically.
          </span>
        </div>
        <span className="badge badge-success">Active</span>
      </div>

      {qrError && <Banner variant="warning">{qrError}</Banner>}

      <div className="qr-result-grid">
        <div className="qr-preview-box">
          {qrLoading ? (
            <span className="spinner" aria-label="Loading QR code" />
          ) : qrImageUrl ? (
            <img
              src={qrImageUrl}
              alt={`QR code for ${link.short_url}`}
            />
          ) : (
            <span className="field-hint" style={{ textAlign: 'center' }}>
              QR preview unavailable
            </span>
          )}
        </div>

        <div className="form-grid" style={{ gap: 12 }}>
          <div>
            <div className="stat-label" style={{ marginBottom: 2 }}>
              Generated Short URL
            </div>
            <div style={{ fontSize: 16, fontWeight: 700, color: 'var(--primary)', wordBreak: 'break-all' }}>
              {link.short_url}
            </div>
          </div>

          <div>
            <div className="stat-label" style={{ marginBottom: 2 }}>
              Current Destination URL
            </div>
            <div style={{ color: 'var(--text-secondary)', wordBreak: 'break-all' }}>
              {link.destination_url}
            </div>
          </div>

          <div className="actions-row" style={{ marginTop: 4 }}>
            <button type="button" className="btn btn-primary btn-sm" onClick={handleCopy}>
              {copied ? <Check size={15} /> : <Copy size={15} />}
              {copied ? 'Copied' : 'Copy Short URL'}
            </button>

            <a
              href={getShortRedirectHref(link)}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary btn-sm"
            >
              <ExternalLink size={15} />
              Open Short URL
            </a>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => handleDownload('png')}
              disabled={downloading === 'png'}
            >
              <Download size={15} />
              {downloading === 'png' ? 'Downloading...' : 'Download PNG'}
            </button>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => handleDownload('svg')}
              disabled={downloading === 'svg'}
            >
              <Download size={15} />
              {downloading === 'svg' ? 'Downloading...' : 'Download SVG'}
            </button>

            {showDetailsAction && (
              <RouterLink to={`/links/${link.id}`} className="btn btn-ghost btn-sm">
                Link Details
                <ArrowRight size={15} />
              </RouterLink>
            )}

            {onCreateAnother && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                onClick={onCreateAnother}
              >
                <Plus size={15} />
                Create Another Link
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
