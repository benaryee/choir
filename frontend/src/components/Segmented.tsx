/** A row of buttons of which exactly one is on. `dark` is for a dark panel. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
  dark = false,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  dark?: boolean;
}) {
  const on = dark ? "bg-white text-slate-900" : "bg-white text-slate-900 shadow-sm";
  const off = dark ? "text-white/75 hover:text-white" : "text-slate-600 hover:text-slate-900";
  return (
    <div
      role="group"
      aria-label={label}
      className={`inline-flex rounded-lg p-1 ${dark ? "bg-white/10" : "bg-slate-200/70"}`}
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          aria-pressed={value === option.value}
          className={[
            "min-h-[36px] rounded-md px-3.5 text-sm font-semibold transition-colors",
            value === option.value ? on : off,
          ].join(" ")}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
