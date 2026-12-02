import { themeScheme, useAppliedTheme } from "@state/theme.store";
import { useAuthRefresh } from "@surfaces/auth/useAuthRefresh";
import { useBootAutoLogin } from "@surfaces/auth/useBootAutoLogin";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import type { PropsWithChildren } from "react";
import { Toaster } from "sonner";
import { ErrorBoundary } from "./error-boundary";

// Single QueryClient for the SPA. retry=2 / staleTime=5s preserves the
// previous default while we re-tune per surface in P1.
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 2,
      staleTime: 5_000,
      refetchOnWindowFocus: false,
    },
    mutations: {
      retry: 0,
    },
  },
});

// A toast is an overlay, so it takes the raised surface and the one overlay shadow
// (ADR-065 3.6). An error or a warning is marked by its border, in the fault or the
// attention role. A success toast stays neutral: "done" is not "checked against
// evidence", which is what the verified role means.
const TOAST_CLASSES = {
  toast: "rounded-lg border border-border bg-surface-raised text-ink shadow-overlay",
  description: "text-ink-muted",
  error: "border-fault",
  warning: "border-attention",
} as const;

function SessionSidecar() {
  // Mounts inside the QueryClient so useSynapseApi() can resolve. Returns
  // null but keeps the silent refresh timer alive, and runs boot access
  // (ADR-057): the console asks the gateway how to enter, never signs in itself.
  useAuthRefresh();
  useBootAutoLogin();
  return null;
}

export function AppProviders({ children }: PropsWithChildren) {
  // Keeps <html data-theme> on the resolved theme, following the OS while the
  // choice is "Match system"; the toaster takes the same light or dark polarity.
  const theme = useAppliedTheme();

  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <SessionSidecar />
        {children}
        <Toaster
          theme={themeScheme(theme)}
          closeButton
          position="top-right"
          toastOptions={{ duration: 5_000, classNames: TOAST_CLASSES }}
        />
        {import.meta.env.DEV && <ReactQueryDevtools buttonPosition="bottom-left" />}
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
