import { apiRequest, isLiveBackendConfigured } from './apiClient';
import type { UserProfile, UserRole } from '../types/harmlock';

export interface LoginPayload {
  email: string;
  password: string;
  rememberMe: boolean;
}

export interface RegisterPayload {
  fullName: string;
  email: string;
  password: string;
  role: UserRole;
}

export interface AuthUserResponse {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  roleTitle?: string;
  organization?: string;
  avatarInitials?: string;
  created_at: string;
}

interface BackendAuthEnvelope {
  user: AuthUserResponse;
  message: string;
}

interface BackendHealthResponse {
  status: string;
  auth?: string;
  database?: string;
  email_delivery_configured?: boolean;
}

interface BackendForgotPasswordResponse {
  email_configured?: boolean;
  message?: string;
}

export interface AuthActionResult<T = undefined> {
  ok: boolean;
  mode: 'live' | 'unconfigured';
  status?: number;
  networkError?: boolean;
  data?: T;
  error?: string;
}

export interface BackendHealthStatus {
  state: 'connected' | 'offline' | 'unconfigured';
  database?: string;
  emailDeliveryConfigured?: boolean;
}

export interface LoginFieldErrors {
  email?: string;
  password?: string;
}

export interface RegisterFieldErrors {
  fullName?: string;
  email?: string;
  password?: string;
  confirmPassword?: string;
}

export interface PasswordRuleCheck {
  id: string;
  label: string;
  passed: boolean;
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function mapBackendRole(role?: string | null): UserRole {
  return role === 'creator' ? 'creator' : 'normal';
}

export function mapBackendUserToProfile(user: AuthUserResponse): UserProfile {
  const role = mapBackendRole(user.role);
  const cleanEmail = user.email.trim();
  const cleanName =
    user.name?.trim() ||
    cleanEmail
      .split('@')[0]
      .replace(/[._]/g, ' ')
      .replace(/\b\w/g, (c) => c.toUpperCase());
  const initials =
    user.avatarInitials?.trim() ||
    cleanName
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0].toUpperCase())
      .join('') ||
    'HL';

  return {
    name: cleanName,
    email: cleanEmail,
    roleTitle:
      user.roleTitle?.trim() ||
      (role === 'creator' ? 'YouTube Content Creator' : 'Normal User'),
    organization: user.organization?.trim() || 'HarmLock Account',
    avatarInitials: initials,
  };
}

export function isValidEmail(email: string): boolean {
  return EMAIL_PATTERN.test(email.trim());
}

export function getPasswordRuleChecks(password: string): PasswordRuleCheck[] {
  return [
    { id: 'length', label: 'At least 8 characters', passed: password.length >= 8 },
    { id: 'upper', label: 'One uppercase letter (A-Z)', passed: /[A-Z]/.test(password) },
    { id: 'lower', label: 'One lowercase letter (a-z)', passed: /[a-z]/.test(password) },
    { id: 'number', label: 'One number (0-9)', passed: /\d/.test(password) },
  ];
}

export function validateLoginForm(email: string, password: string): LoginFieldErrors {
  const errors: LoginFieldErrors = {};
  const trimmedEmail = email.trim();

  if (!trimmedEmail) {
    errors.email = 'Please enter your email address.';
  } else if (!isValidEmail(trimmedEmail)) {
    errors.email = 'Please enter a valid email address (for example, name@example.com).';
  }

  if (!password) {
    errors.password = 'Please enter your password.';
  }

  return errors;
}

export function validateRegisterForm(input: {
  fullName: string;
  email: string;
  password: string;
  confirmPassword: string;
}): RegisterFieldErrors {
  const errors: RegisterFieldErrors = {};
  const trimmedName = input.fullName.trim();
  const trimmedEmail = input.email.trim();

  if (!trimmedName) {
    errors.fullName = 'Please enter your full name.';
  } else if (trimmedName.length < 2) {
    errors.fullName = 'Full name must be at least 2 characters long.';
  }

  if (!trimmedEmail) {
    errors.email = 'Please enter your email address.';
  } else if (!isValidEmail(trimmedEmail)) {
    errors.email = 'Please enter a valid email address (for example, name@example.com).';
  }

  const failedRule = getPasswordRuleChecks(input.password).find((rule) => !rule.passed);
  if (!input.password) {
    errors.password = 'Please create a password.';
  } else if (failedRule) {
    errors.password =
      'Password must be at least 8 characters and include uppercase, lowercase, and a number.';
  }

  if (!input.confirmPassword) {
    errors.confirmPassword = 'Please confirm your password.';
  } else if (input.password !== input.confirmPassword) {
    errors.confirmPassword = 'Passwords do not match. Please re-enter the same password.';
  }

  return errors;
}

export async function checkBackendHealth(): Promise<BackendHealthStatus> {
  if (!isLiveBackendConfigured()) {
    return { state: 'unconfigured' };
  }

  const res = await apiRequest<BackendHealthResponse>('/health', { method: 'GET' });
  if (!res.ok || res.data?.status !== 'ok') {
    return { state: 'offline' };
  }

  return {
    state: 'connected',
    database: res.data.database,
    emailDeliveryConfigured: Boolean(res.data.email_delivery_configured),
  };
}

export async function getCurrentUserWithApi(): Promise<AuthActionResult<AuthUserResponse>> {
  if (!isLiveBackendConfigured()) {
    return { ok: false, mode: 'unconfigured' };
  }

  const res = await apiRequest<BackendAuthEnvelope>('/api/auth/me', {
    method: 'GET',
  });

  if (!res.ok || !res.data?.user) {
    return {
      ok: false,
      mode: 'live',
      status: res.status,
      networkError: res.networkError,
      error: res.error,
    };
  }

  return { ok: true, mode: 'live', status: res.status, data: res.data.user };
}

export async function loginWithApi(
  payload: LoginPayload
): Promise<AuthActionResult<AuthUserResponse>> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      mode: 'unconfigured',
      error:
        'Authentication backend is not configured. Set VITE_API_BASE_URL and VITE_ENABLE_LIVE_BACKEND=true in .env.local.',
    };
  }

  const res = await apiRequest<BackendAuthEnvelope>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({
      email: payload.email.trim().toLowerCase(),
      password: payload.password,
      remember_me: payload.rememberMe,
    }),
  });

  if (!res.ok || !res.data?.user) {
    return {
      ok: false,
      mode: 'live',
      status: res.status,
      networkError: res.networkError,
      error: res.error || 'Unable to sign in. Please check your email and password.',
    };
  }

  return { ok: true, mode: 'live', status: res.status, data: res.data.user };
}

export async function registerWithApi(
  payload: RegisterPayload
): Promise<AuthActionResult<AuthUserResponse>> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      mode: 'unconfigured',
      error:
        'Registration backend is not configured. Set VITE_API_BASE_URL and VITE_ENABLE_LIVE_BACKEND=true in .env.local.',
    };
  }

  const res = await apiRequest<BackendAuthEnvelope>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({
      full_name: payload.fullName.trim(),
      email: payload.email.trim().toLowerCase(),
      password: payload.password,
      role: payload.role,
    }),
  });

  if (!res.ok || !res.data?.user) {
    return {
      ok: false,
      mode: 'live',
      status: res.status,
      networkError: res.networkError,
      error: res.error || 'Unable to create account. Please try again.',
    };
  }

  return { ok: true, mode: 'live', status: res.status, data: res.data.user };
}

export async function logoutWithApi(): Promise<AuthActionResult<{ message: string }>> {
  if (!isLiveBackendConfigured()) {
    return { ok: false, mode: 'unconfigured' };
  }

  const res = await apiRequest<{ message: string }>('/api/auth/logout', {
    method: 'POST',
  });

  return {
    ok: res.ok,
    mode: 'live',
    status: res.status,
    networkError: res.networkError,
    data: res.data,
    error: res.error,
  };
}

export async function requestPasswordResetWithApi(
  email: string
): Promise<AuthActionResult<{ emailConfigured: boolean; message: string }>> {
  if (!isLiveBackendConfigured()) {
    return {
      ok: false,
      mode: 'unconfigured',
      error:
        'Password recovery backend is not configured. No reset email was sent.',
    };
  }

  const res = await apiRequest<BackendForgotPasswordResponse>('/api/auth/forgot-password', {
    method: 'POST',
    body: JSON.stringify({
      email: email.trim().toLowerCase(),
    }),
  });

  if (!res.ok) {
    return {
      ok: false,
      mode: 'live',
      status: res.status,
      networkError: res.networkError,
      error:
        res.data?.message ||
        res.error ||
        'Password reset email delivery is not configured on this server. No reset email was sent.',
    };
  }

  return {
    ok: true,
    mode: 'live',
    status: res.status,
    data: {
      emailConfigured: Boolean(res.data?.email_configured),
      message:
        res.data?.message ||
        'If an account matches that email, recovery instructions have been sent.',
    },
  };
}
