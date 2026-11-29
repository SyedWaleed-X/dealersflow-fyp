// Labelled text input. The hint and the error are wired with aria-describedby, and an error
// sets aria-invalid, so screen readers say what is wrong, not just that it is red.
type FieldProps = {
  id: string;
  label: string;
  hint?: string;
  error?: string;
} & React.InputHTMLAttributes<HTMLInputElement>;

export function Field({ id, label, hint, error, className = "", ...input }: FieldProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;
  return (
    <div className={`space-y-1.5 ${className}`}>
      <label htmlFor={id} className="micro-label block">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={`block min-h-10 w-full rounded-tile border bg-white/[0.04] px-3 py-2 text-sm text-text transition-colors duration-150 placeholder:text-muted/70 hover:bg-white/[0.06] ${
          error ? "border-rose/60" : "border-line-strong"
        }`}
        {...input}
      />
      {hint && (
        <p id={hintId} className="text-xs text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="text-xs text-rose">
          {error}
        </p>
      )}
    </div>
  );
}
