import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface FocusedSpeakingShellProps {
  topBar: ReactNode;
  reconnectBanner?: ReactNode;
  children: ReactNode;
  wide?: boolean;
}

export function FocusedSpeakingShell({
  topBar,
  reconnectBanner,
  children,
  wide,
}: FocusedSpeakingShellProps) {
  return (
    <div className="flex min-h-dvh flex-col bg-surface-muted text-foreground">
      <a
        href="#speaking-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-full focus:bg-card focus:p-3 focus:ring-2 focus:ring-ring"
      >
        Aller au contenu principal
      </a>
      <header className="sticky top-0 z-30 border-b bg-card">{topBar}</header>
      {reconnectBanner}
      <main
        id="speaking-content"
        tabIndex={-1}
        className={cn(
          "mx-auto flex w-full flex-1 scroll-mt-16 flex-col items-center justify-center gap-4 p-4 sm:p-6 lg:p-8",
          wide ? "max-w-7xl" : "max-w-4xl",
        )}
      >
        {children}
      </main>
    </div>
  );
}
