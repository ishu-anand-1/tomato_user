import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { api, extractApiError } from '../../services/api';
import { BrandLogo } from '../../components/ui/Primitives';

export const ForgotPasswordPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [result, setResult] = useState<{ message: string; dev_reset_token?: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.post('/api/auth/forgot-password', { email });
      setResult(res.data);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hero-mesh flex min-h-screen flex-col bg-ivory text-ink">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
        <Link to="/"><BrandLogo /></Link>
      </div>
      <div className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="w-full max-w-md rounded-3xl border border-line bg-white p-8 shadow-floating">
          <h1 className="text-2xl font-extrabold text-forest-dark">Reset password</h1>
          <p className="mt-1.5 text-sm text-ink-muted">Enter your email to generate a password reset request.</p>
          {error && <p className="mt-4 rounded-xl border border-[#F6C5C5] bg-[#FDECEC] p-3 text-xs font-semibold text-crimson">{error}</p>}
          {result ? (
            <div className="mt-5 space-y-3 rounded-xl border border-forest-border bg-forest-soft p-4 text-xs text-forest">
              <p className="font-semibold">{result.message}</p>
              <p className="text-[11px] text-ink-muted">
                For security, raw reset tokens are never displayed on screen in standard mode.
              </p>
              <Link to="/reset-password" className="inline-block font-bold text-tomato hover:underline">
                Already have a reset token? Proceed →
              </Link>
            </div>
          ) : (
            <form onSubmit={submit} className="mt-5 space-y-4">
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="dark-input w-full rounded-xl px-4 py-2.5 text-sm"
              />
              <button type="submit" disabled={loading} className="btn-elastic cta-gradient w-full rounded-full py-3 text-sm font-extrabold text-white shadow-glow">
                {loading ? 'Sending...' : 'Request Reset Link'}
              </button>
            </form>
          )}
          <p className="mt-6 text-center text-xs text-ink-muted">
            <Link to="/login" className="font-bold text-forest hover:underline">Back to Sign In</Link>
          </p>
        </div>
      </div>
    </div>
  );
};

export const ResetPasswordPage: React.FC = () => {
  const [token, setToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.post('/api/auth/reset-password', { token, new_password: newPassword });
      setMessage(res.data.message);
    } catch (err) {
      setError(extractApiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="hero-mesh flex min-h-screen flex-col bg-ivory text-ink">
      <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-6 py-5">
        <Link to="/"><BrandLogo /></Link>
      </div>
      <div className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="w-full max-w-md rounded-3xl border border-line bg-white p-8 shadow-floating">
          <h1 className="text-2xl font-extrabold text-forest-dark">Choose new password</h1>
          {error && <p className="mt-4 rounded-xl border border-[#F6C5C5] bg-[#FDECEC] p-3 text-xs font-semibold text-crimson">{error}</p>}
          {message ? (
            <div className="mt-5 rounded-xl border border-forest-border bg-forest-soft p-4 text-sm font-semibold text-forest">
              <p>{message}</p>
              <Link to="/login" className="mt-2 inline-block font-bold text-tomato hover:underline">Sign In →</Link>
            </div>
          ) : (
            <form onSubmit={submit} className="mt-5 space-y-4">
              <input
                required
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Paste reset token"
                className="dark-input w-full rounded-xl px-4 py-2.5 text-sm"
              />
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password (min 8 characters)"
                className="dark-input w-full rounded-xl px-4 py-2.5 text-sm"
              />
              <button type="submit" disabled={loading} className="btn-elastic cta-gradient w-full rounded-full py-3 text-sm font-extrabold text-white shadow-glow">
                {loading ? 'Resetting...' : 'Reset Password'}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
