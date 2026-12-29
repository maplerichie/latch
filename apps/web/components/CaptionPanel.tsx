"use client";

import { useEffect, useId, useRef, useState } from "react";

async function writeClipboard(value: string) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(value);
    return;
  }
  const textarea = document.createElement("textarea");
  const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  textarea.value = value;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  const copied = document.execCommand("copy");
  textarea.remove();
  previousFocus?.focus();
  if (!copied) throw new Error("Clipboard copy failed");
}

export function CaptionPanel({ caption = "", defaultOpen = false }: { caption: string; defaultOpen?: boolean }) {
  const headingId = useId();
  const contentId = useId();
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [open, setOpen] = useState(defaultOpen);
  const [state, setState] = useState<"idle" | "copying" | "copied" | "error">("idle");

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  async function copyAll() {
    setState("copying");
    try {
      await writeClipboard(caption);
      setState("copied");
      timer.current = setTimeout(() => setState("idle"), 1800);
    } catch {
      setState("error");
    }
  }

  if (!caption.trim()) return null;
  return (
    <section className="caption-panel" aria-labelledby={headingId}>
      <div className="caption-heading">
        <h3 id={headingId}>
          <button className="caption-toggle" type="button" aria-expanded={open} aria-controls={contentId} onClick={() => setOpen((current) => !current)}>
            Caption & post text <span aria-hidden="true">{open ? "−" : "+"}</span>
          </button>
        </h3>
        <button type="button" className="copy-button" onClick={copyAll} disabled={state === "copying"} aria-live="polite" hidden={!open}>
          {state === "copying" ? "Copying…" : state === "copied" ? "Copied" : "Copy all"}
        </button>
      </div>
      <div id={contentId} hidden={!open}>
        <pre className="caption-text">{caption}</pre>
        {state === "error" && <p className="form-error" role="alert">Could not access the clipboard. Select the text and copy it manually.</p>}
      </div>
    </section>
  );
}
