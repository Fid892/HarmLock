import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Circle,
  Eye,
  EyeOff,
  FileText,
  Info,
  KeyRound,
  Loader2,
  Lock,
  Mail,
  Monitor,
  ShieldAlert,
  ShieldCheck,
  User,
  UserCheck,
  Youtube,
} from 'lucide-react';
import { BrandLogo } from '../../components/BrandLogo';
import { CyberBackground } from '../../components/graphics/CyberBackground';
import { SecurityAssurancePill } from '../../components/ui/Primitives';
import { YouTubeOAuthWorkspace } from '../../components/youtube-oauth/YouTubeOAuthWorkspace';
import { useHarmLock } from '../../context/HarmLockContext';
import { isLiveBackendConfigured } from '../../services/apiClient';
import {
  checkBackendHealth,
  getPasswordRuleChecks,
  isValidEmail,
  requestPasswordResetWithApi,
  validateLoginForm,
  validateRegisterForm,
  type AuthUserResponse,
  type BackendHealthStatus,
  type LoginFieldErrors,
  type RegisterFieldErrors,
} from '../../services/authService';
import type { UserRole } from '../../types/harmlock';

interface StatusNotice {
  kind: 'backend-missing' | 'error' | 'info';
  title: string;
  message: string;
}

const FieldError: React.FC<{ id: string; message?: string }> = ({ id, message }) => {
  if (!message) return null;
  return (
    <p
      id={id}
      role="alert"
      className="mt-1.5 flex items-start gap-1.5 text-xs font-medium text-[var(--hl-severe-fg)]"
    >
      <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" aria-hidden="true" />
      <span>{message}</span>
    </p>
  );
};

const AuthStatusBanner: React.FC<{ notice: StatusNotice | null }> = ({ notice }) => {
  if (!notice) return null;

  const isError = notice.kind === 'error';
  const style = isError
    ? 'border-[var(--hl-severe-border)] bg-[var(--hl-severe-bg)] text-[var(--hl-severe-fg)]'
    : notice.kind === 'backend-missing'
      ? 'border-[var(--hl-warning-border)] bg-[var(--hl-warning-bg)] text-[var(--hl-warning-fg)]'
      : 'border-[var(--hl-accent-border)] bg-[var(--hl-accent-bg)] text-[var(--hl-accent-fg)]';

  return (
    <div
      role={isError ? 'alert' : 'status'}
      className={`rounded-xl border px-3.5 py-3 text-xs leading-relaxed ${style}`}
    >
      <div className="flex items-start gap-2.5">
        {isError ? (
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        ) : (
          <Info className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
        )}
        <div className="space-y-1">
          <p className="font-semibold">{notice.title}</p>
          <p className="text-[var(--hl-text-secondary)]">{notice.message}</p>
        </div>
      </div>
    </div>
  );
};

const BackendStatusBadge: React.FC<{ health: BackendHealthStatus | null }> = ({ health }) => {
  if (!health) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hl-border-strong)] bg-[var(--hl-surface-muted)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--hl-text-muted)] whitespace-nowrap">
        <span className="w-1.5 h-1.5 rounded-full bg-[var(--hl-text-muted)] animate-pulse" aria-hidden="true" />
        Checking API...
      </span>
    );
  }

  if (health.state === 'connected') {
    const dbLabel =
      health.database === 'postgresql'
        ? 'PostgreSQL'
        : health.database === 'sqlite'
          ? 'SQLite'
          : '';
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hl-success-border)] bg-[var(--hl-success-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--hl-success-fg)] whitespace-nowrap">
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" aria-hidden="true" />
        {dbLabel ? `Backend Connected (${dbLabel})` : 'Backend Connected'}
      </span>
    );
  }

  if (health.state === 'offline') {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hl-danger-border)] bg-[var(--hl-danger-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--hl-danger-fg)] whitespace-nowrap">
        <span className="w-1.5 h-1.5 rounded-full bg-red-500" aria-hidden="true" />
        Backend Offline
      </span>
    );
  }

  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--hl-warning-border)] bg-[var(--hl-warning-bg)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--hl-warning-fg)] whitespace-nowrap">
      <span className="w-1.5 h-1.5 rounded-full bg-amber-500" aria-hidden="true" />
      Demo Mode
    </span>
  );
};

export const AuthExperience: React.FC = () => {
  const {
    authScreen,
    setAuthScreen,
    login,
    register,
    completePendingRegistration,
    enterDemoMode,
    sessionNotice,
    clearSessionNotice,
  } = useHarmLock();

  const liveBackendEnabled = isLiveBackendConfigured();
  const [backendHealth, setBackendHealth] = useState<BackendHealthStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    checkBackendHealth().then((status) => {
      if (!cancelled) setBackendHealth(status);
    });
    return () => {
      cancelled = true;
    };
  }, [authScreen]);

  // Login form state (starts empty — never pre-fill hardcoded credentials)
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [showLoginPwd, setShowLoginPwd] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [loginErrors, setLoginErrors] = useState<LoginFieldErrors>({});
  const [loginSubmitting, setLoginSubmitting] = useState(false);
  const [loginNotice, setLoginNotice] = useState<StatusNotice | null>(null);

  // Register form state
  const [regName, setRegName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regConfirmPassword, setRegConfirmPassword] = useState('');
  const [showRegPwd, setShowRegPwd] = useState(false);
  const [showRegConfirmPwd, setShowRegConfirmPwd] = useState(false);
  const [regRole, setRegRole] = useState<UserRole>('normal');
  const [regErrors, setRegErrors] = useState<RegisterFieldErrors>({});
  const [regSubmitting, setRegSubmitting] = useState(false);
  const [regNotice, setRegNotice] = useState<StatusNotice | null>(null);

  // Forgot password state
  const [forgotEmail, setForgotEmail] = useState('');
  const [forgotError, setForgotError] = useState('');
  const [forgotSubmitting, setForgotSubmitting] = useState(false);
  const [forgotNotice, setForgotNotice] = useState<StatusNotice | null>(null);

  // Verified backend user held during optional creator YouTube onboarding after registration.
  const [pendingBackendUser, setPendingBackendUser] = useState<AuthUserResponse | null>(null);
  const [demoPreviewEmail, setDemoPreviewEmail] = useState('demo.user@harmlock.local');

  // Block demo-only / unauthenticated onboarding screens when live backend is enabled.
  useEffect(() => {
    if (authScreen === 'role-select' && liveBackendEnabled) {
      setAuthScreen('login');
      return;
    }
    if (authScreen === 'connect-youtube' && liveBackendEnabled && !pendingBackendUser) {
      setAuthScreen('login');
    }
  }, [authScreen, liveBackendEnabled, pendingBackendUser, setAuthScreen]);

  // Clear inline notices when switching between auth screens.
  useEffect(() => {
    setLoginNotice(null);
    setRegNotice(null);
    setForgotNotice(null);
    setLoginErrors({});
    setRegErrors({});
    setForgotError('');
    setShowLoginPwd(false);
    setShowRegPwd(false);
    setShowRegConfirmPwd(false);
    window.scrollTo({ top: 0 });
  }, [authScreen]);

  const handleLoginSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (loginSubmitting) return;
    setLoginNotice(null);
    clearSessionNotice();

    const errors = validateLoginForm(loginEmail, loginPassword);
    setLoginErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }

    setLoginSubmitting(true);
    try {
      const result = await login({
        email: loginEmail,
        password: loginPassword,
        rememberMe,
      });

      if (result.ok && result.data) {
        setPendingBackendUser(null);
        return;
      }

      if (result.networkError) {
        setBackendHealth({ state: 'offline' });
      }

      if (result.mode === 'unconfigured') {
        setLoginNotice({
          kind: 'backend-missing',
          title: 'Backend Not Configured',
          message:
            result.error ||
            'No authentication API is configured, so HarmLock did not sign you in.',
        });
        return;
      }

      setLoginNotice({
        kind: 'error',
        title: result.networkError ? 'Backend Server Unreachable' : 'Sign In Failed',
        message: result.error || 'Invalid email or password. Please try again.',
      });
    } finally {
      setLoginSubmitting(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (regSubmitting) return;
    setRegNotice(null);
    clearSessionNotice();

    const errors = validateRegisterForm({
      fullName: regName,
      email: regEmail,
      password: regPassword,
      confirmPassword: regConfirmPassword,
    });
    setRegErrors(errors);
    if (Object.keys(errors).length > 0) {
      return;
    }

    setRegSubmitting(true);
    try {
      const result = await register(
        {
          fullName: regName,
          email: regEmail,
          password: regPassword,
          role: regRole,
        },
        { deferNavigation: regRole === 'creator' }
      );

      if (result.ok && result.data) {
        if (regRole === 'creator') {
          setPendingBackendUser(result.data);
          setAuthScreen('connect-youtube');
          return;
        }
        setPendingBackendUser(null);
        return;
      }

      if (result.networkError) {
        setBackendHealth({ state: 'offline' });
      }

      if (result.mode === 'unconfigured') {
        setRegNotice({
          kind: 'backend-missing',
          title: 'Backend Not Configured',
          message:
            result.error ||
            'No registration API is configured, so your account was not created.',
        });
        return;
      }

      setRegNotice({
        kind: 'error',
        title: result.networkError
          ? 'Backend Server Unreachable'
          : result.status === 409
            ? 'Email Already Registered'
            : 'Could Not Create Account',
        message: result.error || 'Please review your details and try again.',
      });
    } finally {
      setRegSubmitting(false);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (forgotSubmitting) return;
    setForgotNotice(null);

    const trimmed = forgotEmail.trim();
    if (!trimmed) {
      setForgotError('Please enter your account email address.');
      return;
    }
    if (!isValidEmail(trimmed)) {
      setForgotError('Please enter a valid email address (for example, name@example.com).');
      return;
    }
    setForgotError('');

    setForgotSubmitting(true);
    try {
      const result = await requestPasswordResetWithApi(trimmed);
      if (result.ok) {
        setForgotNotice({
          kind: 'info',
          title: 'Recovery Request Sent',
          message:
            result.data?.message ||
            'If an account matches that email, password recovery instructions have been sent.',
        });
        return;
      }

      if (result.networkError) {
        setBackendHealth({ state: 'offline' });
      }

      setForgotNotice({
        kind: result.mode === 'unconfigured' || result.status === 501 ? 'backend-missing' : 'error',
        title:
          result.mode === 'unconfigured'
            ? 'Backend Not Configured'
            : result.status === 501
              ? 'Email Delivery Not Configured'
              : result.networkError
                ? 'Backend Server Unreachable'
                : 'Recovery Request Failed',
        message:
          result.error ||
          'Unable to process password recovery right now. No reset email was sent.',
      });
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
                  AI Comment Screening &amp; Evidence Vault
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
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="inline-flex items-center gap-2 rounded-lg border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] px-3 py-1.5 text-xs font-semibold text-[var(--hl-text)]">
                <ShieldCheck className="w-4 h-4 text-[var(--hl-accent-fg)]" />
                HarmLock Access Portal
              </span>
              <BackendStatusBadge health={backendHealth} />
            </div>

            <div>
              <h2 className="text-2xl sm:text-3xl font-bold text-[var(--hl-text)] tracking-tight">
                Welcome Back!
              </h2>
              <p className="text-sm text-[var(--hl-text-secondary)] mt-1">
                Login with your registered email and password. Normal users do not need a YouTube channel.
              </p>
            </div>

            <form onSubmit={handleLoginSubmit} noValidate className="space-y-4">
              <div>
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
                    autoComplete="email"
                    disabled={loginSubmitting}
                    value={loginEmail}
                    onChange={(e) => {
                      setLoginEmail(e.target.value);
                      if (loginErrors.email) {
                        setLoginErrors((prev) => ({ ...prev, email: undefined }));
                      }
                      if (loginNotice) setLoginNotice(null);
                    }}
                    placeholder="you@example.com"
                    aria-invalid={Boolean(loginErrors.email)}
                    aria-describedby={loginErrors.email ? 'login-email-error' : undefined}
                    className="hl-input pl-9"
                  />
                </div>
                <FieldError id="login-email-error" message={loginErrors.email} />
              </div>

              <div>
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
                    autoComplete="current-password"
                    disabled={loginSubmitting}
                    value={loginPassword}
                    onChange={(e) => {
                      setLoginPassword(e.target.value);
                      if (loginErrors.password) {
                        setLoginErrors((prev) => ({ ...prev, password: undefined }));
                      }
                      if (loginNotice) setLoginNotice(null);
                    }}
                    placeholder="Enter your password"
                    aria-invalid={Boolean(loginErrors.password)}
                    aria-describedby={loginErrors.password ? 'login-password-error' : undefined}
                    className="hl-input pl-9 pr-10"
                  />
                  <button
                    type="button"
                    disabled={loginSubmitting}
                    onClick={() => setShowLoginPwd((v) => !v)}
                    aria-label={showLoginPwd ? 'Hide password' : 'Show password'}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[var(--hl-text-muted)] hover:text-[var(--hl-text)] cursor-pointer"
                  >
                    {showLoginPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
                <FieldError id="login-password-error" message={loginErrors.password} />
              </div>

              <div className="flex items-center justify-between gap-2 text-xs">
                <label className="inline-flex items-center gap-2 text-[var(--hl-text-secondary)] cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    disabled={loginSubmitting}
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

              <AuthStatusBanner
                notice={
                  loginNotice ||
                  (sessionNotice
                    ? {
                        kind: sessionNotice.kind === 'expired' ? 'info' : 'error',
                        title: sessionNotice.title,
                        message: sessionNotice.message,
                      }
                    : null)
                }
              />

              <button
                type="submit"
                disabled={loginSubmitting}
                className="w-full hl-btn-primary rounded-lg py-2.5 px-4 text-sm font-semibold cursor-pointer flex items-center justify-center gap-2 disabled:opacity-60"
              >
                {loginSubmitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                    Signing in...
                  </>
                ) : (
                  <>
                    Login
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>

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

            {/* Demo Mode & unauthenticated channel preview are ONLY shown when live backend is disabled */}
            {!liveBackendEnabled && (
              <>
                <div className="relative flex items-center py-1">
                  <div className="flex-1 border-t border-[var(--hl-border)]" />
                  <span className="px-3 text-xs text-[var(--hl-text-muted)] uppercase">or</span>
                  <div className="flex-1 border-t border-[var(--hl-border)]" />
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setDemoPreviewEmail(loginEmail || 'demo.user@harmlock.local');
                    setAuthScreen('role-select');
                  }}
                  className="w-full rounded-lg border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] hover:bg-[var(--hl-surface-hover)] py-2.5 px-4 text-sm font-medium text-[var(--hl-text)] cursor-pointer flex items-center justify-center gap-2.5 transition-colors"
                >
                  Explore Demo Workspace (Offline Preview)
                </button>
              </>
            )}
          </div>
        </section>
      </div>
    );
  }

  // --- REGISTRATION PAGE ---
  if (authScreen === 'register') {
    const passwordChecks = getPasswordRuleChecks(regPassword);
    const passedCount = passwordChecks.filter((rule) => rule.passed).length;
    const strengthPercent = (passedCount / passwordChecks.length) * 100;
    const strengthColor =
      passedCount <= 1
        ? 'bg-[var(--hl-severe-solid)]'
        : passedCount <= 3
          ? 'bg-[var(--hl-moderate-solid)]'
          : 'bg-[var(--hl-neither-solid)]';

    return (
      <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] flex items-center justify-center p-4 sm:p-8 relative overflow-hidden">
        <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-55" />
        <div className="relative z-10 w-full max-w-lg hl-card p-6 sm:p-8 space-y-5 hl-animate-in">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setAuthScreen('login')}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Login
            </button>
            <div className="flex items-center gap-2">
              <BackendStatusBadge health={backendHealth} />
              <BrandLogo compact />
            </div>
          </div>

          <div>
            <h1 className="text-2xl font-bold text-[var(--hl-text)]">Create HarmLock Account</h1>
            <p className="text-xs text-[var(--hl-text-secondary)] mt-1">
              Choose whether you are monitoring public YouTube content or protecting your own YouTube channel.
            </p>
          </div>

          <form onSubmit={handleRegisterSubmit} noValidate className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setRegRole('normal')}
                className={`text-left rounded-xl border p-3.5 transition-colors cursor-pointer ${
                  regRole === 'normal'
                    ? 'border-[var(--hl-accent-border)] bg-[var(--hl-accent-bg)]'
                    : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <UserCheck className="w-4 h-4 text-[var(--hl-accent-fg)]" />
                  {regRole === 'normal' && <CheckCircle2 className="w-4 h-4 text-[var(--hl-accent-fg)]" />}
                </div>
                <div className="mt-2 text-xs font-semibold text-[var(--hl-text)]">Normal User</div>
                <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                  Search public videos, collect evidence &amp; generate reports.
                </div>
              </button>

              <button
                type="button"
                onClick={() => setRegRole('creator')}
                className={`text-left rounded-xl border p-3.5 transition-colors cursor-pointer ${
                  regRole === 'creator'
                    ? 'border-[var(--hl-violet-border)] bg-[var(--hl-violet-bg)]'
                    : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] hover:border-[var(--hl-border-strong)]'
                }`}
              >
                <div className="flex items-center justify-between">
                  <Youtube className="w-4 h-4 text-red-500" />
                  {regRole === 'creator' && <CheckCircle2 className="w-4 h-4 text-[var(--hl-violet-fg)]" />}
                </div>
                <div className="mt-2 text-xs font-semibold text-[var(--hl-text)]">
                  YouTube Creator
                </div>
                <div className="text-[11px] text-[var(--hl-text-secondary)] mt-0.5">
                  Connect your channel via OAuth to monitor &amp; moderate comments.
                </div>
              </button>
            </div>

            <div>
              <label htmlFor="reg-name" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Full Name
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="reg-name"
                  type="text"
                  autoComplete="name"
                  disabled={regSubmitting}
                  value={regName}
                  onChange={(e) => {
                    setRegName(e.target.value);
                    if (regErrors.fullName) setRegErrors((prev) => ({ ...prev, fullName: undefined }));
                    if (regNotice) setRegNotice(null);
                  }}
                  placeholder="e.g., Nadia Karim"
                  aria-invalid={Boolean(regErrors.fullName)}
                  aria-describedby={regErrors.fullName ? 'reg-name-error' : undefined}
                  className="hl-input pl-9"
                />
              </div>
              <FieldError id="reg-name-error" message={regErrors.fullName} />
            </div>

            <div>
              <label htmlFor="reg-email" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Email Address
              </label>
              <div className="relative">
                <Mail className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="reg-email"
                  type="email"
                  autoComplete="email"
                  disabled={regSubmitting}
                  value={regEmail}
                  onChange={(e) => {
                    setRegEmail(e.target.value);
                    if (regErrors.email) setRegErrors((prev) => ({ ...prev, email: undefined }));
                    if (regNotice) setRegNotice(null);
                  }}
                  placeholder="name@domain.com"
                  aria-invalid={Boolean(regErrors.email)}
                  aria-describedby={regErrors.email ? 'reg-email-error' : undefined}
                  className="hl-input pl-9"
                />
              </div>
              <FieldError id="reg-email-error" message={regErrors.email} />
            </div>

            <div className="space-y-2">
              <label htmlFor="reg-password" className="block text-xs font-semibold text-[var(--hl-text-secondary)]">
                Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="reg-password"
                  type={showRegPwd ? 'text' : 'password'}
                  autoComplete="new-password"
                  disabled={regSubmitting}
                  aria-invalid={Boolean(regErrors.password)}
                  aria-describedby={regErrors.password ? 'reg-pwd-error reg-pwd-rules' : 'reg-pwd-rules'}
                  value={regPassword}
                  onChange={(e) => {
                    const value = e.target.value;
                    setRegPassword(value);
                    setRegErrors((prev) => ({
                      ...prev,
                      password: undefined,
                      confirmPassword:
                        regConfirmPassword && value === regConfirmPassword ? undefined : prev.confirmPassword,
                    }));
                    if (regNotice) setRegNotice(null);
                  }}
                  placeholder="Create a strong password"
                  className="hl-input pl-9 pr-10"
                />
                <button
                  type="button"
                  disabled={regSubmitting}
                  onClick={() => setShowRegPwd((v) => !v)}
                  aria-label={showRegPwd ? 'Hide password' : 'Show password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[var(--hl-text-muted)] hover:text-[var(--hl-text)] cursor-pointer"
                >
                  {showRegPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              <FieldError id="reg-pwd-error" message={regErrors.password} />

              <div id="reg-pwd-rules" className="space-y-1.5 pt-0.5">
                {regPassword.length > 0 && (
                  <div className="h-1.5 w-full rounded-full bg-[var(--hl-surface-hover)] overflow-hidden" aria-hidden="true">
                    <div
                      className={`h-full transition-all duration-200 ${strengthColor}`}
                      style={{ width: `${strengthPercent}%` }}
                    />
                  </div>
                )}
                <ul className="grid grid-cols-1 sm:grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                  {passwordChecks.map((rule) => (
                    <li
                      key={rule.id}
                      className={`flex items-center gap-1.5 ${
                        rule.passed ? 'text-[var(--hl-success-fg)]' : 'text-[var(--hl-text-muted)]'
                      }`}
                    >
                      {rule.passed ? (
                        <CheckCircle2 className="w-3 h-3 shrink-0" aria-hidden="true" />
                      ) : (
                        <Circle className="w-3 h-3 shrink-0" aria-hidden="true" />
                      )}
                      <span>{rule.label}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <div>
              <label htmlFor="reg-confirm" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Confirm Password
              </label>
              <div className="relative">
                <Lock className="w-4 h-4 text-[var(--hl-text-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="reg-confirm"
                  type={showRegConfirmPwd ? 'text' : 'password'}
                  autoComplete="new-password"
                  disabled={regSubmitting}
                  value={regConfirmPassword}
                  onChange={(e) => {
                    setRegConfirmPassword(e.target.value);
                    if (regErrors.confirmPassword) {
                      setRegErrors((prev) => ({ ...prev, confirmPassword: undefined }));
                    }
                    if (regNotice) setRegNotice(null);
                  }}
                  placeholder="Re-enter password"
                  aria-invalid={Boolean(regErrors.confirmPassword)}
                  aria-describedby={regErrors.confirmPassword ? 'reg-confirm-error' : undefined}
                  className="hl-input pl-9 pr-10"
                />
                <button
                  type="button"
                  disabled={regSubmitting}
                  onClick={() => setShowRegConfirmPwd((v) => !v)}
                  aria-label={showRegConfirmPwd ? 'Hide confirm password' : 'Show confirm password'}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-[var(--hl-text-muted)] hover:text-[var(--hl-text)] cursor-pointer"
                >
                  {showRegConfirmPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              <FieldError id="reg-confirm-error" message={regErrors.confirmPassword} />
            </div>

            <AuthStatusBanner notice={regNotice} />

            <button
              type="submit"
              disabled={regSubmitting}
              className="w-full hl-btn-primary rounded-lg py-2.5 text-sm font-semibold cursor-pointer flex items-center justify-center gap-2 disabled:opacity-60"
            >
              {regSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  Creating account...
                </>
              ) : regRole === 'creator' ? (
                'Create Account & Connect Channel'
              ) : (
                'Create Account'
              )}
            </button>
          </form>

          <p className="text-center text-xs text-[var(--hl-text-secondary)]">
            Already have an account?{' '}
            <button
              type="button"
              onClick={() => setAuthScreen('login')}
              className="font-semibold text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              Login
            </button>
          </p>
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
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <button
              type="button"
              onClick={() => setAuthScreen('login')}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              Back to Login
            </button>
            <BackendStatusBadge health={backendHealth} />
          </div>

          <div className="w-11 h-11 rounded-xl hl-pill-accent flex items-center justify-center">
            <KeyRound className="w-5 h-5" />
          </div>

          <div>
            <h1 className="text-xl font-bold text-[var(--hl-text)]">Reset Your Password</h1>
            <p className="text-xs text-[var(--hl-text-secondary)] mt-1">
              Enter your account email and we will send password recovery instructions.
            </p>
          </div>

          <form onSubmit={handleForgotSubmit} noValidate className="space-y-4">
            <div>
              <label htmlFor="forgot-email" className="block text-xs font-semibold text-[var(--hl-text-secondary)] mb-1">
                Account Email
              </label>
              <input
                id="forgot-email"
                type="email"
                autoComplete="email"
                disabled={forgotSubmitting}
                value={forgotEmail}
                onChange={(e) => {
                  setForgotEmail(e.target.value);
                  if (forgotError) setForgotError('');
                  if (forgotNotice) setForgotNotice(null);
                }}
                placeholder="you@example.com"
                aria-invalid={Boolean(forgotError)}
                aria-describedby={forgotError ? 'forgot-email-error' : undefined}
                className="hl-input"
              />
              <FieldError id="forgot-email-error" message={forgotError} />
            </div>

            <AuthStatusBanner notice={forgotNotice} />

            <button
              type="submit"
              disabled={forgotSubmitting}
              className="w-full hl-btn-primary rounded-lg py-2.5 text-sm font-semibold cursor-pointer flex items-center justify-center gap-2 disabled:opacity-60"
            >
              {forgotSubmitting ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                  Sending request...
                </>
              ) : (
                'Send Recovery Link'
              )}
            </button>
          </form>
        </div>
      </div>
    );
  }

  // --- DEMO WORKSPACE ROLE SELECTION (Only available when live backend is disabled) ---
  if (authScreen === 'role-select' && !liveBackendEnabled) {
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

          <div className="rounded-xl border border-[var(--hl-warning-border)] bg-[var(--hl-warning-bg)] px-3.5 py-2.5 text-xs text-[var(--hl-text-secondary)]">
            <strong className="text-[var(--hl-warning-fg)] font-semibold">Demo Mode:</strong>{' '}
            Live backend configuration is disabled. This opens the interactive prototype workspace with sample data.
          </div>

          <div>
            <h1 className="text-2xl font-bold text-[var(--hl-text)]">
              Choose Your HarmLock Demo Workspace
            </h1>
            <p className="text-sm text-[var(--hl-text-secondary)] mt-1">
              Select how you plan to explore HarmLock today. You can switch experiences anytime in Settings.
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
                    Collect evidence &amp; download PDF reports
                  </li>
                </ul>
              </div>
              <button
                type="button"
                onClick={() => enterDemoMode('normal', demoPreviewEmail)}
                className="w-full hl-btn-primary rounded-lg py-2.5 text-xs font-semibold cursor-pointer"
              >
                Enter Normal User Demo Dashboard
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
                    Simulated Google OAuth 2.0 channel linking
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                    Filter comments by Severe, Moderate, Low &amp; Neither
                  </li>
                  <li className="flex items-center gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-violet-400 shrink-0" />
                    Review &amp; confirm supported moderation actions
                  </li>
                </ul>
              </div>
              <button
                type="button"
                onClick={() => setAuthScreen('connect-youtube')}
                className="w-full rounded-lg border border-[var(--hl-violet-border)] bg-[var(--hl-violet-bg)] hover:opacity-90 py-2.5 text-xs font-semibold text-[var(--hl-violet-fg)] cursor-pointer transition-colors"
              >
                Connect YouTube Channel (Demo)
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // --- POST-SIGNUP YOUTUBE CHANNEL LINKING (Verified backend creators OR offline demo mode) ---
  if (liveBackendEnabled && !pendingBackendUser) {
    return null;
  }

  return (
    <div className="min-h-dvh bg-[var(--hl-bg)] text-[var(--hl-text)] p-4 sm:p-8 relative overflow-hidden">
      <CyberBackground variant="auth" className="absolute inset-0 w-full h-full opacity-50" />
      <div className="relative z-10 max-w-5xl mx-auto space-y-5 hl-animate-in">
        <div className="flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={() => {
              if (pendingBackendUser) {
                const user = pendingBackendUser;
                setPendingBackendUser(null);
                completePendingRegistration(user);
                return;
              }
              setAuthScreen('login');
            }}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--hl-accent-fg)] hover:underline cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            {pendingBackendUser ? 'Skip & Go to Dashboard' : 'Back to Login'}
          </button>
          <BrandLogo compact />
        </div>

        <YouTubeOAuthWorkspace
          embeddedInAuth
          onEnterCreatorDashboard={(accountEmail) => {
            if (pendingBackendUser) {
              const user = pendingBackendUser;
              setPendingBackendUser(null);
              completePendingRegistration(user);
              return;
            }
            if (!liveBackendEnabled) {
              enterDemoMode('creator', accountEmail || demoPreviewEmail);
            }
          }}
          onSkipAsNormalUser={() => {
            if (pendingBackendUser) {
              const user = pendingBackendUser;
              setPendingBackendUser(null);
              completePendingRegistration(user);
              return;
            }
            if (!liveBackendEnabled) {
              enterDemoMode('normal', demoPreviewEmail);
            }
          }}
        />
      </div>
    </div>
  );
};
