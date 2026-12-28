import { apiRequest, type ApiResult } from './apiClient';
import type { SeverityLevel } from '../types/harmlock';

export interface MLPredictionResponse {
  success: boolean;
  severity: SeverityLevel;
  confidence: number;
  probabilities: Record<SeverityLevel, number>;
}

export interface MLModelStatusResponse {
  configured: boolean;
  checkpoint_exists: boolean;
  loaded: boolean;
  model_loaded: boolean;
  tokenizer_available: boolean;
  tokenizer_loaded: boolean;
  tokenizer_source_type:
    | 'custom_path'
    | 'checkpoint_sibling'
    | 'backbone_local_dir'
    | 'backbone_fallback'
    | 'missing';
  ready: boolean;
  error: string | null;
  load_count: number;
  device: string;
  max_length: number;
  backbone: string;
  head_type: string;
  labels: SeverityLevel[];
  hf_local_files_only: boolean;
  hf_cache_configured: boolean;
  status_detail: string;
}

/**
 * Requests an advisory severity classification from the integrated FastAPI ML endpoint.
 * Preserves Demo Mode transparently when the live backend is not configured.
 * Does not trigger automatic deletion or moderation of YouTube comments.
 */
export async function predictCommentSeverity(
  text: string
): Promise<ApiResult<MLPredictionResponse>> {
  return apiRequest<MLPredictionResponse>('/api/ml/predict', {
    method: 'POST',
    body: JSON.stringify({ text }),
  });
}

/**
 * Fetches non-sensitive readiness metadata for the backend ML classifier.
 */
export async function getMLModelStatus(): Promise<ApiResult<MLModelStatusResponse>> {
  return apiRequest<MLModelStatusResponse>('/api/ml/status', {
    method: 'GET',
  });
}
