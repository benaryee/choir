/** A white sheet, optionally with a heading across its top. */
export function Card({
  title,
  className = "",
  children,
}: {
  title?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={`sheet ${className}`}>
      {title && (
        <h3 className="border-b border-slate-200 px-4 py-3 text-base font-semibold text-slate-900">
          {title}
        </h3>
      )}
      {children}
    </div>
  );
}
