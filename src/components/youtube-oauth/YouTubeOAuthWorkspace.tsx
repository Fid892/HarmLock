import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Lock,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { StatusBadge } from '../ui/Badges';
import { ModalDialog } from '../ui/ModalDialog';
import { DemoNoticeBanner, PageHeader } from '../ui/Primitives';
import { ChannelSelection } from './ChannelSelection';
import { ConnectionVerification } from './ConnectionVerification';
import { GoogleAccountSelection } from './GoogleAccountSelection';
import { OAuthConsentSimulation } from './OAuthConsentSimulation';
import { PermissionReview } from './PermissionReview';
import { useHarmLock } from '../../context/HarmLockContext';
import {
  MOCK_GOOGLE_ACCOUNTS,
  MOCK_YOUTUBE_CHANNELS,
  type MockGoogleAccount,
  type MockPermissionConfig,
  type MockYouTubeChannelOption,
} from '../../data/youtubeOAuthMock';
import {
  clearDemoOAuthMeta,
  fetchMockChannelsForSession,
  fetchMockGoogleAccounts,
  loadDemoOAuthMeta,
  saveDemoOAuthMeta,
  type DemoOAuthSessionMeta,
} from '../../services/youtubeOAuthMockService';

type WizardStep = 'accounts' | 'consent' | 'channels' | 'permissions' | 'verification';

const WIZARD_STEPS: Array<{ id: WizardStep; label: string }> = [
  { id: 'accounts', label: '1. Google Account' },
  { id: 'consent', label: '2. Consent' },
  { id: 'channels', label: '3. Channel Retrieval' },
  { id: 'permissions', label: '4. Permissions' },
  { id: 'verification', label: '5. Verification' },
];

interface UseMockOAuthFlowOptions {
  embeddedInAuth?: boolean;
  onEnterCreatorDashboard?: (accountEmail: string) => void;
}

export function useMockYouTubeOAuthFlow(options?: UseMockOAuthFlowOptions) {
  const {
    youtubeChannel,
    beginYouTubeOAuth,
    completeDemoYouTubeOAuth,
    disconnectYouTubeChannel,
    simulateYouTubeState,
    navigate,
    pushToast,
  } = useHarmLock();

  const [demoMeta, setDemoMeta] = useState<DemoOAuthSessionMeta>(() => loadDemoOAuthMeta());
  const [accounts, setAccounts] = useState<MockGoogleAccount[]>(MOCK_GOOGLE_ACCOUNTS);
  const [channels, setChannels] = useState<MockYouTubeChannelOption[]>(MOCK_YOUTUBE_CHANNELS);

  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardStep, setWizardStep] = useState<WizardStep>('accounts');
  const [startingOAuth, setStartingOAuth] = useState(false);
  const [retrievingChannel, setRetrievingChannel] = useState(false);
  const [deniedBanner, setDeniedBanner] = useState<string | null>(null);

  const [selectedAccount, setSelectedAccount] = useState<MockGoogleAccount>(
    () =>
      MOCK_GOOGLE_ACCOUNTS.find((a) => a.id === demoMeta.selectedAccountId) ||
      MOCK_GOOGLE_ACCOUNTS[0]
  );
  const [retrievedChannel, setRetrievedChannel] = useState<MockYouTubeChannelOption>(
    () =>
      MOCK_YOUTUBE_CHANNELS.find((c) => c.id === youtubeChannel.channelId) ||
      MOCK_YOUTUBE_CHANNELS[0]
  );
  const [draftPermissions, setDraftPermissions] = useState<MockPermissionConfig>(
    demoMeta.permissions
  );

  const completedFlowRef = useRef(false);

  useEffect(() => {
    saveDemoOAuthMeta(demoMeta);
  }, [demoMeta]);

  const openMockOAuthWizard = useCallback(async () => {
    completedFlowRef.current = false;
    setDeniedBanner(null);
    setStartingOAuth(true);

    const prevState = youtubeChannel.connectionState;
    const res = await beginYouTubeOAuth();

    if (res.mode === 'live' && res.authorizationUrl) {
      setStartingOAuth(false);
      window.location.assign(res.authorizationUrl);
      return;
    }
    if (res.mode === 'live' && res.error) {
      setStartingOAuth(false);
      pushToast({ variant: 'error', title: 'OAuth error', description: res.error });
      return;
    }

    if (prevState === 'disconnected') {
      simulateYouTubeState('disconnected');
    }

    const [loadedAccounts, loadedChannels] = await Promise.all([
      fetchMockGoogleAccounts(),
      fetchMockChannelsForSession(),
    ]);
    setAccounts(loadedAccounts);
    setChannels(loadedChannels);
    setStartingOAuth(false);
    setWizardStep('accounts');
    setWizardOpen(true);
  }, [beginYouTubeOAuth, pushToast, simulateYouTubeState, youtubeChannel.connectionState]);

  const handleWizardCancel = useCallback(() => {
    if (completedFlowRef.current) {
      completedFlowRef.current = false;
      return;
    }
    if (!wizardOpen) return;
    setWizardOpen(false);
    if (youtubeChannel.connectionState === 'connecting') {
      simulateYouTubeState(
        youtubeChannel.channelId && youtubeChannel.scopes.length > 0 ? 'connected' : 'disconnected'
      );
    }
    pushToast({
      variant: 'info',
      title: 'Authorization cancelled (Demo Mode)',
      description: 'Channel remains disconnected. No access was granted.',
    });
  }, [
    pushToast,
    simulateYouTubeState,
    wizardOpen,
    youtubeChannel.channelId,
    youtubeChannel.connectionState,
    youtubeChannel.scopes.length,
  ]);

  const handleSelectAccount = useCallback((acc: MockGoogleAccount) => {
    setSelectedAccount(acc);
    setWizardStep('consent');
  }, []);

  const handleConsentDeny = useCallback(async () => {
    completedFlowRef.current = true;
    setWizardOpen(false);
    await disconnectYouTubeChannel();
    clearDemoOAuthMeta();
    setDeniedBanner(
      `Authorization denied for ${selectedAccount.email}. HarmLock did not retrieve channel details and your channel remains disconnected.`
    );
    pushToast({
      variant: 'warning',
      title: 'Google Authorization Denied (Demo Mode)',
      description: 'Access was denied. Channel remains disconnected.',
    });
  }, [disconnectYouTubeChannel, pushToast, selectedAccount.email]);

  const handleConsentAllow = useCallback(() => {
    setDeniedBanner(null);
    setWizardStep('channels');
    setRetrievingChannel(true);
    const matchedChannel =
      channels.find((c) => c.accountId === selectedAccount.id) || channels[0];
    setRetrievedChannel(matchedChannel);
    window.setTimeout(() => {
      setRetrievingChannel(false);
    }, 500);
  }, [channels, selectedAccount.id]);

  const handleVerificationComplete = useCallback(() => {
    if (completedFlowRef.current) return;
    completedFlowRef.current = true;

    const nextMeta: DemoOAuthSessionMeta = {
      selectedAccountId: selectedAccount.id,
      selectedAccountName: selectedAccount.name,
      selectedAccountEmail: selectedAccount.email,
      permissions: draftPermissions,
      mockQuotaUsed: 42,
    };
    setDemoMeta(nextMeta);

    completeDemoYouTubeOAuth(
      retrievedChannel.channelName,
      retrievedChannel.handle,
      draftPermissions.optionalModeration,
      {
        channelId: retrievedChannel.id,
        subscribers: retrievedChannel.subscribers,
        ownerEmail: selectedAccount.email,
        avatarInitials: retrievedChannel.avatarInitials,
      }
    );
    setWizardOpen(false);

    // Direct redirect to Creator Dashboard immediately after authorization success
    if (options?.embeddedInAuth && options.onEnterCreatorDashboard) {
      options.onEnterCreatorDashboard(selectedAccount.email);
    } else {
      navigate('creator-dashboard');
    }
  }, [
    completeDemoYouTubeOAuth,
    draftPermissions,
    navigate,
    options,
    retrievedChannel,
    selectedAccount,
  ]);

  const wizardModal = (
    <ModalDialog
      open={wizardOpen}
      onClose={handleWizardCancel}
      wide
      lightDismiss={false}
      title="Google OAuth 2.0 & YouTube Authorization (DEMO MODE)"
      subtitle="Frontend simulation — fictional accounts, mock consent, automatic channel retrieval, and direct Creator Dashboard redirect."
    >
      <div className="space-y-5">
        <nav
          aria-label="Authorization simulation steps"
          className="grid grid-cols-2 sm:grid-cols-5 gap-2"
        >
          {WIZARD_STEPS.map((st, idx) => {
            const currentStepIdx = WIZARD_STEPS.findIndex((s) => s.id === wizardStep);
            const isCurrent = st.id === wizardStep;
            const isCompleted = idx < currentStepIdx;
            return (
              <div
                key={st.id}
                className={`rounded-lg border px-2.5 py-2 text-[11px] font-semibold flex items-center gap-1.5 ${
                  isCurrent
                    ? 'border-blue-500 bg-blue-500/15 text-blue-200'
                    : isCompleted
                    ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                    : 'border-[var(--hl-border)] bg-[var(--hl-surface-muted)] text-[var(--hl-text-muted)]'
                }`}
              >
                {isCompleted && <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />}
                <span className="truncate">{st.label}</span>
              </div>
            );
          })}
        </nav>

        {wizardStep === 'accounts' && (
          <GoogleAccountSelection
            accounts={accounts}
            selectedAccountId={selectedAccount.id}
            onSelectAccount={handleSelectAccount}
            onCancel={handleWizardCancel}
          />
        )}

        {wizardStep === 'consent' && (
          <OAuthConsentSimulation
            account={selectedAccount}
            onAllow={handleConsentAllow}
            onDeny={handleConsentDeny}
            onBackToAccounts={() => setWizardStep('accounts')}
          />
        )}

        {wizardStep === 'channels' && (
          <ChannelSelection
            account={selectedAccount}
            retrievedChannel={retrievedChannel}
            loading={retrievingChannel}
            onContinue={() => setWizardStep('permissions')}
            onBack={() => setWizardStep('consent')}
          />
        )}

        {wizardStep === 'permissions' && (
          <PermissionReview
            channel={retrievedChannel}
            permissions={draftPermissions}
            onChangePermissions={setDraftPermissions}
            onStartVerification={() => setWizardStep('verification')}
            onBack={() => setWizardStep('channels')}
          />
        )}

        {wizardStep === 'verification' && (
          <ConnectionVerification
            account={selectedAccount}
            channel={retrievedChannel}
            permissions={draftPermissions}
            onComplete={handleVerificationComplete}
            onCancel={handleWizardCancel}
          />
        )}
      </div>
    </ModalDialog>
  );

  return {
    openMockOAuthWizard,
    startingOAuth,
    deniedBanner,
    wizardModal,
  };
}

interface YouTubeOAuthWorkspaceProps {
  embeddedInAuth?: boolean;
  onEnterCreatorDashboard?: (accountEmail: string) => void;
  onSkipAsNormalUser?: () => void;
}

export const YouTubeOAuthWorkspace: React.FC<YouTubeOAuthWorkspaceProps> = ({
  embeddedInAuth = false,
  onEnterCreatorDashboard,
  onSkipAsNormalUser,
}) => {
  const { youtubeChannel, navigate } = useHarmLock();
  const { openMockOAuthWizard, startingOAuth, deniedBanner, wizardModal } =
    useMockYouTubeOAuthFlow({
      embeddedInAuth,
      onEnterCreatorDashboard,
    });

  // If already authorized inside AuthPages, allow direct one-click entry to Creator Dashboard
  const isConnected = youtubeChannel.connectionState === 'connected';

  return (
    <div className="space-y-6 hl-animate-in">
      <PageHeader
        title="Connect Your Google Account"
        description="Authorize HarmLock securely using your Google account to access your own YouTube channel."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/40 bg-violet-500/15 px-3 py-1 text-xs font-semibold text-violet-200">
              <Sparkles className="w-3.5 h-3.5 text-violet-300" />
              DEMO MODE
            </span>
            <StatusBadge status={isConnected ? 'Connected' : 'Disconnected'} />
          </div>
        }
      />

      <DemoNoticeBanner
        compact
        customText="DEMO MODE — FRONTEND SIMULATION: Backend development has not started. Continuing with Google runs a mock OAuth 2.0 flow using fictional sample accounts and channels, then redirects straight to your Creator Dashboard."
      />

      {deniedBanner && (
        <div
          role="alert"
          className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 flex items-start gap-3 text-xs"
        >
          <AlertTriangle className="w-4 h-4 text-amber-300 shrink-0 mt-0.5" />
          <div>
            <div className="font-semibold text-[var(--hl-text)]">
              Authorization Denied — Disconnected
            </div>
            <p className="text-[var(--hl-text-secondary)] mt-0.5">{deniedBanner}</p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <section className="xl:col-span-8 hl-card p-6 sm:p-8 space-y-6">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-white flex items-center justify-center shadow-md shrink-0">
              <svg viewBox="0 0 24 24" className="w-6 h-6" aria-hidden="true">
                <path
                  fill="#4285F4"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="#34A853"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                />
                <path
                  fill="#EA4335"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                />
              </svg>
            </div>
            <span className="inline-flex items-center rounded-full bg-violet-500/15 border border-violet-400/35 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-violet-200">
              DEMO MODE • Simulated OAuth 2.0
            </span>
          </div>

          <div>
            <h2 className="text-xl sm:text-2xl font-bold text-[var(--hl-text)]">
              Connect Your Google Account
            </h2>
            <p className="text-sm text-[var(--hl-text-secondary)] mt-1.5 leading-relaxed">
              Authorize HarmLock securely using your Google account to access your own YouTube channel.
            </p>
          </div>

          <div className="space-y-3">
            <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/8 p-4 text-xs text-[var(--hl-text-secondary)] flex items-start gap-3">
              <Lock className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="font-semibold text-emerald-300">
                  OAuth Security &amp; Ownership Verification
                </div>
                <p className="leading-relaxed">
                  Channel names, handles, and channel IDs are not authentication credentials and cannot be entered manually. Google authorization is required before entering your Creator Dashboard.
                </p>
              </div>
            </div>

            <div className="rounded-xl border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-4 text-xs text-[var(--hl-text-secondary)] flex items-start gap-3">
              <ShieldCheck className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="font-semibold text-[var(--hl-text)]">
                  No Real Passwords Collected
                </div>
                <p className="leading-relaxed">
                  Clicking <strong>Continue with Google</strong> launches the simulated Google account selector, consent prompt, channel retrieval, and verification, then navigates directly to your Creator Dashboard.
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={startingOAuth}
                onClick={openMockOAuthWizard}
                className="hl-btn-primary rounded-lg px-5 py-2.5 text-sm font-semibold cursor-pointer inline-flex items-center gap-2.5"
              >
                <span className="w-5 h-5 rounded-full bg-white flex items-center justify-center shrink-0">
                  <svg viewBox="0 0 24 24" className="w-3.5 h-3.5" aria-hidden="true">
                    <path
                      fill="#4285F4"
                      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                    />
                    <path
                      fill="#34A853"
                      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                    />
                    <path
                      fill="#FBBC05"
                      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
                    />
                    <path
                      fill="#EA4335"
                      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
                    />
                  </svg>
                </span>
                {startingOAuth ? 'Starting Demo OAuth...' : 'Continue with Google'}
              </button>

              {isConnected && (
                <button
                  type="button"
                  onClick={() => {
                    if (embeddedInAuth && onEnterCreatorDashboard) {
                      onEnterCreatorDashboard(youtubeChannel.ownerEmail);
                    } else {
                      navigate('creator-dashboard');
                    }
                  }}
                  className="rounded-lg border border-[var(--hl-border-strong)] px-4 py-2.5 text-xs font-semibold text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
                >
                  Open Creator Dashboard
                </button>
              )}
            </div>

            {embeddedInAuth && onSkipAsNormalUser && (
              <button
                type="button"
                onClick={onSkipAsNormalUser}
                className="text-xs font-medium text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] cursor-pointer"
              >
                Skip — Continue as Normal User
              </button>
            )}
          </div>
        </section>

        <aside className="xl:col-span-4 hl-card p-5 space-y-4 text-xs">
          <h3 className="text-sm font-bold text-[var(--hl-text)]">
            Direct Authorization Flow
          </h3>
          <ol className="space-y-2.5 text-[var(--hl-text-secondary)]">
            {[
              'Continue with Google (Demo Mode)',
              'Select a fictional Google account',
              'Allow or deny simulated OAuth permissions',
              'Retrieve authorized YouTube channel profile',
              'Verify channel connection',
              'Redirect directly to Creator Dashboard',
            ].map((stepText, idx) => (
              <li key={stepText} className="flex items-start gap-2.5">
                <span className="w-5 h-5 rounded-full bg-blue-500/15 border border-blue-400/30 text-blue-300 text-[11px] font-bold flex items-center justify-center shrink-0">
                  {idx + 1}
                </span>
                <span className="leading-snug">{stepText}</span>
              </li>
            ))}
          </ol>
        </aside>
      </div>

      {wizardModal}
    </div>
  );
};
