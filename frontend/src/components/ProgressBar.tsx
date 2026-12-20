import { STAGE_LABELS, STAGE_ORDER } from "../types";
import type { Job, Stage } from "../types";

function stageIndex(stage: Stage): number {
  return STAGE_ORDER.indexOf(stage);
}

export function ProgressBar({ job }: { job: Job }) {
  const current = stageIndex(job.stage);
  const failed = job.status === "failed";

  return (
    <div className="w-full">
      <ol className="space-y-3">
        {STAGE_ORDER.map((stage, idx) => {
          const done = idx < current || job.status === "succeeded";
          const active = idx === current && !failed && job.status !== "succeeded";
          const broke = failed && idx === current;
          return (
            <li key={stage} className="flex items-center gap-3" aria-current={active ? "step" : undefined}>
              <span
                className={[
                  "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 text-xs font-bold",
                  done
                    ? "border-slate-900 bg-slate-900 text-white"
                    : active
                    ? "border-slate-900 text-slate-900"
                    : broke
                    ? "border-red-600 bg-red-600 text-white"
                    : "border-slate-300 text-slate-400",
                ].join(" ")}
              >
                {done ? "✓" : idx + 1}
              </span>
              <span
                className={
                  active
                    ? "font-semibold text-slate-900 motion-safe:animate-pulse"
                    : done
                    ? "text-slate-700"
                    : "text-slate-400"
                }
              >
                {STAGE_LABELS[stage]}
              </span>
            </li>
          );
        })}
      </ol>

      <div className="mt-5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
        <div
          className={[
            "h-full rounded-full transition-all duration-500",
            failed ? "bg-red-500" : "bg-indigo-500",
          ].join(" ")}
          style={{
            width: `${
              ((current + (job.status === "succeeded" ? 1 : job.progress)) /
                STAGE_ORDER.length) *
              100
            }%`,
          }}
        />
      </div>

    </div>
  );
}
