"use client";

// The `approval` pause: the drafted reply, approve or ask for another try. After approval the
// dealer copies it or opens WhatsApp with the text filled in, and presses send there: we never
// send anything ourselves (project rule).
import { Copy, MessageCircle, Send } from "lucide-react";
import { useState } from "react";
import { Button, buttonClass } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { send } from "@/lib/api";

type Props = { threadId: string; draft: string; approved?: boolean; onDone?: () => void };

export function DraftBox({ threadId, draft, approved = false, onDone }: Props) {
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");

  const answer = async (ok: boolean) => {
    setBusy(true);
    try {
      await send(`/api/workflow/runs/${threadId}/resume`, { approved: ok });
      onDone?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "could not answer");
    } finally {
      setBusy(false);
    }
  };

  const copy = async () => {
    await navigator.clipboard.writeText(draft);
    setCopied(true);
  };

  return (
    <Card icon={Send} title={approved ? "Approved reply" : "Draft reply"} data-testid="draft-box">
      <p className="rounded-tile border border-line bg-white/[0.03] p-4 text-lg leading-relaxed">{draft}</p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {approved ? (
          <>
            <a
              className={buttonClass()}
              href={`https://wa.me/?text=${encodeURIComponent(draft)}`}
              target="_blank"
              rel="noreferrer"
            >
              <MessageCircle className="size-4" /> Open in WhatsApp
            </a>
            <Button variant="ghost" onClick={copy}>
              <Copy className="size-4" /> {copied ? "Copied" : "Copy"}
            </Button>
            <span className="text-xs text-muted">You press send in WhatsApp. We never do.</span>
          </>
        ) : (
          <>
            <Button onClick={() => answer(true)} disabled={busy}>
              Approve
            </Button>
            <Button variant="ghost" onClick={() => answer(false)} disabled={busy}>
              Try another draft
            </Button>
          </>
        )}
        {error && (
          <p role="alert" className="text-sm text-rose">
            {error}
          </p>
        )}
      </div>
    </Card>
  );
}
