"use client";

// Lead Intake, week 4: record or drop a voice note, watch it go through the workflow, fix and
// approve. Left: the ways in + the recent notes. Right: the selected note's live run.
import { Inbox, Radio } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { LivePipeline } from "@/components/LivePipeline";
import { NoteDropzone } from "@/components/NoteDropzone";
import { NotesFeed } from "@/components/NotesFeed";
import { VoiceRecorder } from "@/components/VoiceRecorder";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/States";

export function IntakeWorkbench() {
  const [selected, setSelected] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const view = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // on phones the run is below the list: bring it into view when a note is picked
    if (!selected || window.matchMedia("(min-width: 1024px)").matches) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    view.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  }, [selected]);
  const pick = (id: string) => {
    setSelected(id);
    setRefresh((r) => r + 1);
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="min-w-0 space-y-6 lg:col-span-5">
        <VoiceRecorder onNote={pick} />
        <NoteDropzone onNote={pick} />
        <Card icon={Inbox} title="Recent notes">
          <NotesFeed selected={selected} onSelect={setSelected} refresh={refresh} />
        </Card>
      </div>
      <div className="min-w-0 scroll-mt-24 lg:col-span-7" ref={view}>
        {selected ? (
          <>
            <LivePipeline key={selected} noteId={selected} />
            <Link
              href={`/notes/${selected}`}
              className="mt-3 inline-block font-mono text-[11px] text-muted underline decoration-line-strong underline-offset-4 hover:text-text"
            >
              permalink: /notes/{selected}
            </Link>
          </>
        ) : (
          <div className="glass p-6">
            <EmptyState icon={Radio} title="Pick or send a note">
              Each note runs through the LangGraph workflow: transcribe, extract, validate, save. Every step shows up
              here as it happens, with its timing and which model did it.
            </EmptyState>
          </div>
        )}
      </div>
    </div>
  );
}
