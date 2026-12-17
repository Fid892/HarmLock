import type {
  AppSettings,
  ConnectedYouTubeChannel,
  ModerationHistoryEntry,
  VideoCommentItem,
} from '../types/harmlock';

export interface AutoModerationEvaluation {
  updatedComment: VideoCommentItem;
  historyEntry?: ModerationHistoryEntry;
}

/**
 * Applies HarmLock's severity-based automatic moderation policy (Demo Simulation).
 * Severity classification is evaluated independently of confidence magnitude:
 * - Severe >= severeConfidenceThreshold -> Auto-Reject (or Action Failed if simulated error/no write access)
 * - Moderate -> Pending Review (never auto-removed)
 * - Low -> No Action Required (kept visible)
 * - Neither -> Normal Comment (kept visible)
 */
export function evaluateCommentPolicy(
  comment: VideoCommentItem,
  settings: AppSettings,
  channel: ConnectedYouTubeChannel,
  timestampLabel: string,
  options?: { simulateFailure?: boolean }
): AutoModerationEvaluation {
  if (!comment.isOwnChannel) {
    return { updatedComment: comment };
  }

  if (comment.severity === 'Neither') {
    return {
      updatedComment: {
        ...comment,
        recommendedAction: 'No Action Required',
        moderationState: 'Normal Comment',
        moderationResultNote: 'Classified as Normal Comment. Kept visible with no moderation required.',
      },
    };
  }

  if (comment.severity === 'Low') {
    return {
      updatedComment: {
        ...comment,
        recommendedAction: 'No Action Required',
        moderationState: 'No Action Required',
        moderationResultNote:
          settings.lowHandlingMode === 'log-only'
            ? 'Kept visible under Low severity policy (logged for trend monitoring only).'
            : 'Kept visible under Low severity policy: No moderation action required.',
      },
    };
  }

  if (comment.severity === 'Moderate') {
    return {
      updatedComment: {
        ...comment,
        recommendedAction: 'Hold for Review',
        moderationState:
          comment.moderationState === 'Held for Review' ||
          comment.moderationState === 'Dismissed' ||
          comment.moderationState === 'Flagged' ||
          comment.moderationState === 'Removed'
            ? comment.moderationState
            : 'Pending',
        moderationResultNote:
          comment.confidenceScore >= settings.moderateConfidenceThreshold
            ? `Moderate prediction (${comment.confidenceScore}% sample confidence) meets review threshold (${settings.moderateConfidenceThreshold}%). Creator review required before action.`
            : `Moderate prediction (${comment.confidenceScore}% sample confidence) queued for optional creator review.`,
      },
    };
  }

  // SEVERE LOGIC
  if (!settings.autoModerationEnabled) {
    return {
      updatedComment: {
        ...comment,
        recommendedAction: 'Hold for Review',
        moderationState: 'Pending',
        moderationResultNote:
          'Automatic moderation is disabled in Channel Settings. Held in Pending Review for manual creator decision.',
      },
    };
  }

  if (comment.confidenceScore < settings.severeConfidenceThreshold) {
    return {
      updatedComment: {
        ...comment,
        recommendedAction: 'Hold for Review',
        moderationState: 'Pending',
        moderationResultNote: `Severe confidence (${comment.confidenceScore}%) is below the configured demo threshold (${settings.severeConfidenceThreshold}%). Routed to creator review.`,
      },
    };
  }

  const shouldFail =
    Boolean(options?.simulateFailure) ||
    (channel.connectionState !== 'connected' && channel.connectionState !== 'disconnected') ||
    (channel.connectionState === 'connected' && !channel.hasModerationWriteScope);

  if (shouldFail) {
    const reason = options?.simulateFailure
      ? 'Simulated automatic rejection failure triggered for testing.'
      : !channel.hasModerationWriteScope && channel.connectionState === 'connected'
      ? 'Moderation action permission is disabled in Channel Settings.'
      : channel.errorMessage || 'Channel connection error prevented automatic rejection.';

    return {
      updatedComment: {
        ...comment,
        recommendedAction: 'Auto-Reject (Demo)',
        moderationState: 'Action Failed',
        actionTimestamp: timestampLabel,
        moderationResultNote: `Action Failed (Demo): ${reason} Review manually or retry automatic moderation.`,
      },
      historyEntry: {
        id: `mhist-${Date.now()}-${Math.random().toString(36).slice(2, 6)}-${comment.id}`,
        commentId: comment.id,
        videoId: comment.videoId,
        authorHandle: comment.authorHandle,
        predictedSeverity: comment.severity,
        confidenceScore: comment.confidenceScore,
        actionTaken: `Automatic Rejection Attempt (Threshold ≥ ${settings.severeConfidenceThreshold}%)`,
        actionTimestamp: timestampLabel,
        actionResult: 'Action Failed (Demo)',
        isDemo: true,
      },
    };
  }

  return {
    updatedComment: {
      ...comment,
      recommendedAction: 'Auto-Reject (Demo)',
      moderationState: 'Auto-Rejected by HarmLock (Demo)',
      actionTimestamp: timestampLabel,
      moderationResultNote: `Evidence preserved prior to moderation (Demo). Severe prediction (${comment.confidenceScore}% sample confidence) met the configured demo threshold (${settings.severeConfidenceThreshold}%).`,
    },
    historyEntry: {
      id: `mhist-${Date.now()}-${Math.random().toString(36).slice(2, 6)}-${comment.id}`,
      commentId: comment.id,
      videoId: comment.videoId,
      authorHandle: comment.authorHandle,
      predictedSeverity: comment.severity,
      confidenceScore: comment.confidenceScore,
      actionTaken: `Evidence Preserved + Automatic Rejection (Threshold ≥ ${settings.severeConfidenceThreshold}%)`,
      actionTimestamp: timestampLabel,
      actionResult: 'Auto-Rejected (Demo)',
      isDemo: true,
    },
  };
}
