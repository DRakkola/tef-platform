import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import {
  Users,
  CreditCard,
  Target,
  EllipsisVertical,
  UserPlus,
  Search,
  Check,
  Pause,
} from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Input } from "@/components/ui/input";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import {
  AlertDialog,
  AlertDialogContent,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogAction,
  AlertDialogCancel,
} from "@/components/ui/alert-dialog";
import {
  dateLabel,
  planName,
  stages,
  type State,
  usd,
  useAction,
  useData,
} from "./data";
import {
  Stats,
  Pair,
  Choice,
  Field,
  Feedback,
  Grid,
  Notice,
  Pager,
  Panel,
} from "./shared";
const features = {
  ai: "Toute l’IA",
  ai_writing: "Correction écrite",
  ai_speaking: "Expression orale",
  generation: "Génération de contenus",
  checkout: "Paiements",
};
const labels = {
  suspend: "Suspendre le compte",
  restore: "Réactiver le compte",
  pause: "Suspendre l’IA",
  resume: "Réactiver l’IA",
};
const directory = z.object({
  total: z.number(),
  items: z.array(
    z.object({
      id: z.string(),
      email: z.string(),
      active: z.boolean(),
      paused: z.boolean(),
      plan: z.string(),
      mode: z.string(),
      renews: z.string().nullable(),
      usd: z.coerce.number(),
      invited: z.boolean(),
      cohort: z.string().nullable(),
    }),
  ),
});
const history = z.object({
  history: z.array(
    z.tuple([z.string(), z.string(), z.string(), z.string(), z.string()]),
  ),
  balances: z.record(
    z.string(),
    z.object({
      remaining: z.number().nullable(),
      included_limit: z.number().nullable(),
      pack_remaining: z.number(),
      referral_remaining: z.number(),
      reset_at: z.string().nullable(),
    }),
  ),
});
const invites = z.array(
  z.object({
    id: z.string(),
    token_prefix: z.string(),
    cohort_name: z.string().nullable(),
    used_count: z.number(),
    max_uses: z.number(),
    expires_at: z.string(),
    is_revoked: z.boolean(),
  }),
);
const cohorts = z.array(z.object({ id: z.string(), name: z.string() }));
type Confirmation = { title: string; message: string; run: () => void };
function Confirm({
  value,
  close,
}: {
  value?: Confirmation;
  close: () => void;
}) {
  return (
    <AlertDialog
      open={!!value}
      onOpenChange={(open) => {
        if (!open) close();
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{value?.title}</AlertDialogTitle>
          <AlertDialogDescription>{value?.message}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Retour</AlertDialogCancel>
          <AlertDialogAction onClick={() => value?.run()}>
            Confirmer
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
export function Settings({
  state,
  services = false,
}: {
  state: State;
  services?: boolean;
}) {
  const [phase, setPhase] = useState(state.stage);
  const [live, setLive] = useState(state.live);
  const [target, setTarget] = useState(String(state.target ?? ""));
  const [paused, setPaused] = useState(state.paused);
  const [value, confirm] = useState<Confirmation>();
  const action = useAction();
  const save = () =>
    confirm({
      title: "Appliquer ces réglages ?",
      message:
        stages[phase] +
        " · " +
        (live ? "Stripe réel" : "Stripe test") +
        " · " +
        (target ? usd(target) : "Sans objectif") +
        ". " +
        (live && !state.live
          ? "Les abonnements simulés vont expirer. Les données historiques seront conservées."
          : "Les changements s’appliquent aux prochaines opérations.") +
        (phase !== state.stage ? " Le changement de phase est définitif." : ""),
      run: () =>
        action.mutate({
          path: "/release",
          method: "PUT",
          body: {
            revision: state.revision,
            stage: phase,
            live,
            target: target ? Number(target) : null,
            paused,
          },
        }),
    });
  const choices = Object.entries(stages).slice(
    Object.keys(stages).indexOf(state.stage),
    Object.keys(stages).indexOf(state.stage) + 2,
  );
  return (
    <Panel
      title={
        services ? "Disponibilité des fonctionnalités" : "Phase et paiements"
      }
      hint={
        services
          ? "Les pauses persistent après redémarrage. Les opérations déjà envoyées peuvent rester facturées."
          : "Les seuils de 10 puis 25 élèves sont indicatifs. Les changements de phase conservent les droits du catalogue."
      }
    >
      {services ? (
        <div className="divide-y">
          {Object.entries(features).map(([key, label]) => (
            <div
              key={key}
              className="flex items-center justify-between gap-2 py-2"
            >
              <span>{label}</span>
              <Button
                variant={paused.includes(key) ? "outline" : "secondary"}
                aria-label={label}
                aria-pressed={!paused.includes(key)}
                onClick={() =>
                  setPaused(
                    paused.includes(key)
                      ? paused.filter((v) => v !== key)
                      : [...paused, key],
                  )
                }
              >
                {paused.includes(key) ? (
                  <>
                    <Pause />
                    En pause
                  </>
                ) : (
                  <>
                    <Check />
                    Activé
                  </>
                )}
              </Button>
            </div>
          ))}
        </div>
      ) : (
        <div className="pilot-fields">
          <Choice
            label="Phase"
            value={phase}
            options={Object.fromEntries(choices)}
            set={(v) => {
              const s = v as State["stage"];
              setPhase(s);
              setTarget(String(state.targets[s] ?? ""));
              setLive(state.live || s === "paid_launch");
            }}
          />
          <Choice
            label="Stripe"
            value={live ? "live" : "test"}
            options={
              phase === "closed_alpha"
                ? { test: "Test" }
                : state.live || phase === "paid_launch"
                  ? { live: "Réel" }
                  : { test: "Test", live: "Réel" }
            }
            set={(s) => setLive(s === "live")}
          />
          <Field
            label="Objectif Gemini mensuel ($)"
            type="number"
            min={0}
            value={target}
            set={setTarget}
          />
        </div>
      )}
      <Button
        disabled={action.isPending || (!!target && Number(target) <= 0)}
        onClick={save}
      >
        Appliquer les réglages
      </Button>
      <Feedback action={action} />
      <Confirm value={value} close={() => confirm(undefined)} />
    </Panel>
  );
}
function Detail({ id }: { id: string }) {
  const [page, setPage] = useState(1);
  const { data, error } = useData("/students/" + id + "?page=" + page, history);
  return (
    <div className="space-y-4 min-w-0">
      {error ? (
        <Notice error>{error.message}</Notice>
      ) : !data ? (
        "Chargement…"
      ) : (
        <>
          <Grid
            stack
            head={[
              "Droit",
              "Solde inclus",
              "Plafond",
              "Pack",
              "Parrainage",
              "Échéance",
            ]}
            rows={Object.entries(data.balances).map(([k, r]) => [
              (
                {
                  ai_oral_practice: "Oral",
                  ai_writing: "Écrit",
                  mock_tests: "Tests blancs",
                  exercises: "Exercices",
                } as Record<string, string>
              )[k],
              r.remaining ?? "Illimité",
              r.included_limit ?? "Illimité",
              r.pack_remaining,
              r.referral_remaining,
              r.reset_at ? dateLabel(r.reset_at) : "—",
            ])}
          />
          <Grid
            stack
            head={["Abonnement", "État", "Paiement", "Début", "Fin"]}
            rows={data.history.map(([p, s, m, a, b]) => [
              planName(p),
              s,
              m,
              a ? dateLabel(a) : "—",
              b ? dateLabel(b) : "—",
            ])}
          />
          <Pager page={page} set={setPage} more={data.history.length === 20} />
          <Button asChild>
            <Link to={"/admin/usage?actor=" + id}>
              Voir les coûts détaillés
            </Link>
          </Button>
        </>
      )}
    </div>
  );
}
export function Access({ state }: { state: State }) {
  const location = useLocation();
  useEffect(() => {
    if (location.hash === "#invitations") {
      document
        .getElementById("invitations")
        ?.scrollIntoView({ block: "center" });
      document.getElementById("invitations")?.focus({ preventScroll: true });
    }
  }, [location]);
  const [page, setPage] = useState(1),
    [ip, setIp] = useState(1),
    [cp, setCp] = useState(1);
  const [q, search] = useState(""),
    [cohort, setCohort] = useState("none"),
    [name, setName] = useState("");
  const [token, setToken] = useState("");
  const [value, confirm] = useState<Confirmation>();
  const action = useAction();
  const students = useData(
    "/students?page=" + page + "&q=" + encodeURIComponent(q),
    directory,
  );
  const invitations = useData("/admin/beta/invitations?page=" + ip, invites);
  const groups = useData("/admin/beta/cohorts?page=" + cp, cohorts);
  const control = (uid: string, email: string, k: keyof typeof labels) => (
    <DropdownMenuItem
      disabled={action.isPending}
      onSelect={() =>
        confirm({
          title: labels[k],
          message:
            email +
            " · Cette action modifie l’accès de cet élève sans changer son abonnement.",
          run: () =>
            action.mutate({
              method: "PATCH",
              path: "/students/" + uid,
              body: { action: k },
            }),
        })
      }
    >
      {labels[k]}
    </DropdownMenuItem>
  );
  const section = location.hash;
  return (
    <>
      <div className="admin-tools">
        <nav aria-label="Gestion des accès" className="admin-tabs">
          {Object.entries({
            "": "Élèves",
            "#invitations": "Invitations",
            "#phase": "Phase et paiements",
          }).map(([hash, label]) => (
            <Link
              key={hash}
              to={"/admin/access" + hash}
              aria-current={section === hash ? "page" : undefined}
            >
              {label}
            </Link>
          ))}
        </nav>
        {section !== "#invitations" && (
          <div>
            <Button asChild>
              <Link to="/admin/access#invitations">
                <UserPlus />
                Inviter
              </Link>
            </Button>
          </div>
        )}
      </div>
      <Stats
        items={[
          ["Élèves actifs", state.students, Users, stages[state.stage]],
          [
            "Abonnements",
            state.subscriptions,
            CreditCard,
            state.live ? "Stripe réel" : "Stripe test",
          ],
          [
            "Objectif Gemini",
            state.target ? usd(state.target) : "—",
            Target,
            "Par mois",
          ],
        ]}
      />
      {section === "#phase" ? (
        <Settings state={state} key={state.revision} />
      ) : section !== "#invitations" ? (
        <>
          <Panel
            title={"Élèves · " + (students.data?.total ?? "…")}
            hint="Sélectionnez un compte pour consulter ses droits et son historique. Les coûts IA sont cumulés."
            actions={
              <div className="relative">
                <Search
                  className="absolute top-1/2 -translate-y-1/2 left-3 text-muted-foreground"
                  size={16}
                />
                <Input
                  type="search"
                  aria-label="Rechercher par e-mail"
                  placeholder="Rechercher par e-mail"
                  className="pl-9"
                  value={q}
                  onChange={(e) => {
                    search(e.target.value);
                    setPage(1);
                  }}
                />
              </div>
            }
          >
            {students.error && <Notice error>{students.error.message}</Notice>}
            {students.data && (
              <>
                <Grid
                  stack
                  head={[
                    "Compte",
                    "Accès",
                    "Formule",
                    "Stripe",
                    "Échéance",
                    "Coût IA",
                    "Actions",
                  ]}
                  rows={students.data.items.map((r) => [
                    <Dialog key={r.id}>
                      <DialogTrigger asChild>
                        <Button
                          variant="ghost"
                          className="px-0 text-foreground"
                        >
                          <Avatar aria-hidden>
                            <AvatarFallback className="bg-accent text-primary-text">
                              {r.email[0]?.toUpperCase()}
                            </AvatarFallback>
                          </Avatar>
                          <Pair title={r.email} detail={r.cohort} />
                        </Button>
                      </DialogTrigger>
                      <DialogContent className="admin-operations max-h-[90dvh] overflow-auto sm:max-w-3xl">
                        <DialogHeader>
                          <DialogTitle>Solde et historique</DialogTitle>
                          <DialogDescription className="[overflow-wrap:anywhere]">
                            {r.email} · {planName(r.plan)} · Temps oral en
                            secondes
                          </DialogDescription>
                        </DialogHeader>
                        <Detail id={r.id} />
                      </DialogContent>
                    </Dialog>,
                    <Pair
                      key="state"
                      title={
                        <span className="pilot-status" data-alert={!r.active}>
                          {r.active
                            ? r.invited
                              ? "Invité"
                              : "Actif"
                            : "Suspendu"}
                        </span>
                      }
                      detail={r.paused ? "IA en pause" : null}
                    />,
                    planName(r.plan),
                    r.mode === "sandbox"
                      ? "Test"
                      : r.mode === "live"
                        ? "Réel"
                        : r.mode,
                    r.renews ? dateLabel(r.renews) : "—",
                    usd(r.usd),
                    <DropdownMenu key="actions">
                      <DropdownMenuTrigger asChild>
                        <Button
                          size="icon"
                          variant="outline"
                          aria-label={"Actions pour " + r.email}
                        >
                          <EllipsisVertical />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent className="min-w-52" align="end">
                        {control(r.id, r.email, r.paused ? "resume" : "pause")}
                        {control(
                          r.id,
                          r.email,
                          r.active ? "suspend" : "restore",
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>,
                  ])}
                />
                <Pager
                  page={page}
                  set={(p) => {
                    setPage(p);
                  }}
                  more={page * 20 < students.data.total}
                />
              </>
            )}
            <Feedback action={action} />
          </Panel>
        </>
      ) : (
        <Panel
          title="Cohortes et invitations"
          hint="Chaque code est valable 30 jours pour une inscription. Copiez-le dès sa création."
        >
          <div className="grid gap-3 sm:grid-cols-2 items-end">
            <Field label="Nouvelle cohorte" value={name} set={setName} />
            <Button
              variant="outline"
              disabled={name.trim().length < 2 || action.isPending}
              onClick={() =>
                action.mutate(
                  { path: "/admin/beta/cohorts", body: { name } },
                  {
                    onSuccess: () => {
                      setName("");
                      setCp(1);
                    },
                  },
                )
              }
            >
              Créer la cohorte
            </Button>
            <Choice
              label="Cohorte de l’invitation"
              value={cohort}
              set={setCohort}
              options={{
                none: "Sans cohorte",
                ...Object.fromEntries(
                  (groups.data ?? []).map((c) => [c.id, c.name]),
                ),
              }}
            />
            <Button
              id="invitations"
              disabled={action.isPending}
              onClick={() =>
                action.mutate(
                  {
                    path: "/admin/beta/invitations",
                    body: { cohort_id: cohort === "none" ? null : cohort },
                  },
                  {
                    onSuccess: (r) => {
                      setToken(
                        z.object({ plaintext_token: z.string() }).parse(r)
                          .plaintext_token,
                      );
                      setIp(1);
                    },
                  },
                )
              }
            >
              Créer une invitation
            </Button>
          </div>
          {(cp > 1 || groups.data?.length === 50) && (
            <Pager page={cp} set={setCp} more={groups.data?.length === 50} />
          )}
          {token && (
            <Notice>
              <code className="break-all select-all">{token}</code>
              <Button variant="outline" onClick={() => setToken("")}>
                Masquer le code
              </Button>
            </Notice>
          )}
          {(invitations.error || groups.error) && (
            <Notice error>Impossible de charger les invitations.</Notice>
          )}
          <Grid
            stack
            head={["Code", "Cohorte", "Utilisations", "Échéance", "État"]}
            rows={(invitations.data ?? []).map((r) => [
              r.token_prefix,
              r.cohort_name,
              r.used_count + " / " + r.max_uses,
              dateLabel(r.expires_at),
              r.is_revoked ? (
                "Révoquée"
              ) : r.used_count >= r.max_uses ? (
                "Utilisée"
              ) : (
                <Button
                  key="revoke"
                  variant="outline"
                  onClick={() =>
                    confirm({
                      title: "Révoquer cette invitation ?",
                      message: r.token_prefix,
                      run: () =>
                        action.mutate({
                          path: "/admin/beta/invitations/" + r.id + "/revoke",
                        }),
                    })
                  }
                >
                  Révoquer
                </Button>
              ),
            ])}
          />
          <Pager page={ip} set={setIp} more={invitations.data?.length === 50} />
          <Feedback action={action} />
        </Panel>
      )}
      <Confirm value={value} close={() => confirm(undefined)} />
    </>
  );
}
