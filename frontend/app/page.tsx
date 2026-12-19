import { Captions, Cpu, ScanSearch, ShieldCheck, Sparkles, Scissors, Wand2 } from "lucide-react";
import { UploadPanel } from "@/components/upload-panel";
import { RecentJobs } from "@/components/recent-jobs";

const STEPS = [
  {
    icon: ScanSearch,
    title: "Understand the whole video",
    text: "Speech, pauses, reactions, motion and scene changes are analyzed locally from start to finish.",
  },
  {
    icon: Wand2,
    title: "Pick the moments that stand out",
    text: "Every candidate window is scored on hook, entertainment, emotion, surprise and context. Weak filler is skipped.",
  },
  {
    icon: Scissors,
    title: "Edit and caption automatically",
    text: "Focused moments become vertical HD clips with smart framing, tighter pacing and animated captions.",
  },
  {
    icon: Captions,
    title: "Preview, download, reuse",
    text: "Watch each clip, copy its caption and hashtags, give quick feedback, or download every MP4 in one ZIP.",
  },
];

export default function DashboardPage() {
  return (
    <div>
      {/* Hero */}
      <section className="relative pb-2 pt-4 sm:pt-8">
        <div className="mx-auto max-w-3xl text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-violet-400/20 bg-violet-500/[0.08] px-3.5 py-1.5 text-xs font-medium text-violet-200">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-violet-400 opacity-70" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-violet-300" />
            </span>
            Local AI video editing · Free · No account
          </div>
          <h1 className="mt-5 text-balance text-[34px] font-semibold leading-[1.08] tracking-[-0.03em] sm:text-5xl lg:text-[58px]">
            <span className="gradient-text">Turn long videos into</span>
            <br />
            <span className="gradient-text">clips people want to watch.</span>
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-pretty text-[15px] leading-relaxed text-zinc-400 sm:text-base">
            ClipForge AI watches your video from beginning to end, finds the strongest moments, and edits them into vertical HD clips with animated captions. Everything runs on your own computer.
          </p>
          <div className="mt-5 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs text-zinc-500">
            <span className="inline-flex items-center gap-1.5"><ShieldCheck className="h-3.5 w-3.5 text-emerald-400/80" /> Private and offline</span>
            <span className="inline-flex items-center gap-1.5"><Cpu className="h-3.5 w-3.5 text-violet-300/80" /> CPU or GPU</span>
            <span className="inline-flex items-center gap-1.5"><Sparkles className="h-3.5 w-3.5 text-sky-300/80" /> 1080×1920 MP4</span>
          </div>
        </div>
      </section>

      <div className="mt-8">
        <UploadPanel />
      </div>

      <RecentJobs limit={3} />

      {/* How it works */}
      <section className="mt-14">
        <div className="mb-5 max-w-2xl">
          <p className="eyebrow">How it works</p>
          <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-white sm:text-2xl">From full video to finished shorts, in one pass</h2>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((step, index) => {
            const Icon = step.icon;
            return (
              <div key={step.title} className="panel-soft relative p-5">
                <span className="absolute right-4 top-4 font-mono text-[11px] text-zinc-600">0{index + 1}</span>
                <span className="grid h-10 w-10 place-items-center rounded-xl border border-violet-400/20 bg-violet-500/10 text-violet-200">
                  <Icon className="h-[18px] w-[18px]" />
                </span>
                <h3 className="mt-4 text-[15px] font-semibold text-white">{step.title}</h3>
                <p className="mt-1.5 text-[13px] leading-relaxed text-zinc-400">{step.text}</p>
              </div>
            );
          })}
        </div>
        <p className="mt-4 text-xs leading-relaxed text-zinc-500">
          ClipForge AI returns only real moments that pass your score threshold. A short video may produce one or two clips, not four. Scores are heuristic rankings from 0 to 100 and do not promise views or virality.
        </p>
      </section>
    </div>
  );
}
