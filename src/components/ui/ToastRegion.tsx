import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Info, ShieldAlert, X } from 'lucide-react';
import { useHarmLock } from '../../context/HarmLockContext';
import type { ToastMessage } from '../../types/harmlock';

const ToastItem: React.FC<{
  toast: ToastMessage;
  onDismiss: (id: string) => void;
}> = ({ toast, onDismiss }) => {
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return;
    const timer = window.setTimeout(() => {
      onDismiss(toast.id);
    }, 5000);
    return () => window.clearTimeout(timer);
  }, [onDismiss, paused, toast.id]);

  const iconMap = {
    info: <Info className="w-4 h-4 text-[#3478F6] shrink-0 mt-0.5" />,
    success: <CheckCircle2 className="w-4 h-4 text-[#15803D] shrink-0 mt-0.5" />,
    warning: <ShieldAlert className="w-4 h-4 text-[#D97706] shrink-0 mt-0.5" />,
    error: <AlertCircle className="w-4 h-4 text-[#DC2626] shrink-0 mt-0.5" />,
  };

  return (
    <div
      className="hl-toast-card flex items-start gap-2.5"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
    >
      {iconMap[toast.variant]}
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-[var(--hl-text)] leading-snug">{toast.title}</p>
        {toast.description && (
          <p className="text-xs text-[var(--hl-text-secondary)] mt-0.5 leading-relaxed">
            {toast.description}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label={`Dismiss notification: ${toast.title}`}
        className="rounded p-1 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer shrink-0"
      >
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
};

export const ToastRegion: React.FC = () => {
  const { toasts, dismissToast } = useHarmLock();

  return (
    <div role="region" aria-label="Notifications" className="hl-toast-region">
      <div aria-live="polite" className="visually-hidden">
        {toasts.length > 0 ? `${toasts[toasts.length - 1].title}` : ''}
      </div>
      {toasts.map((toast) => (
        <ToastItem key={toast.id} toast={toast} onDismiss={dismissToast} />
      ))}
    </div>
  );
};
