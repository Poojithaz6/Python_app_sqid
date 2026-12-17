import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail } from 'lucide-react';
import { authService } from '../../services/authService';
import { extractApiError } from '../../utils/errors';
import Banner from '../../components/Banner';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [sentMessage, setSentMessage] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setSentMessage('');
    setSubmitting(true);

    try {
      const res = await authService.forgotPassword(email.trim());
      setSentMessage(
        res.message || 'If the account exists, a password reset link has been sent.'
      );
    } catch (err) {
      setError(extractApiError(err, 'Could not send reset link.'));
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

        <h1 className="auth-title">Reset your password</h1>
        <p className="auth-subtitle">
          Enter your work email and we will send you a magic reset link
        </p>

        {error && <Banner variant="error">{error}</Banner>}
        {sentMessage && <Banner variant="success">{sentMessage}</Banner>}

        <form onSubmit={handleSubmit} className="form-grid" style={{ marginTop: 16 }}>
          <div className="field">
            <label htmlFor="forgot-email">Work Email</label>
            <input
              id="forgot-email"
              type="email"
              className="input"
              placeholder="you@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting}>
            <Mail size={16} />
            {submitting ? 'Sending Reset Link...' : 'Send Reset Link'}
          </button>
        </form>

        <div className="auth-footer">
          Remember your password? <Link to="/login">Sign in</Link>
        </div>
      </div>
    </div>
  );
}
