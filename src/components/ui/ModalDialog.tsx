import React, { useEffect, useId, useRef } from 'react';
import { AlertTriangle, X } from 'lucide-react';

interface ModalDialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  wide?: boolean;
  lightDismiss?: boolean;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export const ModalDialog: React.FC<ModalDialogProps> = ({
  open,
  onClose,
  title,
  subtitle,
  wide = false,
  lightDismiss = true,
  children,
  footer,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    const handleClose = () => {
      dialog.returnValue = '';
      onClose();
    };

    // Fallback light dismiss when closedby="any" is unsupported
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onPointerDown = (e: PointerEvent) => {
      if (lightDismiss && !('closedBy' in HTMLDialogElement.prototype)) {
        pressedOutside = isOutside(e);
      }
    };
    const onPointerUp = (e: PointerEvent) => {
      if (lightDismiss && !('closedBy' in HTMLDialogElement.prototype)) {
        if (pressedOutside && isOutside(e)) dialog.close();
      }
    };

    dialog.addEventListener('close', handleClose);
    dialog.addEventListener('pointerdown', onPointerDown);
    dialog.addEventListener('pointerup', onPointerUp);
    return () => {
      dialog.removeEventListener('close', handleClose);
      dialog.removeEventListener('pointerdown', onPointerDown);
      dialog.removeEventListener('pointerup', onPointerUp);
    };
  }, [lightDismiss, onClose]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className={wide ? 'dialog-wide w-full' : 'w-full'}
      {...({ closedby: lightDismiss ? 'any' : 'closerequest' } as Record<string, string>)}
    >
      <div className="flex items-start justify-between gap-4 border-b border-[var(--hl-border)] px-5 py-4 shrink-0">
        <div>
          <h1 id={titleId} className="text-base font-semibold text-[var(--hl-text)] leading-snug">
            {title}
          </h1>
          {subtitle && (
            <p className="text-xs text-[var(--hl-text-secondary)] mt-0.5">{subtitle}</p>
          )}
        </div>
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          aria-label="Close dialog"
          className="rounded-md p-1.5 text-[var(--hl-text-secondary)] hover:text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="overflow-y-auto px-5 py-4 flex-1">{children}</div>

      {footer && (
        <div className="flex items-center justify-end gap-2.5 border-t border-[var(--hl-border)] px-5 py-3.5 bg-[var(--hl-surface-muted)] rounded-b-[10px] shrink-0">
          {footer}
        </div>
      )}
    </dialog>
  );
};

interface ConfirmDialogProps {
  open: boolean;
  onCancel: () => void;
  onConfirm: () => void;
  title: string;
  description: string;
  confirmLabel?: string;
  destructive?: boolean;
  requireChecklistText?: string;
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  open,
  onCancel,
  onConfirm,
  title,
  description,
  confirmLabel = 'Confirm Action',
  destructive = true,
  requireChecklistText,
}) => {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [acknowledged, setAcknowledged] = React.useState(false);

  useEffect(() => {
    if (open) setAcknowledged(false);
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const onClose = () => {
      dialog.returnValue = '';
      onCancel();
    };
    dialog.addEventListener('close', onClose);
    return () => dialog.removeEventListener('close', onClose);
  }, [onCancel]);

  const canConfirm = !requireChecklistText || acknowledged;

  return (
    <dialog ref={dialogRef} aria-labelledby={titleId} className="w-full max-w-[460px]">
      <div className="p-5">
        <div className="flex items-start gap-3.5">
          <div
            className={`w-10 h-10 rounded-lg flex items-center justify-center shrink-0 ${
              destructive
                ? 'bg-red-50 text-red-600 dark:bg-red-950/60 dark:text-red-400'
                : 'bg-blue-50 text-blue-600 dark:bg-blue-950/60 dark:text-blue-400'
            }`}
          >
            <AlertTriangle className="w-5 h-5" />
          </div>
          <div>
            <h1 id={titleId} className="text-base font-semibold text-[var(--hl-text)]">
              {title}
            </h1>
            <p className="mt-1.5 text-sm text-[var(--hl-text-secondary)] leading-relaxed">
              {description}
            </p>
          </div>
        </div>

        {requireChecklistText && (
          <label className="mt-4 flex items-start gap-2.5 rounded-md border border-[var(--hl-border)] bg-[var(--hl-surface-muted)] p-3 text-xs text-[var(--hl-text)] cursor-pointer">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(e) => setAcknowledged(e.target.checked)}
              className="mt-0.5 accent-[#3478F6]"
            />
            <span>{requireChecklistText}</span>
          </label>
        )}

        <div className="mt-5 flex items-center justify-end gap-2.5">
          <button
            type="button"
            autoFocus
            onClick={() => dialogRef.current?.close()}
            className="rounded-md border border-[var(--hl-border-strong)] bg-[var(--hl-surface)] px-3.5 py-2 text-sm font-medium text-[var(--hl-text)] hover:bg-[var(--hl-surface-hover)] cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!canConfirm}
            onClick={() => {
              onConfirm();
              dialogRef.current?.close();
            }}
            className={`rounded-md px-3.5 py-2 text-sm font-medium text-white cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
              destructive
                ? 'bg-[#DC2626] hover:bg-[#B91C1C]'
                : 'bg-[#3478F6] hover:bg-[#2563EB]'
            }`}
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </dialog>
  );
};
