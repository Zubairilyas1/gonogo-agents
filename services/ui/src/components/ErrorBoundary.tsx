import { Component, type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

/** Resilient React Error Boundary so unexpected render errors never cause a white screen. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo) {
    // Captured in state for graceful recovery UI.
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="grid min-h-screen place-items-center bg-[var(--bg-canvas)] p-6">
        <div className="surface-card grid w-full max-w-md gap-4 p-7" role="alert">
          <p className="eyebrow">Unexpected error</p>
          <h2>Something went wrong</h2>
          <p className="text-sm text-[var(--text-secondary)]">
            {this.state.error.message || "The interface hit an unexpected error."}
          </p>
          <div className="flex gap-3 pt-1">
            <button
              type="button"
              className="btn-primary"
              onClick={() => this.setState({ error: null })}
            >
              Try again
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => window.location.reload()}
            >
              Reload app
            </button>
          </div>
        </div>
      </div>
    );
  }
}
