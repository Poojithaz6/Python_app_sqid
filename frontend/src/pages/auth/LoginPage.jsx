import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { KeyRound, Mail } from 'lucide-react';
import { authService } from '../../services/authService';
import { useAuth } from '../../context/AuthContext';
import { extractApiError } from '../../utils/errors';
import { getDefaultRouteForRole } from '../../components/ProtectedRoute';
import Banner from '../../components/Banner';

export default function LoginPage() {
  const navigate = useNavigate();
  const { setAuthenticatedUser, sessionNotice, clearSessionNotice } = useAuth();

  const [mode, setMode] = useState('password');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  async function handlePasswordLogin(e) {
    e.preventDefault();
    setError('');
    clearSessionNotice();
    setSubmitting(true);

    try {
      const result = await authService.login({ email: email.trim(), password });
      if (result.requires_otp) {
        navigate(
          `/verify-otp?${new URLSearchParams({
            email: result.email || email.trim(),
            method: 'admin',
          }).toString()}`,
          { state: { notice: result.message } }
        );
        return;
      }

      const profile = await setAuthenticatedUser();
      navigate(getDefaultRouteForRole(profile?.role), { replace: true });
    } catch (err) {
      setError(extractApiError(err, 'Invalid email or password.'));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleOtpRequest(e) {
    e.preventDefault();
    setError('');
    clearSessionNotice();
    setSubmitting(true);

    try {
      const result = await authService.requestOtp(email.trim());
      navigate(
        `/verify-otp?${new URLSearchParams({
          email: email.trim(),
          method: 'otp',
        }).toString()}`,
        { state: { notice: result.message } }
      );
    } catch (err) {
      setError(extractApiError(err, 'Could not send OTP.'));
    } finally {
      setSubmitting(false);
    }
  }

  function handleGoogleSignIn() {
    window.location.href = authService.getGoogleLoginUrl();
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-badge">S</span>
          <span style={{ fontSize: 22, fontWeight: 700, letterSpacing: '-0.02em' }}>SNIP</span>
        </div>

        <h1 className="auth-title">Sign in to your account</h1>
        <p className="auth-subtitle">Enterprise URL shortener and QR link management</p>

        {sessionNotice && (
          <Banner variant="warning" onClose={clearSessionNotice}>
            {sessionNotice}
          </Banner>
        )}

        {error && <Banner variant="error">{error}</Banner>}

        <div className="auth-tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'password'}
            className={`auth-tab ${mode === 'password' ? 'active' : ''}`}
            onClick={() => {
              setMode('password');
              setError('');
            }}
          >
            Email & Password
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'otp'}
            className={`auth-tab ${mode === 'otp' ? 'active' : ''}`}
            onClick={() => {
              setMode('otp');
              setError('');
            }}
          >
            Passwordless OTP
          </button>
        </div>

        {mode === 'password' ? (
          <form onSubmit={handlePasswordLogin} className="form-grid">
            <div className="field">
              <label htmlFor="login-email">Work Email</label>
              <input
                id="login-email"
                type="email"
                className="input"
                placeholder="you@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
              />
            </div>

            <div className="field">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <label htmlFor="login-password">Password</label>
                <Link to="/forgot-password" style={{ fontSize: 12.5 }}>
                  Forgot password?
                </Link>
              </div>
              <input
                id="login-password"
                type="password"
                className="input"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <KeyRound size={16} />
              {submitting ? 'Signing in...' : 'Sign In'}
            </button>
          </form>
        ) : (
          <form onSubmit={handleOtpRequest} className="form-grid">
            <Banner variant="info">
              We will send a 6-digit one-time verification code to your active work email.
            </Banner>

            <div className="field">
              <label htmlFor="otp-email">Work Email</label>
              <input
                id="otp-email"
                type="email"
                className="input"
                placeholder="you@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="email"
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Mail size={16} />
              {submitting ? 'Sending OTP...' : 'Send Login Code'}
            </button>
          </form>
        )}

        <div className="divider">or</div>

        <button
          type="button"
          className="btn btn-secondary"
          style={{ width: '100%' }}
          onClick={handleGoogleSignIn}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
            <path
              fill="#4285F4"
              d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17z"
            />
            <path
              fill="#34A853"
              d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24z"
            />
            <path
              fill="#FBBC05"
              d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14z"
            />
            <path
              fill="#EA4335"
              d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96z"
            />
          </svg>
          Continue with Google
        </button>

        <div className="auth-footer">
          Registering a new company? <Link to="/register">Create company account</Link>
        </div>
      </div>
    </div>
  );
}
