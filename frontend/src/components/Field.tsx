/**
 * A labelled text box, with an optional line of help under it. `action` is a
 * small button that sits inside the box at its end.
 */
export function Field({
  label,
  hint,
  action,
  className = "",
  ...input
}: {
  label: string;
  hint?: string;
  action?: React.ReactNode;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div>
      <label className="block text-sm font-semibold text-slate-700">
        {label}
        <span className="relative mt-1.5 block">
          <input
            className={`min-h-[48px] w-full rounded-lg border border-slate-300 bg-white px-3.5 text-base font-normal text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:outline-none focus:ring-1 focus:ring-slate-900 ${
              action ? "pr-16" : ""
            } ${className}`}
            {...input}
          />
          {action && <span className="absolute inset-y-0 right-1.5 flex items-center">{action}</span>}
        </span>
      </label>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}
