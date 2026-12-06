// One list drives the top bar, the routes and the "coming in week N" pages.
// When a section gets real UI, give it its own app/<slug>/page.tsx (that file wins over [section]).
import {
  AudioLines,
  Building2,
  Database,
  Gauge,
  GitCompareArrows,
  Inbox,
  type LucideIcon,
  Mic,
  Radar,
  ScanText,
  ShieldCheck,
  Tags,
  Users,
  Send,
} from "lucide-react";

export const TOTAL_WEEKS = 32;
export const CURRENT_WEEK = 4;

export type Section = {
  slug: string;
  label: string;
  week: number; // week in PLAN.md where the real screen lands
  blurb: string;
  icon: LucideIcon;
};

export const SECTIONS: Section[] = [
  { slug: "intake", label: "Lead Intake", week: 4, icon: Inbox,
    blurb: "Drop a WhatsApp voice note or talk into the mic: it is transcribed, read into a lead and stored." },
  { slug: "leads", label: "Leads", week: 4, icon: Database,
    blurb: "Every lead read from a voice note, straight from PostgreSQL, with what still needs your check." },
  { slug: "inventory", label: "Inventory", week: 4, icon: Building2,
    blurb: "Every listing with its price estimate, an 80% range and a deal flag when it looks cheap." },
  { slug: "matchmaker", label: "Matchmaker", week: 13, icon: GitCompareArrows,
    blurb: "Buyers on one side, matching properties on the other, same city only, ranked by fit." },
  { slug: "review", label: "Review", week: 15, icon: ShieldCheck,
    blurb: "Fix extracted fields and approve or reject drafts. Nothing goes out without you." },
  { slug: "scout", label: "Scout", week: 20, icon: Radar,
    blurb: "Listings the scouting agent found on the web, each with its source link." },
  { slug: "evaluation", label: "Evaluation", week: 26, icon: Gauge,
    blurb: "Model health, range coverage over time and drift status, rerun with one click." },
];

// groundwork = an early piece of that stage already exists and runs
export const PIPELINE: { step: string; week: number; icon: LucideIcon; groundwork?: string }[] = [
  { step: "Capture", week: 4, icon: Mic, groundwork: "mic + WhatsApp files → PostgreSQL" },
  { step: "Transcribe", week: 4, icon: AudioLines, groundwork: "Gemini WER 0.09, Whisper fallback" },
  { step: "Extract", week: 4, icon: ScanText, groundwork: "Gemini / Qwen, field acc. 0.98" },
  { step: "Review", week: 4, icon: ShieldCheck, groundwork: "fix fields, approve draft" },
  { step: "Price", week: 12, icon: Tags },
  { step: "Match", week: 13, icon: Users },
  { step: "Draft", week: 23, icon: Send },
];

export const MILESTONES = [
  { week: 8, label: "Lahore dataset v1 frozen" },
  { week: 16, label: "Mid-term defense" },
  { week: 24, label: "Final price model" },
  { week: 32, label: "Viva + v1.0.0" },
];

export function findSection(slug: string): Section | undefined {
  return SECTIONS.find((s) => s.slug === slug);
}
