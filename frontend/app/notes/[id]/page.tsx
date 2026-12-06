import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { LivePipeline } from "@/components/LivePipeline";

// One voice note's run, shareable by link (the intake screen and the leads table link here).
export default async function NotePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <div className="mx-auto max-w-5xl">
      <Link href="/leads" className="inline-flex items-center gap-1.5 text-sm text-muted transition hover:text-text">
        <ArrowLeft className="size-4" /> Leads
      </Link>
      <h1 className="mt-6 font-display text-3xl font-semibold tracking-tight">Voice note</h1>
      <p className="mt-1 font-mono text-xs text-muted">{id}</p>
      <div className="mt-6">
        <LivePipeline noteId={id} />
      </div>
    </div>
  );
}
