"use client";

// Drop (or pick) WhatsApp voice notes: .ogg/.opus from "Export chat", or .m4a/.mp3/.wav/.webm.
// Each file is POSTed to /api/notes and starts its own LangGraph run; the same file twice is
// recognised by the API (sha256) and opens the first note instead of a duplicate.
import { FileAudio, UploadCloud } from "lucide-react";
import { useRef, useState } from "react";
import { send } from "@/lib/api";

const ACCEPT = ".ogg,.opus,.oga,.m4a,.mp3,.wav,.webm,.aac,.flac,.mp4";

type Props = { onNote: (id: string) => void };

export function NoteDropzone({ onNote }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(0);
  const [message, setMessage] = useState("");

  const upload = async (files: FileList | File[]) => {
    const list = Array.from(files);
    if (!list.length) return;
    setMessage("");
    setBusy(list.length);
    for (const file of list) {
      const form = new FormData();
      form.append("file", file, file.name);
      form.append("source", "upload");
      try {
        const r = await send<{ id: string; new: boolean }>("/api/notes", form);
        onNote(r.id);
        if (!r.new) setMessage(`${file.name} was already here: opened the first copy.`);
      } catch (err) {
        setMessage(`${file.name}: ${err instanceof Error ? err.message : "upload failed"}`);
      }
      setBusy((b) => b - 1);
    }
  };

  return (
    <div
      data-testid="note-dropzone"
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        upload(e.dataTransfer.files);
      }}
      className={`glass flex flex-col items-center justify-center gap-3 rounded-card border border-dashed p-6 text-center transition duration-300 ease-out-expo ${
        over ? "border-mint/70 bg-mint/[0.06]" : "border-line-strong"
      }`}
    >
      <span className="grid size-12 place-items-center rounded-2xl border border-line bg-white/[0.04] text-mint">
        {busy ? <FileAudio className="size-6 animate-pulse motion-reduce:animate-none" /> : <UploadCloud className="size-6" />}
      </span>
      <div>
        <p className="font-display text-lg font-semibold">Drop WhatsApp voice notes</p>
        <p className="mt-1 text-sm text-muted">.opus / .ogg from WhatsApp, or .m4a, .mp3, .wav. Several at once is fine.</p>
      </div>
      <button
        type="button"
        onClick={() => input.current?.click()}
        className="min-h-10 rounded-full border border-line-strong bg-white/[0.04] px-4 text-sm font-medium hover:bg-white/[0.08]"
      >
        {busy ? `Uploading ${busy}…` : "Choose files"}
      </button>
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        multiple
        className="sr-only"
        aria-label="Voice note files"
        onChange={(e) => e.target.files && upload(e.target.files)}
      />
      {message && (
        <p role="status" className="text-xs text-muted">
          {message}
        </p>
      )}
    </div>
  );
}
