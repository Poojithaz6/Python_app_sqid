import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Lock, Shield } from 'lucide-react';
import { authService } from '../services/authService';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../utils/errors';
import { validatePasswordStrength } from '../utils/validators';
import Banner from '../components/Banner';
import { RoleBadge, StatusBadge } from '../components/RoleBadge';

export default function SecurityPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  async function handleChangePassword(e) {
    e.preventDefault();
    setError('');

    const pwError = validatePasswordStrength(newPassword, user?.email);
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
      await authService.changePassword(newPassword);
      await logout();
      navigate('/login', { replace: true });
    } catch (err) {
      setError(extractApiError(err, 'Could not change password.'));
      setSubmitting(false);
    }
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Account & Security</h1>
          <p className="page-subtitle">Review your company profile and update your password</p>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Shield size={18} />
              Profile Overview
            </h2>
            <RoleBadge role={user?.role} />
          </div>

          <div className="form-grid" style={{ gap: 14 }}>
            <div>
              <div className="stat-label">Full Name</div>
              <div style={{ fontWeight: 600 }}>{user?.full_name}</div>
            </div>
            <div>
              <div className="stat-label">Work Email</div>
              <div style={{ fontWeight: 600 }}>{user?.email}</div>
            </div>
            <div>
              <div className="stat-label">Company</div>
              <div style={{ fontWeight: 600 }}>
                {user?.company_name} ({user?.company_domain})
              </div>
            </div>
            <div>
              <div className="stat-label">Account Status</div>
              <StatusBadge status={user?.status} />
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Lock size={18} />
              Change Password
            </h2>
          </div>

          <Banner variant="info">
            Changing your password immediately revokes all active sessions. You will need to sign in again.
          </Banner>

          {error && <Banner variant="error">{error}</Banner>}

          <form onSubmit={handleChangePassword} className="form-grid" style={{ marginTop: 14 }}>
            <div className="field">
              <label htmlFor="sec-new-pw">New Password</label>
              <input
                id="sec-new-pw"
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
              <label htmlFor="sec-confirm-pw">Confirm New Password</label>
              <input
                id="sec-confirm-pw"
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
              Password requires at least 12 characters with uppercase, lowercase, a number, and a special character.
            </span>

            <div>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Updating Password...' : 'Update Password'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
