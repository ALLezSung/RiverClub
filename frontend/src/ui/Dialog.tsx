import { type ReactNode, useLayoutEffect, useId, useRef } from "react";
import { X } from "lucide-react";
import { IconButton } from "./IconButton";

// Only an explicit dismissal in the lobby waits for exit motion. A
// server-driven table replacement unmounts the layer immediately.
export function dismissLobby(close: () => void, decor: boolean) {
  const layer = document.querySelector<HTMLElement>(".app.home > .shade");
  if (
    !layer ||
    !decor ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  ) {
    close();
    return;
  }
  if (layer.dataset.closing) return;
  layer.dataset.closing = "true";
  // Leave the backdrop in place to catch accidental double clicks.
  for (const child of Array.from(layer.children))
    if (child instanceof HTMLElement) child.inert = true;
  const exit = layer.animate([{ opacity: 1 }, { opacity: 0 }], {
    duration: 100,
    easing: "ease-in",
    fill: "forwards",
  });
  exit.onfinish = () => {
    if (layer.isConnected) close();
  };
}

// Keep Tab inside the topmost overlay, including a raised all-in confirmation
// or a ranking dialog that appeared while the game settings were open.
export function ModalLayer({
  close,
  children,
  className = "",
  busy = false,
}: {
  close: () => void;
  busy?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const previous = document.activeElement;
    const layer = ref.current!;
    const lobby = document.querySelector<HTMLElement>(
      ".lobby-frame:not([inert])",
    );
    if (lobby) lobby.inert = true;
    if (Array.from(document.querySelectorAll(".shade")).at(-1) === layer)
      layer
        .querySelector<HTMLElement>("button:enabled")
        ?.focus({ preventScroll: true });
    return () => {
      if (lobby) lobby.inert = false;
      if (
        (layer.contains(document.activeElement) ||
          document.activeElement === document.body) &&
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
      if (e.isComposing) return;
      if (layer.dataset.closing) {
        e.preventDefault();
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        if (!busy) close();
        return;
      }
      const targets = Array.from(
        layer.querySelectorAll<HTMLElement>(
          "button:enabled, input:enabled, select:enabled, a[href], [tabindex]",
        ),
      ).filter(
        (el) =>
          el.tabIndex >= 0 &&
          !el.closest("[inert]") &&
          el.getClientRects().length,
      );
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
      className={"shade " + className}
      ref={ref}
      onMouseDown={(e) => {
        if (!busy && e.target === e.currentTarget) {
          e.preventDefault();
          close();
        }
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
  kind: "settings" | "new-game" | "model" | "load" | "exit";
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
        className={kind === "new-game" ? "settings new-game" : kind}
      >
        <h2 id={id}>
          {icon}
          {title}
          <IconButton title="关闭" disabled={busy} onClick={close}>
            <X />
          </IconButton>
        </h2>
        {children}
      </article>
    </ModalLayer>
  );
}
