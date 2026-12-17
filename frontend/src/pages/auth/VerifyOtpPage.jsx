import { useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { RefreshCw, ShieldCheck } from 'lucide-react';
import { authService } from '../../services/authService';
import { useAuth } from '../../context/AuthContext';
import { extractApiError } from '../../utils/errors';
import { getDefaultRouteForRole } from '../../components/ProtectedRoute';
import Banner from '../../components/Banner';

export default function VerifyOtpPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { setAuthenticatedUser } = useAuth();

  const initialEmail = searchParams.get('email') || '';
  const method = searchParams.get('method') || 'otp';

  const [email, setEmail] = useState(initialEmail);
  const [otp, setOtp] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState(
    location.state?.notice ||
      (method === 'google'
        ? 'Google identity verified. Enter the 6-digit SNIP OTP sent to your email to finish signing in.'
        : method === 'admin'
        ? 'Admin sign-in requires OTP verification. Enter the 6-digit code sent to your email.'
        : 'Enter the 6-digit verification code sent to your email.')
  );

  async function handleVerify(e) {
    e.preventDefault();
    setError('');
    setSubmitting(true);

    try {
      await authService.verifyOtp(email.trim(), otp.trim());
      const profile = await setAuthenticatedUser();
      navigate(getDefaultRouteForRole(profile?.role), { replace: true });
    } catch (err) {
      setError(extractApiError(err, 'OTP verification failed.'));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend() {
    if (!email.trim()) {
      setError('Please enter your email address first.');
      return;
    }
    setError('');
    setResending(true);
    try {
      const res = await authService.requestOtp(email.trim());
      setInfo(res.message || 'A new OTP has been sent if your account is active.');
    } catch (err) {
      setError(extractApiError(err, 'Could not resend OTP.'));
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="brand-badge">S</span>
          <span style={{ fontSize: 22, fontWeight: 700, letterSpacing: '-0.02em' }}>SNIP</span>
        </div>

        <h1 className="auth-title">Verify One-Time Code</h1>
        <p className="auth-subtitle">Codes expire after 10 minutes and allow up to 5 attempts</p>

        {info && <Banner variant="info">{info}</Banner>}
        {error && <Banner variant="error">{error}</Banner>}

        <form onSubmit={handleVerify} className="form-grid" style={{ marginTop: 16 }}>
          <div className="field">
            <label htmlFor="verify-email">Work Email</label>
            <input
              id="verify-email"
              type="email"
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              readOnly={Boolean(initialEmail)}
            />
          </div>

          <div className="field">
            <label htmlFor="verify-otp">6-Digit OTP</label>
            <input
              id="verify-otp"
              type="text"
              inputMode="numeric"
              pattern="\d{6}"
              maxLength={6}
              className="input"
              placeholder="000000"
              value={otp}
              onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
              required
              style={{ letterSpacing: '0.25em', fontSize: 18, fontWeight: 700, textAlign: 'center' }}
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting || otp.length !== 6}>
            <ShieldCheck size={16} />
            {submitting ? 'Verifying...' : 'Verify & Sign In'}
          </button>

          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleResend}
            disabled={resending}
          >
            <RefreshCw size={15} />
            {resending ? 'Sending...' : 'Request New Code'}
          </button>
        </form>

        <div className="auth-footer">
          <Link to="/login">Back to Sign In</Link>
        </div>
      </div>
    </div>
  );
}
