// The bento card: glass surface, mono micro-label title with an icon, optional right slot
// (usually a Badge). Extra props (data-*, aria-*) go straight to the <article>.
type IconType = React.ComponentType<{ className?: string }>;

type CardProps = {
  icon?: IconType;
  title?: string;
  right?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
} & Omit<React.HTMLAttributes<HTMLElement>, "title">;

export function Card({ icon: Icon, title, right, className = "", children, ...rest }: CardProps) {
  return (
    <article className={`glass glow-edge animate-rise p-5 md:p-6 ${className}`} {...rest}>
      {(title || right) && (
        <header className="mb-4 flex items-center justify-between gap-3">
          {title && (
            <h2 className="micro-label flex items-center gap-2">
              {Icon && <Icon className="size-4 text-mint" />}
              {title}
            </h2>
          )}
          {right}
        </header>
      )}
      {children}
    </article>
  );
}

/** A small framed tile inside a card, for one fact. */
export function Tile({ className = "", children }: { className?: string; children: React.ReactNode }) {
  return (
    <div className={`rounded-tile border border-line bg-white/[0.03] px-3 py-3 ${className}`}>
      {children}
    </div>
  );
}
