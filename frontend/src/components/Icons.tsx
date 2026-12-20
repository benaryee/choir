// The few pictures the app uses, drawn in the colour of the text around them.

type Props = { className?: string };

const svg = (path: React.ReactNode) =>
  function Icon({ className = "h-5 w-5" }: Props) {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true" className={className} fill="currentColor">
        {path}
      </svg>
    );
  };

export const PlayIcon = svg(<path d="M8 5.5v13a1 1 0 0 0 1.5.86l11-6.5a1 1 0 0 0 0-1.72l-11-6.5A1 1 0 0 0 8 5.5Z" />);

export const PauseIcon = svg(
  <>
    <rect x="6" y="5" width="4.5" height="14" rx="1" />
    <rect x="13.5" y="5" width="4.5" height="14" rx="1" />
  </>
);

export const RestartIcon = svg(
  <>
    <rect x="5" y="5" width="3" height="14" rx="1" />
    <path d="M20 6.2v11.6a1 1 0 0 1-1.54.84l-9-5.8a1 1 0 0 1 0-1.68l9-5.8A1 1 0 0 1 20 6.2Z" />
  </>
);
