import { type ReactNode, useLayoutEffect, useId, useRef } from "react";
import { X } from "lucide-react";

// Keep Tab inside the topmost overlay, including a raised all-in confirmation
// or a ranking dialog that appeared while the game settings were open.
export function ModalLayer({
  close,
  children,
  busy = false,
}: {
  close: () => void;
  busy?: boolean;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const previous = document.activeElement;
    const layer = ref.current!;
    if (Array.from(document.querySelectorAll(".shade")).at(-1) === layer)
      layer
        .querySelector<HTMLElement>("button:enabled")
        ?.focus({ preventScroll: true });
    return () => {
      if (
        layer.contains(document.activeElement) &&
        previous instanceof HTMLElement
      )
        previous.focus({ preventScroll: true });
    };
  }, []);
  useLayoutEffect(() => {
    function navigate(e: KeyboardEvent) {
      if (e.key !== "Tab" && e.key !== "Escape") return;
      const layer = ref.current!;
      if (Array.from(document.querySelectorAll(".shade")).at(-1) !== layer)
        return;
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        if (!busy) close();
        return;
      }
      const targets = Array.from(
        layer.querySelectorAll<HTMLElement>(
          "button:enabled, input:enabled, select:enabled, a[href]",
        ),
      ).filter((el) => !el.closest("[inert]") && el.getClientRects().length);
      const index = targets.indexOf(document.activeElement as HTMLElement);
      if (index < 0 || index === (e.shiftKey ? 0 : targets.length - 1)) {
        e.preventDefault();
        (e.shiftKey ? targets.at(-1) : targets[0])?.focus();
      }
    }
    document.addEventListener("keydown", navigate);
    return () => document.removeEventListener("keydown", navigate);
  }, [busy, close]);
  return (
    <div
      className="shade"
      ref={ref}
      onMouseDown={(e) => {
        if (!busy && e.target === e.currentTarget) close();
      }}
    >
      {children}
    </div>
  );
}

export function Dialog({
  title,
  icon,
  kind,
  busy = false,
  close,
  children,
}: {
  title: string;
  icon: ReactNode;
  kind: "settings" | "model" | "load" | "exit";
  busy?: boolean;
  close: () => void;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <ModalLayer busy={busy} close={close}>
      <article
        role="dialog"
        aria-modal="true"
        aria-labelledby={id}
        className={kind}
      >
        <h2 id={id}>
          {icon}
          {title}
          <button
            className="icon"
            disabled={busy}
            aria-label="关闭"
            onClick={close}
          >
            <X />
          </button>
        </h2>
        {children}
      </article>
    </ModalLayer>
  );
}
