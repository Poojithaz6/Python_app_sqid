import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Lock } from 'lucide-react';
import { authService } from '../../services/authService';
import { extractApiError } from '../../utils/errors';
import { validatePasswordStrength } from '../../utils/validators';
import Banner from '../../components/Banner';

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';

  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    if (!token || token.length < 20) {
      setError('Invalid or missing password reset token.');
      return;
    }

    const pwError = validatePasswordStrength(newPassword);
    if (pwError) {
      setError(pwError);
      return;
    }

    if (newPassword !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await authService.resetPassword(token, newPassword);
      setSuccessMsg(res.message || 'Password reset successfully. Please log in again.');
    } catch (err) {
      setError(extractApiError(err, 'Could not reset password.'));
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

        <h1 className="auth-title">Set a new password</h1>
        <p className="auth-subtitle">Reset links are single-use and expire after 30 minutes</p>

        {!token ? (
          <div className="form-grid">
            <Banner variant="error">
              This password reset link is missing a token or is malformed.
            </Banner>
            <Link to="/forgot-password" className="btn btn-primary">
              Request a New Reset Link
            </Link>
          </div>
        ) : successMsg ? (
          <div className="form-grid">
            <Banner variant="success">{successMsg}</Banner>
            <Link to="/login" className="btn btn-primary">
              Sign In
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="form-grid">
            {error && (
              <>
                <Banner variant="error">{error}</Banner>
                <div style={{ fontSize: 13 }}>
                  Need a fresh link? <Link to="/forgot-password">Request another reset link</Link>
                </div>
              </>
            )}

            <div className="field">
              <label htmlFor="reset-pw">New Password</label>
              <input
                id="reset-pw"
                type="password"
                className="input"
                placeholder="Min 12 characters"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                autoComplete="new-password"
              />
            </div>

            <div className="field">
              <label htmlFor="reset-confirm">Confirm New Password</label>
              <input
                id="reset-confirm"
                type="password"
                className="input"
                placeholder="Repeat new password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                autoComplete="new-password"
              />
            </div>

            <span className="field-hint">
              Must include at least 12 characters, uppercase, lowercase, a number, and a special character.
            </span>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Lock size={16} />
              {submitting ? 'Updating Password...' : 'Reset Password'}
            </button>
          </form>
        )}

        <div className="auth-footer">
          <Link to="/login">Back to Sign In</Link>
        </div>
      </div>
    </div>
  );
}
