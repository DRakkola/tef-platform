import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Eye,
  EyeOff,
  MailCheck,
  Check,
  Loader2,
} from "lucide-react";
import { useAuth } from "./AuthContext";
import { EmailConfirmationRequiredError } from "./authErrors";
import {
  authDestination,
  authPath,
  authReturnPath,
  isDiagnosticResultPath,
  type AuthMode,
} from "./authNavigation";
import { authFormSchema, type AuthFormValues } from "./authSchemas";
import {
  isGoogleEnabled,
  isSupabaseConfigured,
  startGoogleSignIn,
} from "./googleOAuth";
import { supabase } from "@/core/supabase";
import { PublicBrand } from "@/components/layout/PublicBrand";
import { PublicJourneySteps } from "@/components/layout/PublicJourneySteps";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectGroup,
  SelectLabel,
  SelectItem,
} from "@/components/ui/select";
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";

export interface LoginPageProps {
  initialTab?: AuthMode;
}
const primaryAction =
  "min-h-11 bg-foreground text-background hover:bg-foreground/90";
const googleSignInError =
  "La connexion avec Google n’a pas abouti. Réessayez ou utilisez votre adresse courriel.";

export function LoginPage({ initialTab = "login" }: LoginPageProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const { login, register: createAccount, isAuthenticated, user } = useAuth();
  const mode =
    location.pathname === "/register"
      ? "register"
      : location.pathname === "/login"
        ? "login"
        : initialTab;
  const returnTo = authReturnPath(location.state, location.search);
  const hasDiagnostic = isDiagnosticResultPath(returnTo);
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(() =>
    location.state?.googleSignInFailed === true ? googleSignInError : null,
  );
  const [verificationEmail, setVerificationEmail] = useState<string | null>(
    null,
  );
  const form = useForm<AuthFormValues>({
    resolver: zodResolver(authFormSchema(mode)),
    defaultValues: {
      email: "",
      password: "",
      targetExam: "TEF Canada",
      targetLevel: "B2",
      invitationCode:
        new URLSearchParams(location.search).get("invitation_code") || "",
    },
  });
  const { data: googleEnabled } = useQuery({
    queryKey: ["auth", "google-enabled"],
    queryFn: ({ signal }) => isGoogleEnabled(signal),
    enabled:
      isSupabaseConfigured && mode === "login" && !isAuthenticated && !verificationEmail,
    staleTime: 5 * 60_000,
    retry: false,
  });
  const googleSignIn = useMutation({
    mutationFn: () => startGoogleSignIn(returnTo),
    onMutate: () => setServerError(null),
    onSuccess: (url) => window.location.assign(url),
    onError: () => setServerError(googleSignInError),
  });
  const formPending = form.formState.isSubmitting;
  const pending = formPending || googleSignIn.isPending;
  const errors = form.formState.errors;
  const confirmationUrl = () =>
    new URL(
      authPath("login", returnTo || "/diagnostic"),
      window.location.origin,
    ).href;
  const resend = useMutation({
    mutationFn: async () => {
      if (!verificationEmail) return;
      const { error } = await supabase.auth.resend({
        type: "signup",
        email: verificationEmail,
        options: { emailRedirectTo: confirmationUrl() },
      });
      if (error)
        throw new Error(
          "L’envoi n’a pas abouti. Patientez un moment avant de réessayer.",
        );
    },
  });

  useEffect(() => {
    if (isAuthenticated && user && !pending)
      navigate(authDestination(user, mode, returnTo), { replace: true });
  }, [isAuthenticated, user, pending, mode, returnTo, navigate]);

  const switchMode = (value: string) => {
    if (value !== "login" && value !== "register") return;
    setServerError(null);
    form.clearErrors();
    navigate(authPath(value, returnTo), { replace: true });
  };
  const submit = form.handleSubmit(async (values) => {
    setServerError(null);
    try {
      if (mode === "login") {
        const profile = await login({
          email: values.email,
          password: values.password,
        });
        navigate(authDestination(profile, mode, returnTo), { replace: true });
      } else {
        const result = await createAccount({
          email: values.email,
          password: values.password,
          target_exam: values.targetExam,
          target_level: values.targetLevel,
          invitation_code: values.invitationCode || undefined,
          email_redirect_to: confirmationUrl(),
        });
        if (result.status === "verification_required") {
          setVerificationEmail(result.email);
          form.resetField("password");
          return;
        }
        navigate(authDestination(result.user, mode, returnTo), {
          replace: true,
        });
      }
    } catch (error) {
      if (error instanceof EmailConfirmationRequiredError) {
        setVerificationEmail(error.email);
        form.resetField("password");
        return;
      }
      setServerError(
        error instanceof Error
          ? error.message
          : "La connexion n’a pas abouti. Réessayez dans un instant.",
      );
    }
  });

  return (
    <div className="min-h-dvh bg-background text-foreground">
      <header className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-5 sm:px-6">
        <PublicBrand />
        <Button asChild variant="ghost" className="min-h-11">
          <Link to="/">Accueil</Link>
        </Button>
      </header>
      <main className="mx-auto grid max-w-5xl items-start gap-12 px-4 py-8 sm:px-6 sm:py-14 lg:grid-cols-2 lg:gap-16">
        <aside
          className="hidden space-y-7 lg:block"
          aria-label="Votre parcours de préparation"
        >
          <Badge variant="secondary">
            {hasDiagnostic
              ? "Votre premier pas est fait"
              : "Votre préparation, étape par étape"}
          </Badge>
          <h2 className="max-w-sm text-3xl leading-tight font-semibold tracking-tight">
            {hasDiagnostic
              ? "Votre diagnostic est terminé. Retrouvez vos résultats."
              : "Un espace pour donner du sens à votre pratique."}
          </h2>
          <p className="max-w-sm leading-relaxed text-muted-foreground">
            {hasDiagnostic
              ? "Votre compte vous permet de retrouver ce premier repère en lecture et de commencer l’activité recommandée."
              : "Commencez par situer votre niveau estimé en lecture. Retrouvez ensuite vos priorités et votre progression."}
          </p>
          <PublicJourneySteps
            current={hasDiagnostic ? "account" : "diagnostic"}
            className="sm:grid-cols-1"
          />
          {!hasDiagnostic && (
            <Button asChild variant="outline" className="min-h-11">
              <Link to="/diagnostic">
                Essayer le diagnostic sans compte
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>
            </Button>
          )}
        </aside>
        <Card className="w-full rounded-2xl border-0 shadow-sm">
          {verificationEmail ? (
            <>
              <CardHeader className="space-y-3">
                <MailCheck className="size-7" aria-hidden="true" />
                <CardTitle
                  role="heading"
                  aria-level={1}
                  className="text-2xl font-semibold leading-snug sm:text-2xl"
                >
                  Vérifiez votre courriel.
                </CardTitle>
                <CardDescription className="leading-relaxed">
                  Un lien de confirmation a été demandé pour {verificationEmail}
                  . Ouvrez-le pour activer votre compte et continuer.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {hasDiagnostic && (
                  <Alert>
                    <AlertTitle>Votre diagnostic reste sauvegardé</AlertTitle>
                    <AlertDescription>
                      Revenez dans ce navigateur après confirmation pour
                      retrouver vos résultats. La session invitée reste
                      accessible pendant sa période de validité.
                    </AlertDescription>
                  </Alert>
                )}
                <p className="text-sm leading-relaxed text-muted-foreground">
                  Consultez aussi votre dossier de courriels indésirables. Si
                  vous avez déjà confirmé votre adresse, connectez-vous.
                </p>
                {resend.isError && (
                  <Alert variant="destructive">
                    <AlertTitle>Envoi interrompu</AlertTitle>
                    <AlertDescription>{resend.error.message}</AlertDescription>
                  </Alert>
                )}
                {resend.isSuccess && (
                  <p role="status" className="text-sm">
                    Un nouveau lien de confirmation a été demandé.
                  </p>
                )}
              </CardContent>
              <CardFooter className="flex flex-col items-stretch gap-3">
                <Button asChild className={primaryAction}>
                  <Link
                    to={authPath("login", returnTo || "/diagnostic")}
                    onClick={() => {
                      setVerificationEmail(null);
                      resend.reset();
                    }}
                  >
                    J’ai confirmé, me connecter
                  </Link>
                </Button>
                <Button
                  variant="outline"
                  className="min-h-11"
                  disabled={resend.isPending || resend.isSuccess}
                  onClick={() => resend.mutate()}
                >
                  {resend.isPending ? "Envoi en cours…" : "Renvoyer le lien"}
                </Button>
                <Button
                  variant="ghost"
                  className="min-h-11"
                  onClick={() => {
                    setVerificationEmail(null);
                    resend.reset();
                  }}
                >
                  Modifier mon adresse courriel
                </Button>
              </CardFooter>
            </>
          ) : (
            <>
              <CardHeader className="space-y-3">
                {hasDiagnostic && (
                  <Badge variant="secondary" className="w-fit gap-1.5">
                    <Check className="size-3.5" aria-hidden="true" />
                    Diagnostic sauvegardé
                  </Badge>
                )}
                <CardTitle
                  role="heading"
                  aria-level={1}
                  className="text-2xl font-semibold leading-snug sm:text-2xl"
                >
                  {hasDiagnostic
                    ? "Votre diagnostic vous attend."
                    : mode === "register"
                      ? "Un compte pour la suite."
                      : "Retrouvez votre préparation."}
                </CardTitle>
                <CardDescription className="leading-relaxed">
                  {hasDiagnostic
                    ? "Créez votre compte gratuit ou connectez-vous pour découvrir votre résultat et votre première activité."
                    : mode === "register"
                      ? "Créez votre compte, puis commencez votre diagnostic de lecture à votre rythme."
                      : "Connectez-vous pour reprendre votre parcours et retrouver votre progression."}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Tabs value={mode} onValueChange={switchMode}>
                  <TabsList className="grid min-h-11 w-full grid-cols-2">
                    <TabsTrigger
                      value="login"
                      disabled={pending}
                      className="min-h-11"
                    >
                      Connexion
                    </TabsTrigger>
                    <TabsTrigger
                      value="register"
                      disabled={pending}
                      className="min-h-11"
                    >
                      Créer un compte
                    </TabsTrigger>
                  </TabsList>
                  <TabsContent value={mode} className="pt-5">
                    <form noValidate onSubmit={submit} className="space-y-5">
                      {(serverError ||
                        new URLSearchParams(location.search).has("error")) && (
                        <Alert variant="destructive">
                          <AlertTitle>Nous n’avons pas pu continuer</AlertTitle>
                          <AlertDescription>
                            {serverError ||
                              "Ce lien de confirmation n’est plus valide. Connectez-vous ou demandez un nouveau lien depuis l’étape de confirmation."}
                          </AlertDescription>
                        </Alert>
                      )}
                      {mode === "login" && googleEnabled && (
                        <div className="space-y-4">
                          <Button
                            type="button"
                            variant="outline"
                            className="min-h-11 w-full gap-3 rounded-lg"
                            disabled={pending}
                            onClick={() => googleSignIn.mutate()}
                          >
                            {googleSignIn.isPending ? (
                              <Loader2
                                className="size-4 motion-safe:animate-spin"
                                aria-hidden="true"
                              />
                            ) : (
                              <img
                                src="/google-sign-in.svg"
                                alt=""
                                className="size-[18px]"
                              />
                            )}
                            {googleSignIn.isPending
                              ? "Redirection vers Google…"
                              : "Continuer avec Google"}
                          </Button>
                          <div className="flex items-center gap-3 text-xs text-muted-foreground">
                            <Separator className="flex-1" />
                            <span>ou avec votre courriel</span>
                            <Separator className="flex-1" />
                          </div>
                        </div>
                      )}
                      <div className="space-y-2">
                        <Label htmlFor="auth-email">Adresse courriel</Label>
                        <Input
                          id="auth-email"
                          type="email"
                          autoComplete="email"
                          placeholder="candidat@exemple.com"
                          className="min-h-11"
                          disabled={pending}
                          aria-invalid={Boolean(errors.email)}
                          aria-describedby={
                            errors.email ? "auth-email-error" : undefined
                          }
                          {...form.register("email")}
                        />
                        {errors.email && (
                          <p
                            id="auth-email-error"
                            className="text-xs text-destructive"
                          >
                            {errors.email.message}
                          </p>
                        )}
                      </div>
                      <div className="space-y-2">
                        <Label htmlFor="auth-password">Mot de passe</Label>
                        <div className="relative">
                          <Input
                            id="auth-password"
                            type={showPassword ? "text" : "password"}
                            autoComplete={
                              mode === "login"
                                ? "current-password"
                                : "new-password"
                            }
                            placeholder={
                              mode === "register"
                                ? "Minimum 12 caractères"
                                : "••••••••••••"
                            }
                            className="min-h-11 pr-12"
                            disabled={pending}
                            aria-invalid={Boolean(errors.password)}
                            aria-describedby={
                              errors.password
                                ? "auth-password-error"
                                : mode === "register"
                                  ? "auth-password-hint"
                                  : undefined
                            }
                            {...form.register("password")}
                          />
                          <Button
                            type="button"
                            variant="ghost"
                            className="absolute top-0 right-0 size-11 p-0"
                            aria-label={
                              showPassword
                                ? "Masquer le mot de passe"
                                : "Afficher le mot de passe"
                            }
                            aria-pressed={showPassword}
                            disabled={pending}
                            onClick={() =>
                              setShowPassword((previous) => !previous)
                            }
                          >
                            {showPassword ? (
                              <EyeOff className="size-4" />
                            ) : (
                              <Eye className="size-4" />
                            )}
                          </Button>
                        </div>
                        {errors.password ? (
                          <p
                            id="auth-password-error"
                            className="text-xs text-destructive"
                          >
                            {errors.password.message}
                          </p>
                        ) : (
                          mode === "register" && (
                            <p
                              id="auth-password-hint"
                              className="text-xs text-muted-foreground"
                            >
                              Utilisez entre 12 et 128 caractères.
                            </p>
                          )
                        )}
                      </div>
                      {mode === "register" && (
                        <>
                          <div className="grid gap-4 sm:grid-cols-2">
                            <div className="space-y-2">
                              <Label htmlFor="auth-exam">Épreuve visée</Label>
                              <Controller
                                name="targetExam"
                                control={form.control}
                                render={({ field }) => (
                                  <Select
                                    value={field.value}
                                    onValueChange={field.onChange}
                                    disabled={pending}
                                  >
                                    <SelectTrigger
                                      id="auth-exam"
                                      className="min-h-11 w-full"
                                    >
                                      <SelectValue />
                                    </SelectTrigger>
                                    <SelectContent>
                                      <SelectGroup>
                                        <SelectLabel>Épreuve</SelectLabel>
                                        <SelectItem value="TEF Canada">
                                          TEF Canada
                                        </SelectItem>
                                        <SelectItem value="TEF IRN">
                                          TEF IRN
                                        </SelectItem>
                                      </SelectGroup>
                                    </SelectContent>
                                  </Select>
                                )}
                              />
                            </div>
                            <div className="space-y-2">
                              <Label htmlFor="auth-target">Niveau cible</Label>
                              <Controller
                                name="targetLevel"
                                control={form.control}
                                render={({ field }) => (
                                  <Select
                                    value={field.value}
                                    onValueChange={field.onChange}
                                    disabled={pending}
                                  >
                                    <SelectTrigger
                                      id="auth-target"
                                      className="min-h-11 w-full"
                                    >
                                      <SelectValue />
                                    </SelectTrigger>
                                    <SelectContent>
                                      <SelectGroup>
                                        <SelectLabel>
                                          Votre objectif
                                        </SelectLabel>
                                        <SelectItem value="B1">
                                          Niveau B1
                                        </SelectItem>
                                        <SelectItem value="B2">
                                          Niveau B2
                                        </SelectItem>
                                        <SelectItem value="C1">
                                          Niveau C1
                                        </SelectItem>
                                      </SelectGroup>
                                    </SelectContent>
                                  </Select>
                                )}
                              />
                            </div>
                          </div>
                          <p className="text-xs leading-relaxed text-muted-foreground">
                            Le niveau cible est votre objectif, pas votre niveau
                            actuel. Le diagnostic donne un premier repère en
                            lecture.
                          </p>
                          <Collapsible
                            defaultOpen={Boolean(
                              form.getValues("invitationCode"),
                            )}
                          >
                            <CollapsibleTrigger asChild>
                              <Button
                                variant="ghost"
                                className="min-h-11 px-0 text-sm"
                                disabled={pending}
                              >
                                J’ai un code d’invitation
                              </Button>
                            </CollapsibleTrigger>
                            <CollapsibleContent className="space-y-2 pt-2">
                              <Label htmlFor="auth-invitation">
                                Code d’invitation
                              </Label>
                              <Input
                                id="auth-invitation"
                                className="min-h-11"
                                disabled={pending}
                                autoComplete="off"
                                aria-invalid={Boolean(errors.invitationCode)}
                                {...form.register("invitationCode")}
                              />
                              {errors.invitationCode && (
                                <p className="text-xs text-destructive">
                                  {errors.invitationCode.message}
                                </p>
                              )}
                            </CollapsibleContent>
                          </Collapsible>
                        </>
                      )}
                      <Button
                        type="submit"
                        disabled={pending}
                        className={`${primaryAction} w-full gap-2`}
                      >
                        {formPending ? (
                          <>
                            <Loader2
                              className="size-4 animate-spin"
                              aria-hidden="true"
                            />
                            {mode === "login"
                              ? "Connexion…"
                              : "Création du compte…"}
                          </>
                        ) : (
                          <>
                            {mode === "login"
                              ? "Se connecter"
                              : "Créer mon compte"}
                            <ArrowRight className="size-4" aria-hidden="true" />
                          </>
                        )}
                      </Button>
                      {hasDiagnostic && (
                        <p className="text-center text-xs leading-relaxed text-muted-foreground">
                          Après connexion, vous retrouvez directement vos
                          résultats. Vous n’avez pas à refaire le test.
                        </p>
                      )}
                    </form>
                  </TabsContent>
                </Tabs>
              </CardContent>
              <CardFooter className="flex flex-col items-stretch gap-2 text-center">
                <CardDescription className="text-xs leading-relaxed">
                  Les niveaux affichés sont des estimations internes, sans
                  valeur de certification officielle.
                </CardDescription>
                {!hasDiagnostic && (
                  <Button asChild variant="ghost" className="min-h-11">
                    <Link to="/diagnostic">Commencer sans compte</Link>
                  </Button>
                )}
              </CardFooter>
            </>
          )}
        </Card>
      </main>
    </div>
  );
}
