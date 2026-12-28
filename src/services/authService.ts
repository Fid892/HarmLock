import { apiRequest, type ApiResult } from './apiClient';
import type { UserRole } from '../types/harmlock';

export interface BackendUser {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  roleTitle: string;
  organization: string;
  avatarInitials: string;
  created_at: string;
}

export interface AuthResponse {
  user: BackendUser;
  message: string;
}

export interface MessageResponse {
  message: string;
}

export interface ForgotPasswordResponse {
  email_configured: boolean;
  message: string;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  role: UserRole;
}

export interface LoginPayload {
  email: string;
  password: string;
  remember_me: boolean;
}

export async function registerUser(
  payload: RegisterPayload
): Promise<ApiResult<AuthResponse>> {
  return apiRequest<AuthResponse>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function loginUser(
  payload: LoginPayload
): Promise<ApiResult<AuthResponse>> {
  return apiRequest<AuthResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchCurrentUser(): Promise<ApiResult<AuthResponse>> {
  return apiRequest<AuthResponse>('/api/auth/me', {
    method: 'GET',
  });
}

export async function logoutUser(): Promise<ApiResult<MessageResponse>> {
  return apiRequest<MessageResponse>('/api/auth/logout', {
    method: 'POST',
  });
}

export async function requestPasswordReset(
  email: string
): Promise<ApiResult<ForgotPasswordResponse>> {
  return apiRequest<ForgotPasswordResponse>('/api/auth/forgot-password', {
    method: 'POST',
    body: JSON.stringify({ email }),
  });
}
