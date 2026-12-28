import React, { useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  FileText,
  KeyRound,
  Loader2,
  Lock,
  Mail,
  Monitor,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Youtube,
} from 'lucide-react';
import { BrandLogo } from '../../components/BrandLogo';
import { CyberBackground } from '../../components/graphics/CyberBackground';
import { SecurityAssurancePill } from '../../components/ui/Primitives';
import { YouTubeOAuthWorkspace } from '../../components/youtube-oauth/YouTubeOAuthWorkspace';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import { requestPasswordReset } from '../../services/authService';
import type { UserRole } from '../../types/harmlock';

export const AuthExperience: React.FC = () => {
  const {
    authScreen,
    setAuthScreen,
    login,
    register,
    pushToast,
  } = useHarmLock();

  const isLive = isLiveBackendConfigured();

  // Login form state (never pre-fill demo credentials when live auth is enabled)
  const [loginEmail, setLoginEmail] = useState(isLive ? '' : 'elena.vance@harmlock-sec.edu');
  const [loginPassword, setLoginPassword] = useState(isLive ? '' : 'HarmLock#2026');
  const [showLoginPwd, setShowLoginPwd] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [loginSubmitting, setLoginSubmitting] = useState(false);
  const [loginError, setLoginError] = useState('');

  // Register form state
  const [regName, setRegName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');
  const [showRegPwd, setShowRegPwd] = useState(false);
  const [regRole, setRegRole] = useState<UserRole>('normal');
  const [regPwdError, setRegPwdError] = useState('');
  const [regError, setRegError] = useState('');
  const [regSubmitting, setRegSubmitting] = useState(false);

  // Forgot password state
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotSent, setForgotSent] = useState(false);
  const [forgotSubmitting, setForgotSubmitting] = useState(false);
  const [forgotNotice, setForgotNotice] = useState('');
  const [forgotIsUnavailable, setForgotIsUnavailable] = useState(false);

  // Google / Onboarding email
  const [pendingGoogleEmail, setPendingGoogleEmail] = useState(
    isLive ? '' : 'elena.vance@harmlock-sec.edu'
  );

  const handleLoginSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setLoginError('');
    if (!e.currentTarget.checkValidity()) {
      e.currentTarget.reportValidity();
      return;
    }
    setLoginSubmitting(true);
    try {
      const result = await login(loginEmail, loginPassword, rememberMe, 'normal');
      if (!result.ok) {
        setLoginError(result.error || 'Invalid email or password.');
      }
    } finally {
      setLoginSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setRegPwdError('');
    setRegError('');
    if (!e.currentTarget.checkValidity()) {
      e.currentTarget.reportValidity();
      return;
    }
    if (regPassword !== regConfirmPassword) {
      setRegPwdError('Passwords do not match. Please re-enter matching passwords.');
      return;
    }
    if (!isLive && regRole === 'creator') {
      setPendingGoogleEmail(regEmail);
      setAuthScreen('connect-youtube');
      pushToast({
        variant: 'info',
        title: 'Account details verified',
        description: 'Next, connect your YouTube channel or continue in Demo Mode.',
      });
      return;
    }
    setRegSubmitting(true);
    try {
      const result = await register(regName, regEmail, regPassword, regRole);
      if (!result.ok) {
        setRegError(result.error || 'Unable to create account.');
      }
    } finally {
      setRegSubmitting(false);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setForgotNotice('');
    setForgotIsUnavailable(false);
    if (!e.currentTarget.checkValidity()) {
      e.currentTarget.reportValidity();
      return;
    }

    if (!isLive) {
      setForgotSent(true);
      pushToast({
        variant: 'info',
        title: 'Recovery instructions sent (Demo)',
        description: 'Check your inbox simulation or return to Login.',
      });
      return;
    }

    setForgotSubmitting(true);
    try {
      const res = await requestPasswordReset(forgotEmail.trim());
      if (res.ok) {
        setForgotSent(true);
        setForgotNotice(res.data?.message || 'Password reset request accepted.');
      } else {
        setForgotIsUnavailable(true);
        setForgotNotice(
          res.data?.message ||
            res.error ||
            'Password reset email delivery is not configured on this server. No reset email was sent.'
        );
      }
    } finally {
      setForgotSubmitting(false);
    }
  };

  // --- LOGIN SCREEN (Matches Sketch 1 Split Layout) ---
  if (authScreen === 'login') {
    return (
      <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] flex flex-col lg:grid lg:grid-cols-12 relative overflow-hidden">
        {/* Left Cybersecurity Hero Panel */}
        <section className="lg:col-span-6 relative flex flex-col justify-between p-6 sm:p-10 lg:p-12 bg-[#081020] border-b lg:border-b-0 lg:border-r border-[var(--hl-border)] overflow-hidden">
          <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-95" />

          <div className="relative z-10 flex items-center justify-between gap-4">
            <BrandLogo />
            <SecurityAssurancePill text="Zero-Trust Evidence Integrity" />
          </div>

          {/* Center Hero Illustration + Title */}
          <div className="relative z-10 my-8 lg:my-auto max-w-lg mx-auto w-full text-center">
            {/* Stylized Security Workstation Illustration */}
            <div className="mx-auto max-w-[340px] rounded-2xl border border-blue-500/30 bg-[#0D182F]/90 p-4 shadow-[0_20px_50px_rgba(2,6,23,0.7)] backdrop-blur-sm mb-7">
              <div className="flex items-center justify-between border-b border-slate-700/70 pb-2.5 mb-3">
                <div className="flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-400/80" />
                  <span className="w-2.5 h-2.5 rounded-full bg-amber-400/80" />
                  <span className="w-2.5 h-2.5 rounded-full bg-emerald-400/80" />
                </div>
                <span className="font-mono-code text-[10px] text-blue-300/90">
                  HARMLOCK // SHIELD ACTIVE
                </span>
              </div>
              <div className="rounded-xl bg-[#091224] border border-blue-500/20 p-4 flex flex-col items-center">
                <div className="w-12 h-12 rounded-xl bg-gradient-to-br from-blue-500/25 to-violet-500/25 border border-blue-400/40 flex items-center justify-center mb-2.5">
                  <ShieldCheck className="w-6 h-6 text-blue-400" />
                </div>
                <div className="text-lg font-bold tracking-tight text-white">HarmLock</div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  AI Comment Screening & Evidence Vault
                </div>
                <div className="mt-3 w-full grid grid-cols-3 gap-2 text-[10px]">
                  <div className="rounded-md bg-red-500/15 border border-red-400/35 py-1 text-red-200 font-semibold">
                    Severe
                  </div>
                  <div className="rounded-md bg-orange-500/15 border border-orange-400/35 py-1 text-orange-200 font-semibold">
                    Moderate
                  </div>
                  <div className="rounded-md bg-yellow-500/15 border border-yellow-400/35 py-1 text-yellow-200 font-semibold">
                    Low
                  </div>
                </div>
              </div>
              <div className="mx-auto mt-2.5 h-1.5 w-24 rounded-full bg-slate-700/80" />
            </div>

            <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-white">
              HarmLock
            </h1>
            <p className="mt-2 text-sm sm:text-base text-slate-300 font-medium">
              AI-Powered Cyberbullying Detection and Prevention System
            </p>
          </div>

          {/* 3 Feature Blocks matching Sketch 1 */}
          <div className="relative z-10 grid grid-cols-1 sm:grid-cols-3 gap-3 max-w-xl mx-auto w-full">
            <div className="rounded-xl border border-blue-500/25 bg-[#0E1930]/85 p-3.5 text-center backdrop-blur-xs">
              <ShieldAlert className="w-4 h-4 text-blue-400 mx-auto mb-1.5" />
              <div className="text-xs font-semibold text-white leading-snug">
                Detect Harmful Content
              </div>
            </div>
            <div className="rounded-xl border border-violet-500/25 bg-[#0E1930]/85 p-3.5 text-center backdrop-blur-xs">
              <Lock className="w-4 h-4 text-violet-400 mx-auto mb-1.5" />
              <div className="text-xs font-semibold text-white leading-snug">
                Preserve Digital Evidence
              </div>
            </div>
            <div className="rounded-xl border border-blue-500/25 bg-[#0E1930]/85 p-3.5 text-center backdrop-blur-xs">
              <FileText className="w-4 h-4 text-sky-400 mx-auto mb-1.5" />
              <div className="text-xs font-semibold text-white leading-snug">
                Generate Cybercrime Report
              </div>
            </div>
          </div>
        </section>

        {/* Right Login Form Column */}
        <section className="lg:col-span-6 flex flex-col justify-center p-6 sm:p-10 lg:p-14 hl-cyber-grid relative">
          <div className="max-w-md w-full mx-auto hl-card p-6 sm:p-8 space-y-5 hl-animate-in">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)]">
                <ShieldCheck className="w-4 h-4 text-[var(--hl-accent-fg)]" />
                HarmLock Access Portal
              </span>
              <span className="text-[11px] font-semibold hl-pill-accent rounded-full px-2.5 py-0.5">
                {isLive ? 'Live Auth' : 'Demo Ready'}
              </span>
            </div>

            <div>
              <h2 className="text-2xl sm:text-3xl font-bold text-[var(--hl-text)] tracking-tight">
                Welcome Back!
              </h2>
              <p className="text-sm text-[var(--hl-text-secondary)] mt-1">
                Login to continue to your account. Normal users do not need a YouTube channel.
              </p>
            </div>

            <form onSubmit={handleLoginSubmit} className="space-y-4">
              <div className="hl-field">
                <label
                  htmlFor="login-email"
                  className="block text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1.5"
                >
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="login-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={loginEmail}
                    onChange={(e) => setLoginEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="hl-input pl-9"
                  />
                </div>
                <p className="hl-error-msg">Enter a valid email address.</p>
              </div>

              <div className="hl-field">
                <label
                  htmlFor="login-password"
                  className="block text-xs font-semibold uppercase tracking-wider text-[var(--hl-text-secondary)] mb-1.5"
                >
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                  <input
                    id="login-password"
                    type={showLoginPwd ? 'text' : 'password'}
                    required
                    minLength={isLive ? 1 : 6}
                    autoComplete="current-password"
                    value={loginPassword}
                    onChange={(e) => {
                      setLoginPassword(e.target.value);
                      setLoginError('');
                    }}
                    placeholder="Enter your password"
                    className="hl-input pl-9 pr-10"
                  />
                  <button
                    type="button"
                    onClick={() => setShowLoginPwd((v) => !v)}
                    aria-label={showLoginPwd ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[var(--hl-text-muted)] hover:text-[var(--hl-text)] cursor-pointer"
                  >
                    {showLoginPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <p className="hl-error-msg">
                  {isLive ? 'Please enter your password.' : 'Password must be at least 6 characters.'}
                </p>
              </div>

              {loginError && (
                <div
                  role="alert"
                  className="rounded-lg border border-[var(--hl-danger-border)] bg-[var(--hl-danger-bg)] px-3 py-2.5 text-xs text-[var(--hl-danger-fg)] flex items-start gap-2"
                >
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{loginError}</span>
                </div>
              )}

              <div className="flex items-center justify-between gap-2 text-xs">
                <label className="inline-flex items-center gap-2 text-[var(--hl-text-secondary)] cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="rounded border-[var(--hl-border-strong)] accent-blue-500"
                  />
                  Remember me
                </label>
                <button
                  type="button"
                  onClick={() => setAuthScreen('forgot-password')}
                  className="font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
                >
                  Forgot Password?
                </button>
              </div>

              <button
                type="submit"
                disabled={loginSubmitting}
                className="w-full hl-btn-primary rounded-lg py-2.5 px-4 text-sm font-semibold cursor-pointer flex items-center justify-center gap-2 disabled:opacity-65 disabled:cursor-not-allowed"
              >
                {loginSubmitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Signing in…
                  </>
                ) : (
                  <>
                    Login
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

            <div className="relative flex items-center py-1">
              <div className="flex-1 border-t border-[var(--hl-border)]" />
              <span className="px-3 text-xs text-[var(--hl-text-muted)] uppercase">or</span>
              <div className="flex-1 border-t border-[var(--hl-border)]" />
            </div>

            <button
              type="button"
              onClick={() => {
                if (isLive) {
                  pushToast({
                    variant: 'info',
                    title: 'Google OAuth not configured yet',
                    description: 'Please sign in or create an account with your email and password.',
                  });
                  return;
                }
                setPendingGoogleEmail(loginEmail || 'elena.vance@harmlock-sec.edu');
                setAuthScreen('role-select');
              }}
              className="w-full rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] py-2.5 px-4 text-sm font-medium text-[var(--hl-text)] cursor-pointer flex items-center justify-center gap-2.5 transition-colors"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#4285F4"
                  d="M23.745 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-8.97Z"
                />
                <path
                  fill="#34A853"
                  d="M12 24c3.3 0 6.08-1.09 8.1-2.96l-3.88-3.05c-1.1.74-2.51 1.18-4.22 1.18-3.24 0-5.99-2.19-6.97-5.13H1.03v3.14C3.04 21.17 7.21 24 12 24Z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.03 14.04A7.18 7.18 0 0 1 4.65 12c0-.71.13-1.4.38-2.04V6.82H1.03A11.98 11.98 0 0 0 0 12c0 1.94.46 3.77 1.03 5.18l4-3.14Z"
                />
                <path
                  fill="#EA4335"
                  d="M12 4.83c1.8 0 3.41.62 4.68 1.83l3.51-3.51C18.07 1.19 15.3 0 12 0 7.21 0 3.04 2.83 1.03 6.82l4 3.14c.98-2.94 3.73-5.13 6.97-5.13Z"
                />
              </svg>
              Continue with Google
            </button>

            <p className="text-center text-xs text-[var(--hl-text-secondary)]">
              Don&apos;t have an account?{' '}
              <button
                type="button"
                onClick={() => setAuthScreen('register')}
                className="font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
              >
                Sign Up
              </button>
            </p>

            {/* Separate, clearly visible Connect Your YouTube Channel card */}
            <div className="rounded-xl border border-[var(--hl-violet-border)] bg-[var(--hl-violet-bg)] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <Youtube className="w-4 h-4 text-red-500 shrink-0" />
                  <h3 className="text-sm font-semibold text-[var(--hl-text)]">
                    Connect Your YouTube Channel
                  </h3>
                </div>
                <p className="text-xs text-[var(--hl-text-secondary)] leading-relaxed">
                  Link your channel to monitor comments and detect cyberbullying automatically.
                </p>
              </div>
              <button
                type="button"
                onClick={() => {
                  setAuthScreen('connect-youtube');
                }}
                className="shrink-0 rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] px-3.5 py-2 text-xs font-semibold text-[var(--hl-violet-fg)] cursor-pointer transition-colors"
              >
                Connect Channel
              </button>
            </div>
          </div>
        </section>
      </div>
    );
  }

  // --- REGISTRATION PAGE ---
  if (authScreen === 'register') {
    return (
      <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] flex items-center justify-center p-4 sm:p-8 relative overflow-hidden">
        <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-55" />
        <div className="relative z-10 w-full max-w-lg hl-card p-6 sm:p-8 space-y-5 hl-animate-in">
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setAuthScreen('login')}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Login
            </button>
            <BrandLogo compact />
          </div>

          <div>
            <h1 className="text-2xl font-bold text-[var(--hl-text)]">Create HarmLock Account</h1>
            <p className="text-xs text-[var(--hl-text-secondary)] mt-1">
              Choose whether you are monitoring public YouTube content or protecting your own YouTube channel.
            </p>
          </div>

          <form onSubmit={handleRegisterSubmit} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setRegRole('normal')}
                className={`text-left rounded-xl border p-3.5 transition-colors cursor-pointer ${
                  regRole === 'normal'
                    ? 'border-blue-500 bg-blue-500/12'
                    : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <UserCheck className="w-4 h-4 text-blue-400" />
                  {regRole === 'normal' && <CheckCircle2 className="w-4 h-4 text-blue-400" />}
                </div>
                <div className="mt-2 text-xs font-semibold text-[var(--hl-text)]">Normal User</div>
                <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                  Search public videos, collect evidence & generate reports.
                </div>
              </button>

              <button
                type="button"
                onClick={() => setRegRole('creator')}
                className={`text-left rounded-xl border p-3.5 transition-colors cursor-pointer ${
                  regRole === 'creator'
                    ? 'border-violet-500 bg-violet-500/12'
                    : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <Youtube className="w-4 h-4 text-red-400" />
                  {regRole === 'creator' && <CheckCircle2 className="w-4 h-4 text-violet-400" />}
                </div>
                <div className="mt-2 text-xs font-semibold text-[var(--hl-text)]">
                  YouTube Creator
                </div>
                <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                  Connect your channel via OAuth to monitor & moderate comments.
                </div>
              </button>
            </div>

            <div className="hl-field">
              <label htmlFor="reg-name" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Full Name
              </label>
              <input
                id="reg-name"
                type="text"
                required
                autoComplete="name"
                value={regName}
                onChange={(e) => setRegName(e.target.value)}
                placeholder="e.g., Nadia Karim"
                className="hl-input"
              />
              <p className="hl-error-msg">Please enter your full name.</p>
            </div>

            <div className="hl-field">
              <label htmlFor="reg-email" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Email Address
              </label>
              <input
                id="reg-email"
                type="email"
                required
                autoComplete="email"
                value={regEmail}
                onChange={(e) => setRegEmail(e.target.value)}
                placeholder="name@domain.com"
                className="hl-input"
              />
              <p className="hl-error-msg">Enter a valid email address.</p>
            </div>

            <div className="hl-field">
              <label htmlFor="reg-password" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Password
              </label>
              <p id="reg-pwd-hint" className="text-[11px] text-[var(--hl-text-muted)] mb-1.5">
                Minimum 8 characters with uppercase, lowercase, and a number.
              </p>
              <div className="relative">
                <input
                  id="reg-password"
                  type={showRegPwd ? 'text' : 'password'}
                  required
                  minLength={8}
                  pattern="(?=.*\d)(?=.*[a-z])(?=.*[A-Z]).{8,}"
                  autoComplete="new-password"
                  aria-describedby="reg-pwd-hint"
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  placeholder="Create a strong password"
                  className="hl-input pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShowRegPwd((v) => !v)}
                  aria-label={showRegPwd ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[var(--hl-text-muted)] hover:text-[var(--hl-text)] cursor-pointer"
                >
                  {showRegPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              <p className="hl-error-msg">
                Password must be 8+ characters with upper, lower, and numeric characters.
              </p>
            </div>

            <div className="hl-field">
              <label htmlFor="reg-confirm" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Confirm Password
              </label>
              <input
                id="reg-confirm"
                type={showRegPwd ? 'text' : 'password'}
                required
                autoComplete="new-password"
                value={regConfirmPassword}
                onChange={(e) => {
                  setRegConfirmPassword(e.target.value);
                  setRegPwdError('');
                }}
                placeholder="Re-enter password"
                className="hl-input"
              />
              {regPwdError && (
                <p className="hl-error-msg" data-visible="true">
                  {regPwdError}
                </p>
              )}
            </div>

            {regError && (
              <div
                role="alert"
                className="rounded-lg border border-[var(--hl-danger-border)] bg-[var(--hl-danger-bg)] px-3 py-2.5 text-xs text-[var(--hl-danger-fg)] flex items-start gap-2"
              >
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <span>{regError}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={regSubmitting}
              className="w-full hl-btn-primary rounded-lg py-2.5 text-sm font-semibold cursor-pointer flex items-center justify-center gap-2 disabled:opacity-65 disabled:cursor-not-allowed"
            >
              {regSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Creating Account…
                </>
              ) : !isLive && regRole === 'creator' ? (
                'Continue to Connect Channel'
              ) : (
                'Create Account'
              )}
            </button>
          </form>
        </div>
      </div>
    );
  }

  // --- FORGOT PASSWORD PAGE ---
  if (authScreen === 'forgot-password') {
    return (
      <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] flex items-center justify-center p-4 relative overflow-hidden">
        <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-45" />
        <div className="relative z-10 w-full max-w-md hl-card p-6 sm:p-8 space-y-5 hl-animate-in">
          <button
            type="button"
            onClick={() => {
              setForgotSent(false);
              setAuthScreen('login');
            }}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Login
          </button>

          <div className="w-11 h-11 rounded-xl hl-pill-accent flex items-center justify-center">
            <KeyRound className="w-5 h-5" />
          </div>

          <div>
            <h1 className="text-xl font-bold text-[var(--hl-text)]">Reset Your Password</h1>
            <p className="text-xs text-[var(--hl-text-secondary)] mt-1">
              Enter your account email and we will send password recovery instructions.
            </p>
          </div>

          {forgotIsUnavailable ? (
            <div
              role="alert"
              className="rounded-xl border border-[var(--hl-warning-border)] bg-[var(--hl-warning-bg)] p-4 space-y-2"
            >
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--hl-warning-fg)]">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                Email Reset Unavailable
              </div>
              <p className="text-xs text-[var(--hl-text-secondary)]">{forgotNotice}</p>
              <button
                type="button"
                onClick={() => {
                  setForgotIsUnavailable(false);
                  setForgotNotice('');
                  setAuthScreen('login');
                }}
                className="mt-2 rounded-lg bg-blue-500 hover:bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white cursor-pointer"
              >
                Return to Login
              </button>
            </div>
          ) : forgotSent ? (
            <div className="rounded-xl hl-pill-success p-4 space-y-2">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <CheckCircle2 className="w-4 h-4" />
                {isLive ? 'Recovery Request Submitted' : 'Recovery Link Generated (Demo)'}
              </div>
              <p className="text-xs text-[var(--hl-text-secondary)]">
                {isLive ? (
                  forgotNotice
                ) : (
                  <>
                    In a live deployment, a signed time-limited reset link is emailed to{' '}
                    <strong className="text-[var(--hl-text)]">{forgotEmail}</strong>.
                  </>
                )}
              </p>
              <button
                type="button"
                onClick={() => {
                  setForgotSent(false);
                  setForgotNotice('');
                  setAuthScreen('login');
                }}
                className="mt-2 rounded-lg bg-blue-500 hover:bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white cursor-pointer"
              >
                Return to Login
              </button>
            </div>
          ) : (
            <form onSubmit={handleForgotSubmit} className="space-y-4">
              <div className="hl-field">
                <label htmlFor="forgot-email" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                  Account Email
                </label>
                <input
                  id="forgot-email"
                  type="email"
                  required
                  value={forgotEmail}
                  onChange={(e) => setForgotEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="hl-input"
                />
                <p className="hl-error-msg">Enter a valid email address.</p>
              </div>
              <button
                type="submit"
                disabled={forgotSubmitting}
                className="w-full hl-btn-primary rounded-lg py-2.5 text-sm font-semibold cursor-pointer flex items-center justify-center gap-2 disabled:opacity-65 disabled:cursor-not-allowed"
              >
                {forgotSubmitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Checking…
                  </>
                ) : (
                  'Send Recovery Link'
                )}
              </button>
            </form>
          )}
        </div>
      </div>
    );
  }

  // --- USER-TYPE SELECTION / ONBOARDING PAGE ---
  if (authScreen === 'role-select') {
    return (
      <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] flex items-center justify-center p-4 sm:p-8 relative overflow-hidden">
        <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-55" />
        <div className="relative z-10 w-full max-w-3xl hl-card p-6 sm:p-8 space-y-6 hl-animate-in">
          <div className="flex items-center justify-between gap-4">
            <BrandLogo tone="adaptive" />
            <button
              type="button"
              onClick={() => setAuthScreen('login')}
              className="text-xs font-medium text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer"
            >
              Back to Login
            </button>
          </div>

          <div>
            <h1 className="text-2xl font-bold text-[var(--hl-text)]">
              Choose Your HarmLock Workspace
            </h1>
            <p className="text-sm text-[var(--hl-text-secondary)] mt-1">
              Select how you plan to use HarmLock today. You can switch experiences anytime in Settings.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-xl border border-blue-500/35 bg-[var(--hl-surface-muted)] p-5 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="w-10 h-10 rounded-lg bg-blue-500/15 border border-blue-500/30 flex items-center justify-center text-blue-400">
                  <Monitor className="w-5 h-5" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-[var(--hl-text)]">
                    Normal User / Public Monitor
                  </h2>
                  <p className="text-xs text-[var(--hl-text-secondary)] mt-1 leading-relaxed">
                    Designed for individuals, researchers, and advocates monitoring public YouTube videos without owning a channel.
                  </p>
                </div>
                <ul className="space-y-1.5 text-xs text-[var(--hl-text-secondary)]">
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                    Search by person, channel, or keyword
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                    Save incidents for daily monitoring
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                    Collect evidence & download PDF reports
                  </li>
                </ul>
              </div>
              <button
                type="button"
                onClick={() => {
                  if (isLive) {
                    pushToast({
                      variant: 'info',
                      title: 'Sign in required',
                      description: 'Please log in or register with your email and password first.',
                    });
                    setAuthScreen('login');
                    return;
                  }
                  void login(pendingGoogleEmail, '', false, 'normal');
                }}
                className="w-full hl-btn-primary rounded-lg py-2.5 text-xs font-semibold cursor-pointer"
              >
                Enter Normal User Dashboard
              </button>
            </div>

            <div className="rounded-xl border border-violet-500/35 bg-[var(--hl-surface-muted)] p-5 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="w-10 h-10 rounded-lg bg-violet-500/15 border border-violet-500/30 flex items-center justify-center text-violet-400">
                  <Youtube className="w-5 h-5 text-red-400" />
                </div>
                <div>
                  <h2 className="text-base font-bold text-[var(--hl-text)]">
                    YouTube Content Creator
                  </h2>
                  <p className="text-xs text-[var(--hl-text-secondary)] mt-1 leading-relaxed">
                    Authorize your own YouTube channel via Google OAuth 2.0 to monitor video comments and perform safeguarded moderation.
                  </p>
                </div>
                <ul className="space-y-1.5 text-xs text-[var(--hl-text-secondary)]">
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                    Secure Google OAuth 2.0 channel linking
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                    Filter comments by Severe, Moderate, Low & Neither
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                    Review & confirm supported moderation actions
                  </li>
                </ul>
              </div>
              <button
                type="button"
                onClick={() => {
                  setAuthScreen('connect-youtube');
                }}
                className="w-full rounded-lg border border-[var(--hl-violet-border)] bg-[var(--hl-violet-bg)] hover:opacity-90 py-2.5 text-xs font-semibold text-[var(--hl-violet-fg)] cursor-pointer transition-colors"
              >
                Connect YouTube Channel
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // --- CONNECT YOUTUBE CHANNEL & CONNECTION STATUS PAGES ---
  return (
    <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] p-4 sm:p-8 relative overflow-hidden">
      <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-50" />
      <div className="relative z-10 max-w-5xl mx-auto space-y-5 hl-animate-in">
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => setAuthScreen('login')}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Login
          </button>
          <BrandLogo compact />
        </div>

        <YouTubeOAuthWorkspace
          embeddedInAuth
          onEnterCreatorDashboard={(accountEmail) => {
            if (isLive) {
              pushToast({
                variant: 'info',
                title: 'Sign in required',
                description:
                  'Please sign in or register as a YouTube Creator account to enter the dashboard.',
              });
              setAuthScreen('login');
              return;
            }
            void login(accountEmail || pendingGoogleEmail, '', false, 'creator');
          }}
          onSkipAsNormalUser={() => {
            if (isLive) {
              pushToast({
                variant: 'info',
                title: 'Sign in required',
                description: 'Please sign in or register to enter the dashboard.',
              });
              setAuthScreen('login');
              return;
            }
            void login(pendingGoogleEmail, '', false, 'normal');
          }}
        />
      </div>
    </div>
  );
};
