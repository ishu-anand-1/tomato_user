import React from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, Home, RefreshCw } from 'lucide-react';
import { BrandLogo } from '../ui/Primitives';

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo): void {
    console.error('Unhandled UI error:', error, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="hero-mesh flex min-h-screen flex-col items-center justify-center bg-ivory px-4 text-center text-ink">
          <div className="max-w-md rounded-3xl border border-line bg-white p-8 shadow-floating">
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#FDECEC] text-crimson">
              <AlertTriangle className="h-7 w-7" />
            </div>
            <h1 className="text-xl font-extrabold text-forest-dark">Something went wrong</h1>
            <p className="mt-2 text-sm text-ink-muted">
              An unexpected error occurred while rendering this view. Refresh the page or return home.
            </p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="btn-elastic cta-gradient inline-flex items-center gap-1.5 rounded-full px-5 py-2.5 text-xs font-extrabold text-white shadow-glow"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Reload Page
              </button>
              <a
                href="/"
                className="btn-elastic inline-flex items-center gap-1.5 rounded-full border border-line bg-cream px-5 py-2.5 text-xs font-bold text-forest-dark"
              >
                <Home className="h-3.5 w-3.5" /> Go Home
              </a>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export const NotFoundPage: React.FC = () => (
  <div className="hero-mesh flex min-h-screen flex-col items-center justify-center bg-ivory px-4 text-center text-ink">
    <div className="mb-8">
      <BrandLogo />
    </div>
    <div className="max-w-md rounded-3xl border border-line bg-white p-10 shadow-floating">
      <span className="font-display text-6xl font-extrabold text-forest">404</span>
      <h1 className="mt-2 text-xl font-extrabold text-forest-dark">Page not found</h1>
      <p className="mt-2 text-sm text-ink-muted">
        The page you are looking for does not exist or may have moved.
      </p>
      <Link
        to="/"
        className="btn-elastic cta-gradient mt-6 inline-flex items-center gap-1.5 rounded-full px-6 py-2.5 text-xs font-extrabold text-white shadow-glow"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Back to Home
      </Link>
    </div>
  </div>
);
