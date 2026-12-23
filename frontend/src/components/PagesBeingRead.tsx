/**
 * The uploaded pages in miniature while the song is read: a band of light
 * passes down each page still being read, and a page that is done gets a tick.
 */
export function PagesBeingRead({
  thumbs,
  done,
  reading,
}: {
  thumbs: string[];
  /** How many pages, from the first, have been read. */
  done: number;
  /** Whether reading is going on now. */
  reading: boolean;
}) {
  if (thumbs.length === 0) return null;
  const count = thumbs.length;
  // Few pages are shown large; a long score still fits a phone in a few rows.
  const width = count <= 2 ? "w-32 sm:w-40" : count <= 6 ? "w-[5.5rem] sm:w-28" : "w-16 sm:w-20";

  const caption = !reading
    ? count === 1
      ? "The page has been read"
      : `All ${count} pages have been read`
    : done > 0
    ? `${done} of ${count} pages read`
    : count === 1
    ? "Reading the page"
    : `Reading ${count} pages`;

  return (
    <div className="mb-6">
      <ul className="flex flex-wrap gap-2.5 sm:gap-3">
        {thumbs.map((url, index) => {
          const isDone = !reading || index < done;
          return (
            <li
              key={url}
              className={`relative aspect-[3/4] overflow-hidden rounded border border-slate-300 bg-white ${width}`}
            >
              <img
                src={url}
                alt={`Page ${index + 1}`}
                className={`h-full w-full object-cover object-top transition-opacity duration-500 ${
                  isDone ? "" : "opacity-60"
                }`}
              />
              {!isDone && (
                <span
                  aria-hidden="true"
                  className="page-scan"
                  // Out of step with its neighbours, so the pages do not pulse as one.
                  style={{ animationDelay: `${-((index * 0.37) % 1.9)}s` }}
                />
              )}
              {isDone && (
                <span
                  aria-hidden="true"
                  className="absolute bottom-1 right-1 flex h-5 w-5 items-center justify-center rounded-full bg-slate-900 text-[11px] font-bold text-white"
                >
                  ✓
                </span>
              )}
            </li>
          );
        })}
      </ul>
      <p role="status" className="mt-3 text-sm font-semibold text-slate-900">
        {caption}
      </p>
    </div>
  );
}
