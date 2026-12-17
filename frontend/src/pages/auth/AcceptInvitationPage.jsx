import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { UserCheck } from 'lucide-react';
import { authService } from '../../services/authService';
import { extractApiError } from '../../utils/errors';
import { validatePasswordStrength } from '../../utils/validators';
import Banner from '../../components/Banner';

export default function AcceptInvitationPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';

  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    if (!token || token.length < 20) {
      setError('Invalid or missing invitation token.');
      return;
    }

    const pwError = validatePasswordStrength(password);
    if (pwError) {
      setError(pwError);
      return;
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await authService.acceptInvitation(token, password);
      setSuccessMsg(res.message || 'Invitation accepted. You can now log in.');
    } catch (err) {
      setError(extractApiError(err, 'Could not accept invitation.'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-badge">S</span>
          <span style={{ fontSize: 22, fontWeight: 700, letterSpacing: '-0.02em' }}>SNIP</span>
        </div>

        <h1 className="auth-title">Accept Your Invitation</h1>
        <p className="auth-subtitle">
          Set your password to activate your company SNIP account
        </p>

        {!token ? (
          <Banner variant="error">
            This invitation link is invalid or incomplete. Please check your email or ask your company Admin to resend the invitation.
          </Banner>
        ) : successMsg ? (
          <div className="form-grid">
            <Banner variant="success">{successMsg}</Banner>
            <Link to="/login" className="btn btn-primary">
              Sign In to SNIP
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="form-grid">
            {error && (
              <Banner variant="error">
                <div>
                  <div>{error}</div>
                  <div style={{ marginTop: 6, fontSize: 12.5 }}>
                    If this invitation was replaced, revoked, expired, or already used, ask your company Admin for a new invitation.
                  </div>
                </div>
              </Banner>
            )}

            <div className="field">
              <label htmlFor="invite-pw">Create Password</label>
              <input
                id="invite-pw"
                type="password"
                className="input"
                placeholder="Min 12 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="new-password"
              />
            </div>

            <div className="field">
              <label htmlFor="invite-confirm">Confirm Password</label>
              <input
                id="invite-confirm"
                type="password"
                className="input"
                placeholder="Repeat password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                autoComplete="new-password"
              />
            </div>

            <span className="field-hint">
              Password must contain at least 12 characters with uppercase, lowercase, a number, and a special character.
            </span>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <UserCheck size={16} />
              {submitting ? 'Activating Account...' : 'Activate Account'}
            </button>
          </form>
        )}

        <div className="auth-footer">
          Already activated? <Link to="/login">Sign in</Link>
        </div>
      </div>
    </div>
  );
}
