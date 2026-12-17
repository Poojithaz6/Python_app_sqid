import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Building2 } from 'lucide-react';
import { authService } from '../../services/authService';
import { extractApiError } from '../../utils/errors';
import { validatePasswordStrength } from '../../utils/validators';
import Banner from '../../components/Banner';

export default function RegisterPage() {
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    workspace_name: '',
    password: '',
    confirm_password: '',
    accept_terms: false,
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  function updateField(key, value) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setSuccessMsg('');

    const pwError = validatePasswordStrength(form.password, form.email);
    if (pwError) {
      setError(pwError);
      return;
    }

    if (form.password !== form.confirm_password) {
      setError('Passwords do not match.');
      return;
    }

    if (!form.accept_terms) {
      setError('You must accept the terms and conditions.');
      return;
    }

    setSubmitting(true);
    try {
      const result = await authService.register({
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        workspace_name: form.workspace_name.trim(),
        password: form.password,
        accept_terms: form.accept_terms,
      });
      setSuccessMsg(
        result.message ||
          'Company and admin account created. Sign in to complete OTP verification.'
      );
    } catch (err) {
      setError(extractApiError(err, 'Registration failed.'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card" style={{ maxWidth: 480 }}>
        <div className="auth-brand">
          <span className="brand-badge">S</span>
          <span style={{ fontSize: 22, fontWeight: 700, letterSpacing: '-0.02em' }}>SNIP</span>
        </div>

        <h1 className="auth-title">Create your company account</h1>
        <p className="auth-subtitle">
          Register your organization domain and Admin account
        </p>

        <Banner variant="info">
          Company registration requires a corporate email domain. Personal email domains
          (such as Gmail or Yahoo) are not permitted.
        </Banner>

        {error && <Banner variant="error">{error}</Banner>}

        {successMsg ? (
          <div style={{ marginTop: 14 }} className="form-grid">
            <Banner variant="success">{successMsg}</Banner>
            <Link to="/login" className="btn btn-primary">
              Proceed to Sign In
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="form-grid" style={{ marginTop: 16 }}>
            <div className="field">
              <label htmlFor="reg-name">Full Name</label>
              <input
                id="reg-name"
                type="text"
                className="input"
                placeholder="Jane Doe"
                value={form.full_name}
                onChange={(e) => updateField('full_name', e.target.value)}
                required
                minLength={2}
              />
            </div>

            <div className="field">
              <label htmlFor="reg-company">Company Name</label>
              <input
                id="reg-company"
                type="text"
                className="input"
                placeholder="Acme Corporation"
                value={form.workspace_name}
                onChange={(e) => updateField('workspace_name', e.target.value)}
                required
                minLength={2}
              />
            </div>

            <div className="field">
              <label htmlFor="reg-email">Company Email</label>
              <input
                id="reg-email"
                type="email"
                className="input"
                placeholder="admin@acme.com"
                value={form.email}
                onChange={(e) => updateField('email', e.target.value)}
                required
              />
            </div>

            <div className="form-row">
              <div className="field">
                <label htmlFor="reg-password">Password</label>
                <input
                  id="reg-password"
                  type="password"
                  className="input"
                  placeholder="Min 12 characters"
                  value={form.password}
                  onChange={(e) => updateField('password', e.target.value)}
                  required
                  autoComplete="new-password"
                />
              </div>

              <div className="field">
                <label htmlFor="reg-confirm">Confirm Password</label>
                <input
                  id="reg-confirm"
                  type="password"
                  className="input"
                  placeholder="Repeat password"
                  value={form.confirm_password}
                  onChange={(e) => updateField('confirm_password', e.target.value)}
                  required
                  autoComplete="new-password"
                />
              </div>
            </div>

            <span className="field-hint">
              Password must be at least 12 characters with uppercase, lowercase, a number, and a special character.
            </span>

            <label className="checkbox-row">
              <input
                type="checkbox"
                checked={form.accept_terms}
                onChange={(e) => updateField('accept_terms', e.target.checked)}
              />
              <span>I accept the SNIP Terms of Service and Privacy Policy.</span>
            </label>

            <button type="submit" className="btn btn-primary" disabled={submitting}>
              <Building2 size={16} />
              {submitting ? 'Creating Account...' : 'Create Company Account'}
            </button>
          </form>
        )}

        <div className="auth-footer">
          Already have an account? <Link to="/login">Sign in</Link>
        </div>
      </div>
    </div>
  );
}
