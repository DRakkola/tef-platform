import { useRef, useState, type ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { useIsMobile } from "@/hooks/use-mobile";
import { dateLabel, request, modalityLabels, savedBandSchema, type Journey } from "./api";
import { Frame, Failure, Pending } from "./Shared";
import { componentLabels, SimulationCost, simulationQuoteSchema } from "./SimulationAccess";

const base = "/students/me/simulations/full";
const route = "/simulations/full";
const viewSchema = z.object({
  id: z.uuid(),
  deadline: z.string(),
  closed: z.boolean(),
  band_details: z.record(z.string(), savedBandSchema),
  components: z.array(z.object({ kind: z.string(), label: z.string(), status: z.string(), path: z.string().nullable() })),
});
const statusLabels: Record<string, string> = {
  ready: "À faire", started: "En cours", pending: "En cours d’évaluation", graded: "Évaluée", expired: "Expirée", failed: "Évaluation indisponible",
};
const requirementsLabels = { comprehension: "Simulation lecture et écoute", writing: "Pratique écrite évaluée", speaking: "Pratique orale évaluée" };

export function SimulationRecommendation({ simulation, showPractice = false }: { simulation: Journey["simulation"]; showPractice?: boolean }) {
  const full = simulation?.kind === "full";
  const quote = useQuery({
    queryKey: ["learning", "simulation-quote", simulation?.path],
    queryFn: () => request(simulationQuoteSchema, full ? `${base}/quote` : `${simulation?.path}/access`),
    enabled: Boolean(simulation?.path),
    retry: false,
  });
  if (!simulation || (!simulation.path && !showPractice)) return null;
  return (
    <Card className={showPractice ? "rounded-3xl" : undefined}>
      <CardHeader>
        <CardTitle as="h2">{full ? "Simulation TEF complète" : simulation.path ? "Simulation lecture et écoute" : "Préparer votre prochaine simulation"}</CardTitle>
        <CardDescription>{full ? "Vous avez obtenu des résultats dans les quatre compétences." : simulation.path ? "Votre précision a progressé sur de nouveaux exercices de lecture et d’écoute." : "Des résultats comparables en lecture et en écoute permettent de recommander une simulation."}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        {showPractice && simulation.path && quote.isPending && <p role="status" className="text-sm text-muted-foreground">Vérification de l’accès…</p>}
        {showPractice && quote.isError && <Failure retry={() => void quote.refetch()} message="L’accès à cette simulation n’a pas pu être vérifié." />}
        {quote.data && !quote.data.allowed && <SimulationCost quote={quote.data} />}
        {quote.data?.allowed && <p className="text-sm text-muted-foreground">Accès disponible · consultez les conditions avant de commencer.</p>}
        {!full && <ul className="space-y-1 text-sm">
          {Object.entries(simulation.requirements).map(([key, met]) => (
            <li key={key}>{requirementsLabels[key as keyof typeof requirementsLabels]} · {met ? "Évaluée" : "À évaluer"}</li>
          ))}
        </ul>}
      </CardContent>
      <CardFooter className="flex-wrap">
        {simulation.path && <Button asChild variant="outline" className="min-h-11"><Link to={simulation.path}>Voir la simulation</Link></Button>}
        {!simulation.requirements.writing && <Button asChild variant="ghost" className="min-h-11"><Link to="/writing">Pratiquer l’écriture</Link></Button>}
        {!simulation.requirements.speaking && <Button asChild variant="ghost" className="min-h-11"><Link to="/speaking?mode=evaluation">Pratiquer l’oral</Link></Button>}
        {!simulation.path && <Button asChild variant="outline" className="min-h-11"><Link to={simulation.practice_modality && !simulation.requirements.comprehension ? `/practice?modality=${simulation.practice_modality}` : "/practice"}>Choisir un exercice</Link></Button>}
      </CardFooter>
    </Card>
  );
}

function ConfirmSimulation({ open, setOpen, body, footer }: { open: boolean; setOpen: (open: boolean) => void; body: ReactNode; footer: ReactNode }) {
  const mobile = useIsMobile();
  return mobile ? (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild><Button className="min-h-11">Vérifier mon accès</Button></SheetTrigger>
      <SheetContent side="bottom" className="mx-auto max-h-[90dvh] max-w-xl overflow-y-auto">
        <SheetHeader><SheetTitle>Réserver la simulation</SheetTitle><SheetDescription>Consultez le coût total avant de confirmer.</SheetDescription></SheetHeader>
        <div className="px-4">{body}</div>
        <SheetFooter>{footer}<SheetClose asChild><Button variant="outline">Annuler</Button></SheetClose></SheetFooter>
      </SheetContent>
    </Sheet>
  ) : (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button className="min-h-11">Vérifier mon accès</Button></DialogTrigger>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader><DialogTitle>Réserver la simulation</DialogTitle><DialogDescription>Consultez le coût total avant de confirmer.</DialogDescription></DialogHeader>
        {body}
        <DialogFooter><DialogClose asChild><Button variant="outline">Annuler</Button></DialogClose>{footer}</DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function FullSimulationPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [closing, setClosing] = useState(false);
  const key = useRef<string | null>(null);
  const quote = useQuery({
    queryKey: ["learning", "full-simulation-quote"],
    queryFn: () => request(simulationQuoteSchema, `${base}/quote`),
    enabled: open,
    retry: false,
  });
  const simulation = useQuery({
    queryKey: ["learning", "full-simulation", id || "active"],
    queryFn: () => request(viewSchema.nullable(), `${base}/${id || "active"}`),
    refetchInterval: id ? 10_000 : false,
    retry: false,
  });
  const reserve = useMutation({
    mutationFn: (quoteKey: string) => {
      key.current ??= crypto.randomUUID();
      return request(viewSchema, base, {
        method: "POST",
        body: JSON.stringify({ request_id: key.current, quote_key: quoteKey }),
      });
    },
    onSuccess: (result) => navigate(`${route}/${result.id}`),
    onError: () => void quote.refetch(),
  });
  const part = useMutation({
    mutationFn: (kind: string) => request(viewSchema, `${base}/${id}/parts/${kind}`, { method: "POST" }),
    onSuccess: (result, kind) => {
      const path = result.components.find((component) => component.kind === kind)?.path;
      if (path) navigate(path);
      else void simulation.refetch();
    },
  });
  const close = useMutation({
    mutationFn: () => request(viewSchema, `${base}/${id}/close`, { method: "POST" }),
    onSuccess: () => { setClosing(false); void simulation.refetch(); },
  });
  const bands = simulation.data?.band_details ?? {};
  return (
    <Frame title="Simulation TEF complète" description="Lecture, écoute, expression écrite et expression orale.">
      {simulation.isPending ? <Pending /> : simulation.isError ? <Failure retry={() => void simulation.refetch()} />
        : simulation.data && !id ? (
          <Button asChild className="w-fit min-h-11"><Link to={`${route}/${simulation.data.id}`}>Reprendre ma simulation</Link></Button>
        ) : !simulation.data ? (
          <Card>
            <CardHeader>
              <CardTitle as="h2">Quatre compétences, une simulation</CardTitle>
              <CardDescription>Avancez à votre rythme entre les épreuves. Chaque chronomètre démarre lorsque vous lancez son épreuve.</CardDescription>
            </CardHeader>
            <CardContent><ul className="list-disc space-y-1 ps-5">{Object.values(componentLabels).map((label) => <li key={label}>{label}</li>)}</ul></CardContent>
            <CardFooter>
              <ConfirmSimulation open={open} setOpen={(value) => {
                if (!reserve.isPending) setOpen(value);
              }} body={<>
                {quote.isPending ? <Pending /> : quote.isError ? <Failure retry={() => void quote.refetch()} /> : <SimulationCost quote={quote.data} />}
                {reserve.error && <p role="alert" className="mt-3 text-sm text-destructive">{reserve.error.message}</p>}
              </>} footer={<Button disabled={reserve.isPending || quote.isFetching || !quote.data?.allowed || !quote.data.quote_key} className="min-h-11" onClick={() => {
                if (quote.data?.quote_key) reserve.mutate(quote.data.quote_key);
              }}>{reserve.isPending ? "Réservation…" : "Confirmer et réserver"}</Button>} />
            </CardFooter>
          </Card>
        ) : (
          <>
            <p className="text-sm text-muted-foreground">{simulation.data.closed ? "Réservation terminée" : `Réservation jusqu’au ${dateLabel(simulation.data.deadline)}`}</p>
            <div className="grid gap-4 sm:grid-cols-2">
              {simulation.data.components.map((component) => (
                <Card key={component.kind}>
                  <CardHeader><CardTitle as="h2">{component.label}</CardTitle><CardDescription><Badge variant="secondary">{statusLabels[component.status]}</Badge></CardDescription></CardHeader>
                  {(component.path || component.status === "ready") && <CardFooter>
                    {component.path ? <Button asChild variant="outline" className="min-h-11"><Link to={component.path}>{component.status === "ready" ? "Ouvrir l’épreuve" : component.status === "started" ? "Reprendre" : "Voir mon travail"}</Link></Button>
                      : <Button className="min-h-11" disabled={part.isPending} onClick={() => part.mutate(component.kind)}>Démarrer l’épreuve</Button>}
                  </CardFooter>}
                </Card>
              ))}
            </div>
            {part.error && <p role="alert" className="text-sm text-destructive">{part.error.message}</p>}
            <Card>
              <CardHeader><CardTitle as="h2">Votre profil CECR estimé</CardTitle><CardDescription>Simulation complète</CardDescription></CardHeader>
              <CardContent>
                <dl className="grid gap-3 sm:grid-cols-2">{Object.entries(modalityLabels).map(([modality, label]) => (
                  <div key={modality}>
                    <dt className="font-semibold">{label}</dt>
                    <dd>{bands[modality] ? `${bands[modality].band} estimé` : "Résultat ou étalonnage en attente"}</dd>
                    {bands[modality] && <dd className="text-sm text-muted-foreground">{bands[modality].source} · {dateLabel(bands[modality].recorded_at)}</dd>}
                  </div>
                ))}</dl>
              </CardContent>
              <CardFooter><Button asChild variant="outline" className="min-h-11"><Link to="/progress">Voir ma progression</Link></Button></CardFooter>
            </Card>
            {!simulation.data.closed && simulation.data.components.some((component) => component.status === "ready") && (
              <Dialog open={closing} onOpenChange={setClosing}>
                <DialogTrigger asChild><Button variant="ghost" className="w-fit">Libérer les accès inutilisés</Button></DialogTrigger>
                <DialogContent><DialogHeader><DialogTitle>Clore la réservation ?</DialogTitle><DialogDescription>Les accès inutilisés seront libérés. Vos résultats et travaux sauvegardés resteront consultables.</DialogDescription></DialogHeader>
                  {close.error && <p role="alert" className="text-sm text-destructive">{close.error.message}</p>}
                  <DialogFooter><DialogClose asChild><Button variant="outline">Annuler</Button></DialogClose><Button disabled={close.isPending} onClick={() => close.mutate()}>Libérer les accès inutilisés</Button></DialogFooter>
                </DialogContent>
              </Dialog>
            )}
          </>
        )}
    </Frame>
  );
}
