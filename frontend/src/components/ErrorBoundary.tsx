import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

/** Catches render-time errors so a component crash doesn't blank the whole app. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // In a real deployment this would report to an error tracker.
    console.error("Unhandled UI error", error, info);
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="flex h-full items-center justify-center p-8">
          <div className="max-w-md rounded border border-danger/30 bg-surface p-6 text-center">
            <p className="font-mono text-[11px] uppercase tracking-eyebrow text-danger">
              Unhandled error
            </p>
            <h2 className="mt-2 font-display text-lg font-semibold text-ink">Something went wrong</h2>
            <p className="mt-2 font-mono text-xs text-ink-soft">{this.state.message}</p>
            <button
              className="mt-4 rounded bg-ink px-4 py-2 font-mono text-sm font-medium text-surface transition hover:bg-ink/90"
              onClick={() => window.location.reload()}
            >
              Reload
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
