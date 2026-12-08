import { useDeferredValue, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { SlidersHorizontal } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { drillPageSchema, drillSchema, drillSkillsPageSchema, modalityLabels, request } from "./api";
import { Failure, Pager, Pending } from "./Shared";

const categories = ["reading", "listening"] as const;
const levels = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
const filterSchema = z.object({
  q: z.string().max(120).catch("").default(""),
  modality: z.enum(categories).optional().catch(undefined),
  level: z.enum(levels).optional().catch(undefined),
  skill_id: z.uuid().optional().catch(undefined),
  page: z.coerce.number().int().min(1).max(100000).catch(1).default(1),
});

function DrillCard({ drill }: { drill: z.infer<typeof drillSchema> }) {
  return (
    <Card className="flex min-w-0 flex-col">
      <CardHeader className="flex-1">
        <CardTitle>{drill.title}</CardTitle>
        <CardDescription>{modalityLabels[drill.modality]} · {drill.level}</CardDescription>
        <CardDescription>{drill.reason || drill.skills.map((skill) => skill.name).join(" · ")}</CardDescription>
      </CardHeader>
      <CardFooter>
        <Button asChild variant={drill.reason ? "default" : "outline"} className="min-h-11">
          <Link to={`/practice/start?modality=${drill.modality}&exercise=${drill.id}`}>
            {drill.reason ? "Pratiquer" : "Ouvrir l’exercice"}
          </Link>
        </Button>
      </CardFooter>
    </Card>
  );
}

export function DrillLibrary() {
  const [params, setParams] = useSearchParams();
  const filter = filterSchema.parse(Object.fromEntries(params));
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [level, setLevel] = useState<string>(filter.level || "all");
  const [skill, setSkill] = useState(filter.skill_id || "all");
  const [skillSearch, setSkillSearch] = useState("");
  const deferredSkill = useDeferredValue(skillSearch);
  const deferredSearch = useDeferredValue(filter.q);
  const search = new URLSearchParams({ q: deferredSearch, page: String(filter.page), page_size: "12" });
  for (const name of ["modality", "level", "skill_id"] as const) {
    if (filter[name]) search.set(name, filter[name]);
  }
  const catalog = useQuery({
    queryKey: ["learning", "drill-library", search.toString()],
    queryFn: ({ signal }) => request(drillPageSchema, `/practice/catalog?${search}`, { signal }),
    retry: false,
  });
  const recommendations = useQuery({
    queryKey: ["learning", "drill-recommendations"],
    queryFn: ({ signal }) => request(z.array(drillSchema), "/practice/recommendations", { signal }),
    retry: false,
  });
  const skillsSearch = new URLSearchParams({ q: deferredSkill, page_size: "30" });
  if (filter.modality) skillsSearch.set("modality", filter.modality);
  const skills = useQuery({
    queryKey: ["learning", "drill-skills", skillsSearch.toString()],
    queryFn: ({ signal }) => request(drillSkillsPageSchema, `/practice/catalog/skills?${skillsSearch}`, { signal }),
    enabled: filtersOpen,
  });
  function update(patch: Record<string, string>, replace = false) {
    const next = new URLSearchParams(params);
    if (!("page" in patch)) next.delete("page");
    for (const [name, value] of Object.entries(patch)) {
      if (value && value !== "all" && !(name === "page" && value === "1")) next.set(name, value);
      else next.delete(name);
    }
    setParams(next, { replace, preventScrollReset: true });
  }
  function applyFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    update({ level, skill_id: skill });
    setFiltersOpen(false);
  }
  const clear = () => setParams({}, { preventScrollReset: true });
  const applied = Boolean(filter.q || filter.modality || filter.level || filter.skill_id);
  return (
    <>
      <section aria-labelledby="drill-recommendations" className="space-y-4">
        <h2 id="drill-recommendations" className="text-h2">Recommandé pour vous</h2>
        {recommendations.isPending ? <Pending /> : recommendations.isError ? (
          <Failure message="Les recommandations sont indisponibles. La bibliothèque reste accessible." retry={() => void recommendations.refetch()} />
        ) : recommendations.data.length ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {recommendations.data.map((drill) => <DrillCard key={drill.id} drill={drill} />)}
          </div>
        ) : <p className="text-sm text-muted-foreground">Aucune suggestion pour le moment.</p>}
      </section>
      <section aria-labelledby="drill-library" className="space-y-4">
        <h2 id="drill-library" className="text-h2">Bibliothèque d’exercices</h2>
        <div className="grid gap-2">
          <Label htmlFor="drill-search">Rechercher un exercice</Label>
          <Input id="drill-search" type="search" maxLength={120} value={filter.q} onChange={(event) => update({ q: event.target.value }, true)} className="min-h-11 text-base" />
        </div>
        <div className="flex flex-wrap gap-2" aria-label="Catégorie des exercices">
          {["all", ...categories].map((category) => {
            const selected = (filter.modality || "all") === category;
            return (
              <Button key={category} variant={selected ? "secondary" : "outline"} aria-pressed={selected} className="min-h-11" onClick={() => update({ modality: category, skill_id: "all" })}>
                {category === "all" ? "Tous" : category === "reading" ? "Lecture" : "Écoute"}
              </Button>
            );
          })}
          <Sheet open={filtersOpen} onOpenChange={(open) => {
            if (open) {
              setSkillSearch("");
              setLevel(filter.level || "all");
              setSkill(filter.skill_id || "all");
            }
            setFiltersOpen(open);
          }}>
            <SheetTrigger asChild>
              <Button variant="outline" className="min-h-11"><SlidersHorizontal aria-hidden="true" /> Filtres</Button>
            </SheetTrigger>
            <SheetContent side="bottom" className="max-h-[90dvh] mx-auto max-w-xl overflow-y-auto rounded-t-panel">
              <SheetHeader>
                <SheetTitle>Filtrer les exercices</SheetTitle>
                <SheetDescription>Choisissez le niveau et la compétence à pratiquer.</SheetDescription>
              </SheetHeader>
              <form onSubmit={applyFilters}>
                <div className="space-y-4 px-4">
                  <div className="grid gap-2">
                    <Label htmlFor="drill-level">Niveau</Label>
                    <Select value={level} onValueChange={setLevel}>
                      <SelectTrigger id="drill-level" className="min-h-11 w-full"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="all">Tous les niveaux</SelectItem>
                        {levels.map((item) => <SelectItem value={item} key={item}>{item}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="grid gap-2">
                    <Label htmlFor="drill-skill-search">Rechercher une compétence</Label>
                    <Input id="drill-skill-search" type="search" value={skillSearch} maxLength={120} onChange={(event) => setSkillSearch(event.target.value)} className="min-h-11 text-base" />
                    <Label htmlFor="drill-skill">Compétence</Label>
                    <Select value={skill} onValueChange={setSkill}>
                      <SelectTrigger id="drill-skill" className="min-h-11 w-full"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        <SelectItem value="all">Toutes les compétences</SelectItem>
                        {skill !== "all" && !skills.data?.items.some((item) => item.id === skill) && (
                          <SelectItem value={skill}>Compétence sélectionnée</SelectItem>
                        )}
                        {skills.data?.items.map((item) => <SelectItem value={item.id} key={item.id}>{item.name}</SelectItem>)}
                      </SelectContent>
                    </Select>
                    {skills.isPending && <p role="status" className="text-sm text-muted-foreground">Chargement des compétences…</p>}
                    {skills.isError && <Button type="button" variant="outline" onClick={() => void skills.refetch()}>Recharger les compétences</Button>}
                  </div>
                </div>
                <SheetFooter><Button type="submit" className="min-h-11">Appliquer les filtres</Button></SheetFooter>
              </form>
            </SheetContent>
          </Sheet>
        </div>
        {applied && <div className="flex flex-wrap gap-2">
          {filter.level && <Button variant="secondary" onClick={() => update({ level: "all" })}>Retirer le niveau {filter.level}</Button>}
          {filter.skill_id && <Button variant="secondary" onClick={() => update({ skill_id: "all" })}>Retirer la compétence</Button>}
          <Button variant="ghost" onClick={clear}>Effacer les filtres</Button>
        </div>}
        {catalog.isPending ? <Pending /> : catalog.isError ? (
          <Failure retry={() => void catalog.refetch()} />
        ) : (
          <>
            <p role="status" className="text-sm text-muted-foreground">{catalog.data.total} exercice{catalog.data.total === 1 ? "" : "s"}</p>
            {catalog.data.items.length ? (
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {catalog.data.items.map((drill) => <DrillCard key={drill.id} drill={drill} />)}
              </div>
            ) : <p>{applied ? "Aucun exercice ne correspond à vos filtres." : "Aucun exercice publié pour le moment."}</p>}
            <Pager page={catalog.data.page} total={catalog.data.total} size={catalog.data.page_size} onPage={(page) => update({ page: String(page) })} />
          </>
        )}
      </section>
    </>
  );
}
