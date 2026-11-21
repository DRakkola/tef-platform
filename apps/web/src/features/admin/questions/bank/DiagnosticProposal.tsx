import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { apiClient, ApiError } from "@/core/api";
import { Button } from "@/components/ui/button";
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
import { Skeleton } from "@/components/ui/skeleton";
import { BankError } from "./BankFeedback";
import type { QuestionItem, QuestionSkillTag } from "../../types";

const referenceSchema = z.object({
  prompt: z.string(),
  instructions: z.string().nullable(),
  response_type: z.string(),
  task_type_id: z.guid().nullable(),
  stimulus_id: z.guid().nullable(),
  stimulus_version: z.number().int().positive().nullable(),
  options: z.array(
    z.object({
      id: z.guid(),
      content: z.string(),
      order_index: z.number().int(),
      is_correct: z.boolean(),
    }),
  ),
  skill_tags: z.array(
    z.object({
      skill_id: z.guid(),
      role: z.string(),
      weight: z.number(),
      context: z.record(z.string(), z.json()).nullable(),
    }),
  ),
});
const schema = z.object({
  question_id: z.guid(),
  question_version: z.number().int().positive(),
  taxonomy_version_id: z.guid(),
  source_record_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  applicable: z.boolean(),
  reasons: z.array(z.string()),
  flags: z.array(z.string()),
  reference: referenceSchema,
  tags: z
    .array(
      z.object({
        skill_id: z.guid(),
        skill_code: z.string(),
        skill_name: z.string(),
        taxonomy_version_id: z.guid(),
        dimension: z.string(),
        role: z.enum(["primary", "secondary"]),
        weight: z.number().positive().max(1),
        context: z.object({
          weighting_model: z.literal("question_diagnostic_v1"),
          evidence_type: z.enum(["DIRECT", "SUPPORTING"]),
          rationale: z.string().min(12).max(2000),
          evidence_quote: z.string().max(2000).nullable().optional(),
          basis: z.literal("EDITORIAL_PROPOSAL"),
        }),
      }),
    )
    .min(1)
    .max(5),
});
function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object")
    return Object.fromEntries(
      Object.entries(value)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([key, item]) => [key, canonical(item)]),
    );
  return value ?? null;
}
function proposalDraftMatches(
  question: Partial<QuestionItem>,
  reference: z.infer<typeof referenceSchema>,
  contentOnly = false,
) {
  const actual = {
    prompt: question.prompt || "",
    instructions: question.instructions || null,
    response_type:
      question.response_type || question.question_type || "single_choice",
    task_type_id: question.task_type_id || null,
    stimulus_id: question.stimulus_id || null,
    stimulus_version: question.stimulus?.version || null,
    options: (question.options || [])
      .map((o, index) => ({
        id: o.id || "",
        content: o.content,
        order_index: o.order_index ?? index,
        is_correct: o.is_correct,
      }))
      .sort((a, b) => a.order_index - b.order_index),
    skill_tags: (question.skill_tags || [])
      .map((t) => ({
        skill_id: t.skill_id,
        role: t.role || "primary",
        weight: t.weight,
        context: t.context || null,
      }))
      .sort((a, b) => a.skill_id.localeCompare(b.skill_id)),
  };
  if (contentOnly) {
    actual.skill_tags = [];
    reference = { ...reference, skill_tags: [] };
  }
  return (
    JSON.stringify(canonical(actual)) === JSON.stringify(canonical(reference))
  );
}
export const flagLabels: Record<string, string> = {
  ANSWER_AMBIGUITY_REVIEW:
    "Vérifiez que le contexte permet une seule réponse correcte.",
  DEICTIC_REFERENCE_REVIEW:
    "Vérifiez les repères temporels et les formes acceptables dans le discours rapporté.",
  UNRESOLVED_SOURCE_ANSWER:
    "La réponse correcte de la source doit être établie.",
  ANSWER_KEY_MISSING: "La réponse correcte de la source doit être établie.",
  SOURCE_EDITORIAL_SUFFIX_EXCLUDED:
    "Conservez l’exclusion de la note éditoriale dans l’affichage candidat.",
  LEXICAL_NATURALNESS_REVIEW:
    "Vérifiez la formulation et le choix lexical attendus.",
  ILLUSTRATIVE_TREND:
    "Le graphique est illustratif : sa tendance peut être évaluée, ses valeurs inventées ne constituent pas une mesure de précision numérique.",
};
export function DiagnosticProposal({
  question,
  disabled,
  onLoad,
}: {
  question: Partial<QuestionItem>;
  disabled?: boolean;
  onLoad: (tags: QuestionSkillTag[], releaseId: string) => void;
}) {
  const eligibleSource = Boolean(
    question.id &&
    question.external_id?.startsWith("USR:CE:001:Q:") &&
    question.bank_payload,
  );
  const query = useQuery({
    queryKey: ["diagnostic-proposal", question.id, question.version],
    queryFn: async () =>
      schema.parse(
        await apiClient<unknown>(
          `/admin/taxonomy/questions/${question.id}/proposal`,
        ),
      ),
    enabled: eligibleSource,
    retry: false,
    refetchOnWindowFocus: false,
  });
  if (!eligibleSource) return null;
  if (query.isPending)
    return (
      <Skeleton
        className="h-24"
        aria-label="Chargement de la proposition de cibles"
      />
    );
  if (query.isError) {
    if (
      query.error instanceof ApiError &&
      query.error.code === "PROPOSAL_NOT_AVAILABLE"
    )
      return null;
    return (
      <BankError error={query.error} onRetry={() => void query.refetch()} />
    );
  }
  const proposal = query.data;
  const matches =
    question.version === proposal.question_version &&
    proposalDraftMatches(question, proposal.reference);
  const normalizeTags = (
    tags: readonly {
      skill_id: string;
      role?: string;
      weight: number;
      context?: unknown;
    }[],
  ) =>
    tags
      .map((tag) => ({
        skill_id: tag.skill_id,
        role: tag.role || "primary",
        weight: tag.weight,
        context: tag.context || null,
      }))
      .sort((a, b) => a.skill_id.localeCompare(b.skill_id));
  const loaded =
    JSON.stringify(canonical(normalizeTags(question.skill_tags || []))) ===
    JSON.stringify(canonical(normalizeTags(proposal.tags)));
  const contentMatches = proposalDraftMatches(
    question,
    proposal.reference,
    true,
  );
  const flags = [
    ...new Set(
      proposal.flags.map((flag) => flagLabels[flag.split(":")[0]!] || flag),
    ),
  ];
  return (
    <Card className="rounded-2xl bg-muted/20 shadow-none">
      <CardHeader>
        <CardTitle className="text-base">Proposition éditoriale V2</CardTitle>
        <CardDescription>
          Préparée à partir de la source importée. Le chargement remplit vos
          cibles de travail ; leur justification, leur poids et leur validation
          restent à vérifier.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-3">
          {proposal.tags.map((tag) => (
            <div
              key={tag.skill_id}
              className="flex items-start justify-between gap-3 text-sm"
            >
              <span>
                {tag.skill_name}
                <Badge variant="secondary" className="ml-2">
                  {tag.role === "primary" ? "Principale" : "Appui"}
                </Badge>
              </span>
              <span className="shrink-0 font-medium">
                {Math.round(tag.weight * 100)} %
              </span>
            </div>
          ))}
        </div>
        {flags.length > 0 && (
          <Alert>
            <AlertTitle>Points à vérifier dans la source initiale</AlertTitle>
            <AlertDescription>
              {flags.map((text) => (
                <p key={text}>{text}</p>
              ))}
            </AlertDescription>
          </Alert>
        )}
        {proposal.reasons.length > 0 && (
          <Alert>
            <AlertTitle>Votre travail est conservé</AlertTitle>
            <AlertDescription>
              {proposal.reasons.map((reason) => (
                <p key={reason}>{reason}</p>
              ))}
            </AlertDescription>
          </Alert>
        )}
        {!matches && !(loaded && contentMatches) && (
          <Alert>
            <AlertTitle>Modifications locales détectées</AlertTitle>
            <AlertDescription>
              La proposition ne remplacera pas vos changements d’énoncé, de
              réponses ou de cibles. Enregistrez ou rétablissez ces changements
              avant de reprendre cette proposition.
            </AlertDescription>
          </Alert>
        )}
      </CardContent>
      <CardFooter className="flex-wrap gap-3">
        <Button
          type="button"
          variant="outline"
          className="min-h-11"
          disabled={disabled || !proposal.applicable || !matches || loaded}
          onClick={() =>
            onLoad(
              proposal.tags.map((tag) => ({
                ...tag,
                context: { ...tag.context, basis: "EDITORIAL_PROPOSAL" },
              })),
              proposal.taxonomy_version_id,
            )
          }
        >
          {loaded && contentMatches
            ? "Proposition déjà chargée"
            : "Charger les cibles proposées"}
        </Button>
        <Button
          type="button"
          variant="ghost"
          className="min-h-11"
          onClick={() => void query.refetch()}
        >
          Actualiser la proposition
        </Button>
      </CardFooter>
    </Card>
  );
}
