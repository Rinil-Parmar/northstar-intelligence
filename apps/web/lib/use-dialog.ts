import { type RefObject, useEffect, useRef, useState } from "react";

const CAN_FOCUS = "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex='0']";

/** What every pop-up owes a keyboard user: it takes the focus, Tab stays inside it, Escape closes it, and the
 *  focus goes back to where it was. Put the ref on the element with role="dialog", with tabIndex={-1}. */
export function useDialog(onClose: () => void): RefObject<HTMLDivElement | null> {
  const box = useRef<HTMLDivElement>(null);
  // Read while rendering, because a field with autoFocus takes the focus before the effect below runs.
  const [opener] = useState(() => (typeof document === "undefined" ? null : document.activeElement));
  const first = useRef<Element | null>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    if (el.contains(document.activeElement)) first.current = document.activeElement;
    else ((first.current as HTMLElement | null) ?? el).focus();

    const onKey = (e: KeyboardEvent) => {
      if ([...document.querySelectorAll("[aria-modal]")].at(-1) !== el) return; // another one is on top
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab") return;
      const stops = [...el.querySelectorAll<HTMLElement>(CAN_FOCUS)].filter((x) => x.offsetParent !== null);
      const at = stops.indexOf(document.activeElement as HTMLElement);
      const leaving = e.shiftKey ? at <= 0 : at === -1 || at === stops.length - 1;
      if (!leaving) return;
      e.preventDefault();
      (e.shiftKey ? stops.at(-1) : stops[0])?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, [opener]);

  return box;
}
