import { useState } from "react";
import { Link } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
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
import { planName, stages, type State, usd, useAction, useData } from "./data";
import { Choice, Field, Feedback, Grid, Notice, Pager, Panel } from "./shared";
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
                variant="outline"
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
                {paused.includes(key) ? "En pause" : "Activé"}
              </Button>
            </div>
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-3">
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
    <Panel
      title="Solde et historique"
      hint="Temps oral en secondes. Les droits sont issus du catalogue de l’abonnement."
    >
      {error ? (
        <Notice error>{error.message}</Notice>
      ) : !data ? (
        "Chargement…"
      ) : (
        <>
          <Grid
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
              r.reset_at?.slice(0, 10),
            ])}
          />
          <Grid
            head={["Abonnement", "État", "Paiement", "Début", "Fin"]}
            rows={data.history.map(([p, s, m, a, b]) => [
              planName(p),
              s,
              m,
              a.slice(0, 10),
              b.slice(0, 10),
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
    </Panel>
  );
}
export function Access({ state }: { state: State }) {
  const [page, setPage] = useState(1),
    [ip, setIp] = useState(1),
    [cp, setCp] = useState(1);
  const [q, search] = useState(""),
    [id, select] = useState(""),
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
    <Button
      variant="outline"
      disabled={action.isPending}
      onClick={() =>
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
    </Button>
  );
  return (
    <>
      <Settings state={state} key={state.revision} />
      <Panel
        title={"Élèves · " + (students.data?.total ?? "…")}
        hint="Coûts directs cumulés depuis le début du suivi."
      >
        <Field
          label="Rechercher par e-mail"
          value={q}
          set={(v) => {
            search(v);
            setPage(1);
            select("");
          }}
        />
        {students.error && <Notice error>{students.error.message}</Notice>}
        {students.data && (
          <>
            <Grid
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
                <Button
                  key="student"
                  variant="link"
                  onClick={() => select(r.id)}
                >
                  {r.email}
                </Button>,
                <Badge key="state" variant="secondary">
                  {r.active ? (r.invited ? "Invité" : "Actif") : "Suspendu"}
                </Badge>,
                planName(r.plan),
                r.mode,
                r.renews?.slice(0, 10),
                usd(r.usd),
                <div key="actions" className="flex gap-2">
                  {control(r.id, r.email, r.paused ? "resume" : "pause")}
                  {control(r.id, r.email, r.active ? "suspend" : "restore")}
                </div>,
              ])}
            />
            <Pager
              page={page}
              set={(p) => {
                setPage(p);
                select("");
              }}
              more={page * 20 < students.data.total}
            />
          </>
        )}
        <Feedback action={action} />
      </Panel>
      {id && <Detail key={id} id={id} />}
      <Panel
        title="Cohortes et invitations"
        hint="Chaque code est valable 30 jours pour une inscription. Copiez-le dès sa création."
      >
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 items-end">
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
          head={["Code", "Cohorte", "Utilisations", "Échéance", "État"]}
          rows={(invitations.data ?? []).map((r) => [
            r.token_prefix,
            r.cohort_name,
            r.used_count + " / " + r.max_uses,
            r.expires_at.slice(0, 10),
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
      </Panel>
      <Confirm value={value} close={() => confirm(undefined)} />
    </>
  );
}
