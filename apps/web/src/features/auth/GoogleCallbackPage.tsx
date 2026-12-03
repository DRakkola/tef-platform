import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { useAuth } from "./AuthContext";
import { authDestination, authPath } from "./authNavigation";
import { consumeGoogleReturnPath } from "./googleOAuth";
import type { UserProfile } from "./types";

export function GoogleCallbackPage() {
  const { search } = useLocation();
  const navigate = useNavigate();
  const { completeGoogleSignIn, isLoading } = useAuth();
  const callback = useRef<{
    returnTo: string | null;
    profile: Promise<UserProfile | null>;
  } | null>(null);

  useEffect(() => {
    if (isLoading) return;

    if (!callback.current) {
      const params = new URLSearchParams(search);
      const code = params.get("code");
      callback.current = {
        returnTo: consumeGoogleReturnPath(),
        profile:
          code && !params.has("error")
            ? completeGoogleSignIn(code).catch(() => null)
            : Promise.resolve(null),
      };
    }

    const { returnTo, profile } = callback.current;
    let active = true;
    void profile.then((user) => {
      if (!active) return;
      if (user) {
        navigate(authDestination(user, "login", returnTo), { replace: true });
      } else {
        navigate(authPath("login", returnTo), {
          replace: true,
          state: { googleSignInFailed: true },
        });
      }
    });

    return () => {
      active = false;
    };
  }, [completeGoogleSignIn, isLoading, navigate, search]);

  return (
    <main className="grid min-h-dvh place-items-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <CardContent>
          <p role="status" className="flex items-center justify-center gap-3">
            <Loader2
              className="size-4 motion-safe:animate-spin"
              aria-hidden="true"
            />
            Connexion avec Google…
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
