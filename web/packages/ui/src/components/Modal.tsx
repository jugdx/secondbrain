import * as React from "react";
import { cn } from "../lib/utils";

export interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: React.ReactNode;
  description?: React.ReactNode;
  /** Prevents closing with Escape (e.g. during a request). */
  locked?: boolean;
  className?: string;
  children: React.ReactNode;
  /** Buttons aligned to the right, at the bottom. */
  actions?: React.ReactNode;
}

/** Modal window built on <dialog>: focus trap, Escape and backdrop handled by the browser. */
export function Modal({ open, onClose, title, description, locked, className, children, actions }: ModalProps) {
  const ref = React.useRef<HTMLDialogElement>(null);

  React.useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    if (!open && dlg.open) dlg.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => locked && e.preventDefault()}
      className={cn(
        "m-auto max-h-[calc(100dvh-16px)] w-[calc(100vw-16px)] overflow-auto rounded border border-line bg-deep p-4 text-text backdrop:bg-[rgb(5_8_14/0.72)] desk:max-h-[calc(100dvh-24px)] desk:w-[min(640px,calc(100vw-24px))] desk:p-[22px]",
        className,
      )}
    >
      {open && (
        <>
          <h2 className="mb-1.5 text-[22px] font-semibold leading-tight tracking-tight">{title}</h2>
          {description && <p className="mb-3 text-muted">{description}</p>}
          {children}
          {actions && <div className="mt-5 flex flex-wrap justify-end gap-2">{actions}</div>}
        </>
      )}
    </dialog>
  );
}
