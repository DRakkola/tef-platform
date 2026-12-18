import { useRelease } from "@/core/useRelease";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronDown,
  CircleAlert,
  Eye,
  EyeOff,
  Loader2,
  MailCheck,
  Target,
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
const primaryAction = "public-primary min-h-12 rounded-full whitespace-normal";
const formTitle = "text-h2 sm:text-h2 font-extrabold!";
const modeTab = "min-h-11 whitespace-normal data-[state=active]:font-semibold";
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
  const isRegister = mode === "register";
  const search = new URLSearchParams(location.search);
  const release = useRelease(isRegister);
  const inviteRequired = release.data && release.data.stage !== "paid_launch";
  const invitationCode = search.get("invitation_code") || "";
  const [showPassword, setShowPassword] = useState(false);
  const [invitationOpen, setInvitationOpen] = useState(Boolean(invitationCode));
  const [serverError, setServerError] = useState<string | null>(() =>
    location.state?.googleSignInFailed === true ? googleSignInError : null,
  );
  const [verificationEmail, setVerificationEmail] = useState<string | null>(
    null,
  );
  const verificationTitle = useRef<HTMLHeadingElement>(null);
  const form = useForm<AuthFormValues>({
    resolver: zodResolver(authFormSchema(mode)),
    defaultValues: {
      email: "",
      password: "",
      targetLevel: "B2",
      invitationCode,
    },
  });
  const { data: googleEnabled } = useQuery({
    queryKey: ["auth", "google-enabled"],
    queryFn: ({ signal }) => isGoogleEnabled(signal),
    enabled:
      isSupabaseConfigured &&
      mode === "login" &&
      !isAuthenticated &&
      !verificationEmail,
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

  useEffect(() => {
    if (verificationEmail) verificationTitle.current?.focus();
  }, [verificationEmail]);

  const closeVerification = () => {
    setVerificationEmail(null);
    resend.reset();
  };

  const switchMode = (value: string) => {
    if (value !== "login" && value !== "register") return;
    setServerError(null);
    setShowPassword(false);
    form.clearErrors();
    navigate(authPath(value, returnTo), { replace: true });
  };
  const submit = form.handleSubmit(
    async (values) => {
      setServerError(null);
      try {
        if (mode === "login") {
          const profile = await login({
            email: values.email,
            password: values.password,
          });
          navigate(authDestination(profile, mode, returnTo), { replace: true });
        } else {
          if (inviteRequired && !values.invitationCode?.trim()) {
            setInvitationOpen(true);
            form.setError(
              "invitationCode",
              { message: "Saisissez le code reçu avec votre invitation." },
              { shouldFocus: true },
            );
            return;
          }
          const result = await createAccount({
            email: values.email,
            password: values.password,
            target_exam: "TEF Canada",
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
          error instanceof Error ? error.message : "Réessayez dans un instant.",
        );
      }
    },
    (invalidFields) => {
      if (invalidFields.invitationCode) setInvitationOpen(true);
    },
  );

  const title = hasDiagnostic
    ? "Votre diagnostic vous attend."
    : isRegister
      ? "Créer un compte"
      : "Se connecter";
  const description = hasDiagnostic
    ? "Accédez à votre résultat et à votre première activité recommandée."
    : isRegister
      ? "Fixez votre objectif pour commencer votre préparation au TEF Canada."
      : "Reprenez votre préparation au TEF Canada et retrouvez votre progression.";
  const formError =
    serverError ||
    (search.has("error")
      ? "Ce lien de confirmation n’est plus valide. Connectez-vous ou demandez un nouveau lien depuis l’étape de confirmation."
      : null);

  return (
    <div lang="fr" className="public-hero-surface min-h-dvh text-foreground">
      <header className="border-b border-border bg-background">
        <div className="mx-auto flex min-h-[var(--marketing-header)] max-w-[var(--marketing-container)] items-center justify-between gap-3 px-[var(--page-gutter)]">
          <PublicBrand />
          <Button asChild variant="ghost" className="min-h-11">
            <Link to="/">
              <ArrowLeft className="size-4" aria-hidden="true" />
              Accueil
            </Link>
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-lg px-4 py-6 sm:px-6 sm:py-10 lg:max-w-5xl lg:px-8 lg:py-14">
        <div className="grid overflow-hidden rounded-3xl border border-border bg-card shadow-xs lg:grid-cols-[2fr_3fr] lg:shadow-[var(--shadow-workspace)]">
          <Card className="min-w-0 rounded-none border-0 shadow-none lg:col-start-2 lg:row-start-1">
            {verificationEmail ? (
              <>
                <CardHeader className="gap-3 sm:p-8">
                  <span className="icon-box icon-box-lg icon-box-accent">
                    <MailCheck className="size-5" aria-hidden="true" />
                  </span>
                  <CardTitle
                    ref={verificationTitle}
                    as="h1"
                    tabIndex={-1}
                    className={formTitle}
                  >
                    Vérifiez votre courriel.
                  </CardTitle>
                  <CardDescription>
                    Un lien de confirmation a été demandé pour{" "}
                    <strong className="font-semibold break-all text-foreground">
                      {verificationEmail}
                    </strong>
                    . Ouvrez-le pour activer votre compte.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 sm:px-8 sm:pb-8">
                  {hasDiagnostic && (
                    <Alert role="note" className="bg-surface-muted">
                      <Check aria-hidden="true" />
                      <AlertTitle>Votre diagnostic reste sauvegardé</AlertTitle>
                      <AlertDescription>
                        Revenez dans ce navigateur après confirmation pour
                        retrouver vos résultats pendant la période de validité
                        de votre session invitée.
                      </AlertDescription>
                    </Alert>
                  )}
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    Si le message tarde à arriver, consultez vos courriels
                    indésirables ou demandez un nouveau lien.
                  </p>
                  {resend.isError && (
                    <Alert variant="destructive">
                      <CircleAlert aria-hidden="true" />
                      <AlertTitle>Envoi interrompu</AlertTitle>
                      <AlertDescription>
                        {resend.error.message}
                      </AlertDescription>
                    </Alert>
                  )}
                  {resend.isSuccess && (
                    <Alert variant="success" role="status">
                      <Check aria-hidden="true" />
                      <AlertTitle>Lien de confirmation</AlertTitle>
                      <AlertDescription>
                        Un nouveau lien de confirmation a été demandé.
                      </AlertDescription>
                    </Alert>
                  )}
                </CardContent>
                <CardFooter className="flex-col items-stretch gap-2 sm:px-8 sm:pb-8">
                  <Button asChild className={primaryAction}>
                    <Link
                      to={authPath("login", returnTo || "/diagnostic")}
                      onClick={closeVerification}
                    >
                      J’ai confirmé, me connecter
                    </Link>
                  </Button>
                  <Button
                    variant="outline"
                    className="min-h-11 rounded-full"
                    disabled={resend.isPending || resend.isSuccess}
                    onClick={() => resend.mutate()}
                  >
                    {resend.isPending ? "Envoi en cours…" : "Renvoyer le lien"}
                  </Button>
                  <Button
                    variant="ghost"
                    className="min-h-11 whitespace-normal"
                    onClick={closeVerification}
                  >
                    Modifier mon adresse courriel
                  </Button>
                </CardFooter>
              </>
            ) : (
              <>
                <CardHeader className="gap-2 sm:p-8">
                  {hasDiagnostic && (
                    <Badge className="mb-1 w-fit gap-1.5 bg-accent text-accent-foreground">
                      <Check className="size-3.5" aria-hidden="true" />
                      Diagnostic sauvegardé
                    </Badge>
                  )}
                  <CardTitle as="h1" className={formTitle}>
                    {title}
                  </CardTitle>
                  <CardDescription>{description}</CardDescription>
                </CardHeader>
                <CardContent className="sm:px-8 sm:pb-6">
                  <Tabs
                    value={mode}
                    onValueChange={switchMode}
                    activationMode="manual"
                  >
                    <TabsList
                      aria-label="Accès au compte"
                      className="grid h-auto w-full grid-cols-2"
                    >
                      <TabsTrigger
                        value="login"
                        disabled={pending}
                        className={modeTab}
                      >
                        Connexion
                      </TabsTrigger>
                      <TabsTrigger
                        value="register"
                        disabled={pending}
                        className={modeTab}
                      >
                        Créer un compte
                      </TabsTrigger>
                    </TabsList>
                    <TabsContent value={mode} className="mt-5">
                      <form noValidate onSubmit={submit} className="space-y-4">
                        {formError && (
                          <Alert variant="destructive">
                            <CircleAlert aria-hidden="true" />
                            <AlertTitle>
                              {isRegister
                                ? "Inscription interrompue"
                                : "Connexion interrompue"}
                            </AlertTitle>
                            <AlertDescription>{formError}</AlertDescription>
                          </Alert>
                        )}
                        {!isRegister && googleEnabled && (
                          <div className="space-y-4">
                            <Button
                              type="button"
                              variant="outline"
                              className="min-h-12 w-full gap-3 rounded-full border-input bg-card whitespace-normal"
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
                        <div className="grid gap-2">
                          <Label htmlFor="auth-email">Adresse courriel</Label>
                          <Input
                            id="auth-email"
                            type="email"
                            autoComplete={isRegister ? "email" : "username"}
                            placeholder="vous@exemple.com"
                            className="text-base"
                            required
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
                        <div className="grid gap-2">
                          <Label htmlFor="auth-password">Mot de passe</Label>
                          <div className="relative">
                            <Input
                              id="auth-password"
                              type={showPassword ? "text" : "password"}
                              autoComplete={
                                isRegister ? "new-password" : "current-password"
                              }
                              className="pr-12 text-base"
                              required
                              disabled={pending}
                              aria-invalid={Boolean(errors.password)}
                              aria-describedby={
                                errors.password
                                  ? "auth-password-error"
                                  : isRegister
                                    ? "auth-password-hint"
                                    : undefined
                              }
                              {...form.register("password")}
                            />
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              className="absolute top-px right-px h-[calc(100%-2px)] w-11"
                              aria-label={
                                showPassword
                                  ? "Masquer le mot de passe"
                                  : "Afficher le mot de passe"
                              }
                              disabled={pending}
                              onClick={() =>
                                setShowPassword((previous) => !previous)
                              }
                            >
                              {showPassword ? (
                                <EyeOff aria-hidden="true" />
                              ) : (
                                <Eye aria-hidden="true" />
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
                          ) : isRegister ? (
                            <p
                              id="auth-password-hint"
                              className="text-xs text-muted-foreground"
                            >
                              Utilisez entre 12 et 128 caractères.
                            </p>
                          ) : null}
                        </div>
                        {isRegister && (
                          <>
                            <div className="grid gap-2">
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
                                      ref={field.ref}
                                      id="auth-target"
                                      className="min-h-11"
                                      aria-describedby="auth-target-hint"
                                    >
                                      <SelectValue />
                                    </SelectTrigger>
                                    <SelectContent>
                                      <SelectGroup>
                                        <SelectLabel>Niveau cible</SelectLabel>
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
                              <p
                                id="auth-target-hint"
                                className="text-xs leading-relaxed text-muted-foreground"
                              >
                                Choisissez le niveau que vous souhaitez
                                atteindre.
                              </p>
                            </div>
                            <Collapsible
                              open={Boolean(inviteRequired || invitationOpen)}
                              onOpenChange={setInvitationOpen}
                            >
                              <CollapsibleTrigger asChild>
                                <Button
                                  type="button"
                                  variant="ghost"
                                  className="group min-h-11 gap-2 px-2 text-primary"
                                  disabled={pending}
                                >
                                  <ChevronDown
                                    className="size-4 transition-transform group-data-[state=open]:rotate-180 motion-reduce:transition-none"
                                    aria-hidden="true"
                                  />
                                  {inviteRequired
                                    ? "Inscription sur invitation"
                                    : "J’ai un code d’invitation"}
                                </Button>
                              </CollapsibleTrigger>
                              <CollapsibleContent className="grid gap-2 pt-2">
                                <Label htmlFor="auth-invitation">
                                  Code d’invitation
                                </Label>
                                <Input
                                  id="auth-invitation"
                                  aria-required={Boolean(inviteRequired)}
                                  className="text-base"
                                  disabled={pending}
                                  autoComplete="off"
                                  aria-invalid={Boolean(errors.invitationCode)}
                                  aria-describedby={
                                    errors.invitationCode
                                      ? "auth-invitation-error"
                                      : undefined
                                  }
                                  {...form.register("invitationCode")}
                                />
                                {errors.invitationCode && (
                                  <p
                                    id="auth-invitation-error"
                                    role="alert"
                                    className="text-xs text-destructive"
                                  >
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
                                className="size-4 motion-safe:animate-spin"
                                aria-hidden="true"
                              />
                              {isRegister
                                ? "Création du compte…"
                                : "Connexion…"}
                            </>
                          ) : (
                            <>
                              {isRegister ? "Créer mon compte" : "Se connecter"}
                              <ArrowRight
                                className="size-4"
                                aria-hidden="true"
                              />
                            </>
                          )}
                        </Button>
                      </form>
                    </TabsContent>
                  </Tabs>
                </CardContent>
                <CardFooter className="flex-col items-stretch text-center sm:px-8 sm:pb-8">
                  <Separator />
                  {hasDiagnostic ? (
                    <p className="pt-2 text-xs leading-relaxed text-muted-foreground">
                      Après connexion, vous retrouvez directement vos résultats.
                      Vous n’avez pas à refaire le test.
                    </p>
                  ) : (
                    <Button
                      asChild
                      variant="ghost"
                      className="min-h-11 text-primary"
                    >
                      <Link to="/diagnostic">
                        Essayer le diagnostic sans compte
                      </Link>
                    </Button>
                  )}
                </CardFooter>
              </>
            )}
          </Card>
          <aside
            aria-labelledby="auth-journey-title"
            className="hidden flex-col justify-center gap-6 bg-[image:var(--feature-gradient)] p-8 text-[var(--feature-foreground)] lg:col-start-1 lg:row-start-1 lg:flex xl:p-10"
          >
            <span className="icon-box icon-box-lg border border-[var(--feature-border)] bg-[var(--feature-inset)]">
              <Target className="size-5" aria-hidden="true" />
            </span>
            <div className="space-y-3">
              <h2
                id="auth-journey-title"
                className="text-h2 font-extrabold! text-balance uppercase"
              >
                {hasDiagnostic
                  ? "Reprenez votre parcours"
                  : "Préparez le TEF Canada"}
              </h2>
              <p className="text-sm leading-relaxed text-[var(--feature-muted-foreground)]">
                {hasDiagnostic
                  ? "Retrouvez votre estimation en lecture et commencez l’exercice qui vous est recommandé."
                  : "Situez votre niveau estimé en lecture, puis entraînez-vous sur les compétences à renforcer."}
              </p>
            </div>
            <Separator className="bg-[var(--feature-border)]" />
            <PublicJourneySteps
              current={hasDiagnostic ? "account" : "diagnostic"}
              className="sm:grid-cols-1 [&_li>span:first-child]:border [&_li>span:first-child]:border-[var(--feature-border)] [&_li>span:first-child]:bg-[var(--feature-inset)] [&_li>span:first-child]:text-inherit [&_li>span:last-child>span:last-child]:text-[var(--feature-muted-foreground)] [&_li[aria-current=step]>span:first-child]:bg-[image:var(--brand-gradient)]"
            />
          </aside>
        </div>
      </main>
    </div>
  );
}
