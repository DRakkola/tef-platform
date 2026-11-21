import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm, Controller, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Plus,
  MoreHorizontal,
  ArrowUpRight,
  Check,
  Settings2,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent,
} from "@/components/ui/collapsible";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { BankError, BankPagination } from "./BankFeedback";
import { DiagnosticProposal } from "./DiagnosticProposal";
import {
  fetchTaggingCatalog,
  newTarget,
  pendingTag,
  targetingProblems,
  weightingModel,
  detailSchema,
  type TargetDetailValues,
} from "./skillTagging";
import type { QuestionItem, QuestionSkillTag } from "../../types";

export function WeightedSkillTagger({
  question,
  onChange,
  disabled = false,
}: {
  question: Partial<QuestionItem>;
  onChange: (tags: QuestionSkillTag[]) => void;
  disabled?: boolean;
}) {
  const tags = question.skill_tags || [];
  const [picker, setPicker] = useState(false);
  const [replace, setReplace] = useState(false);
  const [editing, setEditing] = useState<string>();
  const [version, setVersion] = useState(tags[0]?.taxonomy_version_id || "");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [dimension, setDimension] = useState("all");
  const modality = question.task_type?.modality || question.stimulus?.modality;
  const catalog = useQuery({
    queryKey: [
      "diagnostic-tagging-catalog",
      version,
      search,
      dimension,
      modality,
      page,
      picker,
    ],
    queryFn: () =>
      fetchTaggingCatalog({
        version,
        search,
        dimension,
        modality,
        page,
        size: picker ? 10 : 1,
      }),
  });
  const legacy = tags.some(
    (t) => t.context?.weighting_model !== weightingModel,
  );
  const total = tags.reduce((sum, t) => sum + t.weight, 0);
  const confirmed = tags.filter((t) => t.context?.basis === "REVIEWED").length;
  const problems = legacy ? [] : targetingProblems(tags);
  const ordered = [...tags].sort(
    (a, b) => Number(b.role === "primary") - Number(a.role === "primary"),
  );
  const edited = tags.find((t) => t.skill_id === editing);
  const release = catalog.data?.releases.find(
    (r) => r.id === (version || catalog.data?.taxonomy_version_id),
  );
  const patch = (id: string, changes: Partial<QuestionSkillTag>) =>
    onChange(
      tags.map((t) =>
        t.skill_id === id ? pendingTag({ ...t, ...changes }) : t,
      ),
    );
  const applyDetail = (
    tag: QuestionSkillTag,
    values: TargetDetailValues,
    confirm: boolean,
  ) => {
    const context = {
      ...tag.context,
      weighting_model: weightingModel,
      evidence_type:
        values.role === "primary" ? "DIRECT" : values.evidence_type,
      rationale: values.rationale,
      evidence_quote: values.evidence_quote || null,
    };
    const changed =
      values.weight !== tag.weight * 100 ||
      values.role !== tag.role ||
      values.evidence_type !== tag.context?.evidence_type ||
      values.rationale !== tag.context?.rationale ||
      (values.evidence_quote || null) !== (tag.context?.evidence_quote || null);
    const next = tags.map((t) =>
      t.skill_id === tag.skill_id
        ? {
            ...t,
            weight: values.weight / 100,
            role: values.role,
            context: {
              ...context,
              basis: confirm
                ? "REVIEWED"
                : changed
                  ? "EDITORIAL_PROPOSAL"
                  : tag.context?.basis || "EDITORIAL_PROPOSAL",
              confirmation_method: confirm
                ? "MANUAL"
                : changed
                  ? null
                  : tag.context?.confirmation_method || null,
            },
          }
        : values.role === "primary" && t.role === "primary"
          ? pendingTag({ ...t, role: "secondary" })
          : t,
    );
    onChange(next);
    setEditing(undefined);
  };
  const openPicker = (replacement = false) => {
    setReplace(replacement);
    setSearch("");
    setPage(1);
    if (!tags.length || replacement) {
      const preferred = catalog.data?.releases.find(
        (r) =>
          r.version === "v2-diagnostic" &&
          ["active", "draft"].includes(r.status),
      );
      if (preferred) setVersion(preferred.id);
    }
    setPicker(true);
  };
  const versionMismatch =
    !replace &&
    tags.some(
      (t) =>
        t.taxonomy_version_id &&
        t.taxonomy_version_id !== catalog.data?.taxonomy_version_id,
    );
  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <Card className="rounded-2xl shadow-none">
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-2">
              <CardTitle className="text-xl">Compétences évaluées</CardTitle>
              <CardDescription>
                Qu’est-ce que l’élève doit maîtriser pour répondre ? Gardez
                uniquement les compétences réellement nécessaires.
              </CardDescription>
            </div>
            <Button
              type="button"
              variant="outline"
              className="min-h-11"
              disabled={disabled || (!legacy && tags.length >= 5)}
              onClick={() => openPicker(legacy)}
            >
              <Plus className="size-4" />
              {legacy ? "Mettre à jour le ciblage" : "Ajouter une compétence"}
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          {legacy && (
            <Alert>
              <AlertTitle>Ciblage hérité</AlertTitle>
              <AlertDescription>
                Les anciennes associations sont conservées. Choisissez les
                nouvelles compétences pour remplacer ce ciblage dans votre
                brouillon.
              </AlertDescription>
            </Alert>
          )}
          {!legacy && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-muted/40 px-4 py-3">
              <div className="space-y-1">
                <p className="text-sm font-medium">
                  {tags.length} compétence{tags.length > 1 ? "s" : ""} · Total{" "}
                  {Math.round(total * 1000) / 10} %
                </p>
                <p className="text-xs text-muted-foreground">
                  Répartissez 100 % selon leur importance pour cette question.
                </p>
              </div>
              <Badge variant="secondary">
                {confirmed === tags.length && tags.length
                  ? "Ciblage confirmé"
                  : `${confirmed}/${tags.length} confirmées`}
              </Badge>
            </div>
          )}
          {!legacy && tags.length > 0 && problems.length > 0 && (
            <Alert variant="destructive">
              <AlertTitle>Répartition à compléter</AlertTitle>
              <AlertDescription>{problems[0]}</AlertDescription>
            </Alert>
          )}
          {tags.length === 0 && (
            <div className="rounded-xl bg-muted/30 p-6 text-center">
              <p className="font-medium">Aucune compétence associée</p>
              <p className="mt-2 text-sm text-muted-foreground">
                Ajoutez une cible précise : par exemple choisir un pronom COD ou
                distinguer un délai d’une durée.
              </p>
            </div>
          )}
          <div className="divide-y rounded-xl border">
            {ordered.map((tag, index) => (
              <div
                key={tag.skill_id}
                className="flex flex-col items-stretch gap-4 p-4 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      variant={tag.role === "primary" ? "default" : "secondary"}
                    >
                      {tag.role === "primary" ? "Principale" : "Complémentaire"}
                    </Badge>
                    <span className="text-xs text-muted-foreground">
                      {tag.context?.basis === "REVIEWED"
                        ? tag.context?.confirmation_method === "USER_BULK"
                          ? "Confirmée en lot"
                          : "Confirmée"
                        : legacy
                          ? "Ancienne association"
                          : "À confirmer"}
                    </span>
                  </div>
                  <p className="text-sm font-medium leading-relaxed">
                    {tag.skill_name || tag.skill_code || "Compétence"}
                  </p>
                  {tag.dimension && (
                    <p className="text-xs text-muted-foreground">
                      {tag.dimension === "reasoning"
                        ? "Compréhension et raisonnement"
                        : "Langue française"}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 items-center justify-end gap-2">
                  <div className="relative w-24">
                    <Label
                      className="sr-only"
                      htmlFor={`target-weight-${index}`}
                    >
                      Poids de la cible {index + 1} (%)
                    </Label>
                    <Input
                      id={`target-weight-${index}`}
                      type="number"
                      min={1}
                      max={100}
                      step={1}
                      className="min-h-11 pr-7"
                      value={Math.round(tag.weight * 10000) / 100}
                      disabled={disabled || legacy}
                      onChange={(e) =>
                        patch(tag.skill_id, {
                          weight: Number(e.target.value) / 100,
                        })
                      }
                    />
                    <span className="pointer-events-none absolute right-3 top-3 text-sm text-muted-foreground">
                      %
                    </span>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    className="min-h-11"
                    disabled={disabled || legacy}
                    aria-label={`Détails de la cible ${index + 1}`}
                    onClick={() => setEditing(tag.skill_id)}
                  >
                    Détails
                    <ArrowUpRight className="size-4" />
                  </Button>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="min-h-11 min-w-11"
                        disabled={disabled}
                        aria-label={`Actions de la cible ${index + 1}`}
                      >
                        <MoreHorizontal className="size-4" />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      {!legacy && tag.role !== "primary" && (
                        <DropdownMenuItem
                          onSelect={() =>
                            onChange(
                              tags.map((t) =>
                                pendingTag({
                                  ...t,
                                  role:
                                    t.skill_id === tag.skill_id
                                      ? "primary"
                                      : "secondary",
                                  context: {
                                    ...t.context,
                                    ...(t.skill_id === tag.skill_id
                                      ? { evidence_type: "DIRECT" }
                                      : {}),
                                  },
                                }),
                              ),
                            )
                          }
                        >
                          Définir comme principale
                        </DropdownMenuItem>
                      )}
                      <DropdownMenuSeparator />
                      <DropdownMenuItem
                        className="text-destructive"
                        onSelect={() =>
                          onChange(
                            tags
                              .filter((t) => t.skill_id !== tag.skill_id)
                              .map(pendingTag),
                          )
                        }
                      >
                        <Trash2 className="size-4" />
                        Retirer cette compétence
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </div>
              </div>
            ))}
          </div>
          {!legacy && confirmed < tags.length && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-muted-foreground">
                Vérifiez les détails avant de confirmer votre ciblage.
              </p>
              <Button
                type="button"
                className="min-h-11"
                disabled={disabled || problems.length > 0}
                onClick={() =>
                  onChange(
                    tags.map((t) => ({
                      ...t,
                      context: {
                        ...t.context,
                        basis: "REVIEWED",
                        confirmation_method: "MANUAL",
                      },
                    })),
                  )
                }
              >
                <Check className="size-4" />
                Confirmer les compétences
              </Button>
            </div>
          )}
        </CardContent>
        <CardFooter className="text-xs text-muted-foreground">
          Après vos modifications, utilisez « Enregistrer » en haut de la page.
        </CardFooter>
      </Card>
      {!tags.some((t) => t.context?.weighting_model === weightingModel) && (
        <DiagnosticProposal
          question={question}
          disabled={disabled}
          onLoad={(next, id) => {
            setVersion(id);
            onChange(next);
          }}
        />
      )}
      <Sheet open={picker} onOpenChange={setPicker}>
        <SheetContent
          side="bottom"
          className="mx-auto max-h-[90dvh] max-w-4xl rounded-t-2xl p-0"
        >
          <SheetHeader className="px-6">
            <SheetTitle>
              {replace
                ? "Remplacer le ciblage hérité"
                : "Ajouter une compétence"}
            </SheetTitle>
            <SheetDescription>
              Recherchez une opération précise. Les domaines et familles servent
              uniquement à la navigation.
            </SheetDescription>
          </SheetHeader>
          <div className="min-h-0 space-y-4 overflow-y-auto px-6 pb-5">
            <Label htmlFor="target-search">Rechercher une compétence</Label>
            <Input
              id="target-search"
              autoFocus
              className="min-h-11"
              placeholder="Ex. pronom, condition, conséquence…"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <Select
                value={dimension}
                onValueChange={(value) => {
                  if (value) {
                    setDimension(value);
                    setPage(1);
                  }
                }}
              >
                <SelectTrigger
                  aria-label="Type de compétence"
                  className="min-h-11 w-56"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">Toutes les compétences</SelectItem>
                  <SelectItem value="reasoning">
                    Compréhension et raisonnement
                  </SelectItem>
                  <SelectItem value="language">Langue française</SelectItem>
                </SelectContent>
              </Select>
              <span className="text-xs text-muted-foreground">
                {release?.version}
                {release?.status === "draft" ? " · en préparation" : ""}
              </span>
            </div>
            {versionMismatch && (
              <Alert>
                <AlertTitle>Un seul référentiel par question</AlertTitle>
                <AlertDescription>
                  Les compétences actuelles appartiennent à une autre version.
                  Retirez-les avant de changer de référentiel.
                </AlertDescription>
              </Alert>
            )}
            {catalog.isPending ? (
              <Skeleton className="h-40" />
            ) : catalog.isError ? (
              <BankError
                error={catalog.error}
                onRetry={() => void catalog.refetch()}
              />
            ) : (
              <>
                <div className="divide-y rounded-xl border">
                  {catalog.data.items.map((skill) => (
                    <div
                      key={skill.id}
                      className="flex items-start justify-between gap-4 p-4"
                    >
                      <div className="space-y-2">
                        <p className="text-xs text-muted-foreground">
                          {skill.path.slice(0, -1).join(" › ")}
                        </p>
                        <p className="text-sm font-medium leading-relaxed">
                          {skill.name}
                        </p>
                      </div>
                      <Button
                        type="button"
                        variant="outline"
                        className="min-h-11 shrink-0"
                        disabled={
                          disabled ||
                          versionMismatch ||
                          (!replace &&
                            tags.some((t) => t.skill_id === skill.id))
                        }
                        onClick={() => {
                          const next = newTarget(
                            skill,
                            replace || tags.length === 0,
                          );
                          onChange(replace ? [next] : [...tags, next]);
                          setPicker(false);
                          setEditing(skill.id);
                        }}
                      >
                        {tags.some((t) => t.skill_id === skill.id) && !replace
                          ? "Associée"
                          : "Choisir"}
                      </Button>
                    </div>
                  ))}
                </div>
                {catalog.data.items.length === 0 && (
                  <p className="py-6 text-sm text-muted-foreground">
                    Aucun résultat. Essayez un terme plus simple.
                  </p>
                )}
                <BankPagination
                  page={page}
                  pageSize={10}
                  total={catalog.data.total}
                  onChange={setPage}
                />
              </>
            )}
            <Collapsible>
              <CollapsibleTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  className="min-h-11 gap-2"
                >
                  <Settings2 className="size-4" />
                  Changer de référentiel
                </Button>
              </CollapsibleTrigger>
              <CollapsibleContent className="space-y-2 pt-2">
                <Label htmlFor="targeting-release">Référentiel utilisé</Label>
                <Select
                  value={version || catalog.data?.taxonomy_version_id || ""}
                  onValueChange={(value) => {
                    if (value) {
                      setVersion(value);
                      setPage(1);
                    }
                  }}
                >
                  <SelectTrigger id="targeting-release" className="min-h-11">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {catalog.data?.releases
                      .filter((r) => ["active", "draft"].includes(r.status))
                      .map((r) => (
                        <SelectItem key={r.id} value={r.id}>
                          {r.name}
                          {r.status === "draft" ? " · en préparation" : ""}
                        </SelectItem>
                      ))}
                  </SelectContent>
                </Select>
              </CollapsibleContent>
            </Collapsible>
          </div>
          <SheetFooter className="border-t px-6">
            <SheetClose asChild>
              <Button variant="outline" className="min-h-11">
                Fermer
              </Button>
            </SheetClose>
          </SheetFooter>
        </SheetContent>
      </Sheet>
      <Sheet
        open={Boolean(edited)}
        onOpenChange={(open) => {
          if (!open) setEditing(undefined);
        }}
      >
        <SheetContent
          side="bottom"
          className="mx-auto max-h-[90dvh] max-w-3xl rounded-t-2xl p-0"
        >
          <SheetHeader className="px-6">
            <SheetTitle>Détails du ciblage</SheetTitle>
            <SheetDescription>
              {edited?.skill_name || edited?.skill_code}
            </SheetDescription>
          </SheetHeader>
          {edited && (
            <TargetDetailForm
              key={edited.skill_id}
              tag={edited}
              allTags={tags}
              disabled={disabled}
              onApply={(values, confirm) =>
                applyDetail(edited, values, confirm)
              }
            />
          )}
        </SheetContent>
      </Sheet>
    </div>
  );
}

function TargetDetailForm({
  tag,
  allTags,
  disabled,
  onApply,
}: {
  tag: QuestionSkillTag;
  allTags: QuestionSkillTag[];
  disabled: boolean;
  onApply: (values: TargetDetailValues, confirm: boolean) => void;
}) {
  const form = useForm<TargetDetailValues>({
    resolver: zodResolver(detailSchema),
    defaultValues: {
      weight: tag.weight * 100,
      role: tag.role || "secondary",
      evidence_type: tag.context?.evidence_type || "DIRECT",
      rationale: tag.context?.rationale || "",
      evidence_quote: tag.context?.evidence_quote || "",
    },
  });
  const role = useWatch({ control: form.control, name: "role" });
  const submit = form.handleSubmit((values, event) => {
    const confirm =
      (event?.nativeEvent as SubmitEvent | undefined)?.submitter?.getAttribute(
        "value",
      ) === "confirm";
    const next = allTags.map((t) =>
      t.skill_id === tag.skill_id
        ? {
            ...t,
            weight: values.weight / 100,
            role: values.role,
            context: {
              ...t.context,
              weighting_model: weightingModel,
              evidence_type:
                values.role === "primary" ? "DIRECT" : values.evidence_type,
              rationale: values.rationale,
              evidence_quote: values.evidence_quote || null,
            },
          }
        : values.role === "primary" && t.role === "primary"
          ? { ...t, role: "secondary" as const }
          : t,
    );
    const issues = targetingProblems(next);
    if (confirm && issues.length) {
      form.setError("root", { message: issues[0] });
      return;
    }
    onApply(values, confirm);
  });
  return (
    <form
      onSubmit={submit}
      className="flex min-h-0 flex-1 flex-col overflow-hidden"
    >
      <div className="min-h-0 space-y-5 overflow-y-auto px-6 pb-6">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="detail-weight">
              Importance dans la question (%)
            </Label>
            <Input
              id="detail-weight"
              className="min-h-11"
              type="number"
              min={1}
              max={100}
              disabled={disabled}
              {...form.register("weight", { valueAsNumber: true })}
            />
            {form.formState.errors.weight && (
              <p role="alert" className="text-sm text-destructive">
                {form.formState.errors.weight.message}
              </p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="detail-role">Rôle de cette compétence</Label>
            <Controller
              control={form.control}
              name="role"
              render={({ field }) => (
                <Select
                  value={field.value}
                  disabled={disabled}
                  onValueChange={(value) => {
                    if (value) {
                      field.onChange(value);
                      if (value === "primary")
                        form.setValue("evidence_type", "DIRECT");
                    }
                  }}
                >
                  <SelectTrigger id="detail-role" className="min-h-11">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="primary">
                      Principale — au cœur de la question
                    </SelectItem>
                    <SelectItem value="secondary">
                      Complémentaire — nécessaire pour répondre
                    </SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
          </div>
        </div>
        <div className="space-y-2">
          <Label htmlFor="detail-rationale">
            Pourquoi avoir choisi cette compétence ?
          </Label>
          <Textarea
            id="detail-rationale"
            rows={4}
            disabled={disabled}
            {...form.register("rationale")}
          />
          <p className="text-xs text-muted-foreground">
            Expliquez ce qui départage les réponses. Une compétence simplement
            présente dans le document ne suffit pas.
          </p>
          {form.formState.errors.rationale && (
            <p role="alert" className="text-sm text-destructive">
              {form.formState.errors.rationale.message}
            </p>
          )}
        </div>
        <div className="space-y-2">
          <Label htmlFor="detail-quote">
            Indice dans le document ou les réponses
          </Label>
          <Textarea
            id="detail-quote"
            rows={3}
            disabled={disabled}
            {...form.register("evidence_quote")}
          />
        </div>
        <Collapsible>
          <CollapsibleTrigger asChild>
            <Button type="button" variant="ghost" className="min-h-11">
              Informations avancées
            </Button>
          </CollapsibleTrigger>
          <CollapsibleContent className="space-y-4 pt-3">
            <p className="break-all font-mono text-xs text-muted-foreground">
              {tag.skill_code}
            </p>
            <Label htmlFor="detail-evidence">Comment est-elle évaluée ?</Label>
            <Controller
              control={form.control}
              name="evidence_type"
              render={({ field }) => (
                <Select
                  value={field.value}
                  disabled={disabled || role === "primary"}
                  onValueChange={(value) => {
                    if (value) field.onChange(value);
                  }}
                >
                  <SelectTrigger id="detail-evidence" className="min-h-11">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="DIRECT">Directement évaluée</SelectItem>
                    <SelectItem value="SUPPORTING">Appui nécessaire</SelectItem>
                  </SelectContent>
                </Select>
              )}
            />
          </CollapsibleContent>
        </Collapsible>
        {form.formState.errors.root && (
          <Alert variant="destructive">
            <AlertTitle>Ciblage à compléter</AlertTitle>
            <AlertDescription>
              {form.formState.errors.root.message}
            </AlertDescription>
          </Alert>
        )}
      </div>
      <SheetFooter className="flex-row flex-wrap justify-end gap-2 border-t px-6">
        <SheetClose asChild>
          <Button type="button" variant="outline" className="min-h-11">
            Annuler
          </Button>
        </SheetClose>
        <Button
          type="submit"
          variant="outline"
          className="min-h-11"
          disabled={disabled}
          value="draft"
        >
          Terminer
        </Button>
        <Button
          type="submit"
          className="min-h-11"
          disabled={disabled}
          value="confirm"
        >
          Confirmer et terminer
        </Button>
      </SheetFooter>
    </form>
  );
}
