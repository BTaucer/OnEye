import { Button } from "./Button";

/** Error box with optional retry. Accepts anything with a message (ApiError). */
export function ErrorMessage({ error, onRetry }: { error: { message: string } | string; onRetry?: () => void }) {
  const msg = typeof error === "string" ? error : error.message;
  return (
    <div role="alert" className="card border-danger">
      <p className="font-semibold text-danger">
        <span aria-hidden="true">⚠ </span>
        {msg}
      </p>
      {onRetry && (
        <div className="mt-3">
          <Button variant="secondary" onClick={onRetry}>
            Pokušaj ponovno
          </Button>
        </div>
      )}
    </div>
  );
}
