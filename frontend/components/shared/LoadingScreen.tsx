/** Full-area spinner. `label` is announced to screen readers. */
export function LoadingScreen({ label = "Učitavanje…", fullScreen = true }: { label?: string; fullScreen?: boolean }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex flex-col items-center justify-center gap-4 ${fullScreen ? "min-h-dvh" : "min-h-48"}`}
    >
      <span
        aria-hidden="true"
        className="h-12 w-12 animate-spin rounded-full border-4 border-teal border-t-transparent"
      />
      <span className="text-muted">{label}</span>
    </div>
  );
}
