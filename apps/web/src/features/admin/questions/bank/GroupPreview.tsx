import { AudioPlayer } from "@/components/common/AudioPlayer";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { documentAssets, getGroupPreview } from "./api";
import { safeMediaUrl } from "./mediaSafety";
import { BankError } from "./BankFeedback";
import { RichStimulus } from "./RichStimulus";
import type { PublicPreview } from "./contracts";
import { records } from "./documentSource";
import { AnswerGroup } from "@/features/assessments/components/AnswerGroup";

type Document = PublicPreview["stimuli"][number];
function DocumentView({ document }: { document: Document }) {
  const audio = useQuery({
    queryKey: ["question-bank", "assets", document.id, document.version],
    queryFn: () => documentAssets(document.id, document.version),
    enabled: Boolean(document.audio_assets?.length),
    staleTime: 120000,
    refetchInterval: document.audio_assets?.length ? 240000 : false,
  });
  const audioAssets = audio.data?.items.filter(
    (asset) => asset.media_type.startsWith("audio/") && safeMediaUrl(asset.url),
  ) ?? [];
  return (
    <article
      className="bank-source-document whitespace-pre-wrap"
      aria-label="Document candidat"
    >
      {document.student_presentation ? (
        <RichStimulus
          presentation={document.student_presentation}
          stimulusId={document.id}
          version={document.version}
        />
      ) : document.content_text}
      {document.audio_assets?.length ? (
        audio.isPending ? (
          <Skeleton className="h-12" />
        ) : audio.isError ? (
          <BankError error={audio.error} onRetry={() => void audio.refetch()} />
        ) : audioAssets.length ? (
          audioAssets.map((asset) => (
              <AudioPlayer
                variant="inline"
                key={asset.path}
                src={asset.url}
                title="Document d’écoute"
              />
            ))
        ) : (
          <Alert>
            <AlertTitle>Audio indisponible</AlertTitle>
            <AlertDescription>Aucun enregistrement n’est associé à ce document.</AlertDescription>
          </Alert>
        )
      ) : null}
    </article>
  );
}
const refKey = (ref: { id: string; revision: number }) =>
  `${ref.id}@${ref.revision}`;
export function GroupPreview({
  id,
  version,
}: {
  id: string;
  version?: number;
}) {
  const preview = useQuery({
    queryKey: ["question-bank", "preview", id, version],
    queryFn: () => getGroupPreview(id, version),
  });
  if (preview.isPending)
    return (
      <Skeleton className="h-72 w-full" aria-label="Chargement de l’aperçu" />
    );
  if (preview.isError)
    return (
      <BankError error={preview.error} onRetry={() => void preview.refetch()} />
    );
  return (
    <PublicGroupView
      key={`${id}:${preview.data.version}`}
      preview={preview.data}
    />
  );
}
export function PublicGroupView({ preview }: { preview: PublicPreview }) {
  const documents = new Map(
    preview.stimuli
      .filter((s) => s.reference)
      .map((s) => [refKey(s.reference!), s]),
  );
  const optionDocs = new Set(
    preview.questions.flatMap((q) =>
      q.options.flatMap((o) =>
        o.stimulus_target ? [refKey(o.stimulus_target.stimulus)] : [],
      ),
    ),
  );
  return (
    <div className="space-y-6">
      <Alert>
        <AlertTitle>Aperçu candidat · version {preview.version}</AlertTitle>
        <AlertDescription>
          Les sélections restent locales à cet aperçu et ne sont pas
          enregistrées.
        </AlertDescription>
      </Alert>
      {preview.instruction && (
        <p className="whitespace-pre-wrap text-base font-medium">
          {preview.instruction}
        </p>
      )}
      <div className="grid items-start gap-5 lg:grid-cols-2">
        {preview.stimuli
          .filter((s) => !s.reference || !optionDocs.has(refKey(s.reference)))
          .map((s) => (
            <div
              key={s.id}
              className={
                s.student_presentation?.document_type === "REPORT_INTRO"
                  ? "lg:col-span-2"
                  : ""
              }
            >
              {s.display_label && (
                <p className="mb-2 text-sm font-medium">{s.display_label}</p>
              )}
              <DocumentView document={s} />
            </div>
          ))}
      </div>
      {preview.questions.map((question, index) => (
        <CandidateQuestion
          key={`${question.id}:${question.version}`}
          question={question}
          index={index}
          documents={documents}
        />
      ))}
    </div>
  );
}
function CandidateQuestion({
  question,
  index,
  documents,
}: {
  question: PublicPreview["questions"][number];
  index: number;
  documents: Map<string, Document>;
}) {
  const [selected, setSelected] = useState<string[]>([]);
  const config = question.response_config;
  const [order, setOrder] = useState(records(config.items));
  const move = (from: number, to: number) =>
    setOrder((previous) => {
      const next = [...previous];
      [next[from], next[to]] = [next[to]!, next[from]!];
      return next;
    });
  const label = `Réponse à la question ${index + 1}`;
  const imageChoices = question.options.some((option) => option.image);
  const multiple = question.response_type === "multiple_choice";
  const choose = (id: string) => setSelected((previous) => multiple
    ? previous.includes(id) ? previous.filter((value) => value !== id) : [...previous, id]
    : [id]);
  return (
    <Card className="rounded-2xl shadow-none">
      <CardHeader>
        <CardDescription>Question {index + 1}</CardDescription>
        <CardTitle className="whitespace-pre-wrap text-base leading-relaxed">
          {question.prompt}
        </CardTitle>
        {question.instructions && (
          <CardDescription className="whitespace-pre-wrap">
            {question.instructions}
          </CardDescription>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {question.response_type === "long_text" && (
          <Alert>
            <AlertTitle>Consignes de production</AlertTitle>
            <AlertDescription>
              {typeof config.purpose === "string" && <p>{config.purpose}</p>}
              {typeof config.audience === "string" && (
                <p>Destinataire : {config.audience}</p>
              )}
              {Array.isArray(config.requirements) &&
                config.requirements.map((value, i) => (
                  <p key={i}>{String(value)}</p>
                ))}
              {typeof config.max_words === "number" && (
                <p>{config.max_words} mots maximum.</p>
              )}
            </AlertDescription>
          </Alert>
        )}
        {["single_choice", "multiple_choice"].includes(
          question.response_type,
        ) && (imageChoices ? (
          <AnswerGroup
            questionId={question.id}
            prompt={question.prompt}
            options={question.options}
            selectedOptionId={selected[0]}
            selectedOptionIds={selected}
            multiple={multiple}
            onSelect={choose}
            assetEndpoint={`/admin/content/questions/${question.id}/option-images?version=${question.version}&page_size=100`}
          />
        ) : (
          <div
            role="group"
            aria-label={label}
            className="grid gap-4 sm:grid-cols-2"
          >
            {question.options.map((option, i) => {
              const doc = option.stimulus_target
                ? documents.get(refKey(option.stimulus_target.stimulus))
                : undefined;
              return (
                <div key={option.id} className="space-y-3">
                  <Button
                    type="button"
                    variant={
                      selected.includes(option.id) ? "secondary" : "outline"
                    }
                    aria-pressed={selected.includes(option.id)}
                    className="min-h-11 h-auto w-full justify-start whitespace-normal px-4 py-3 text-left"
                    onClick={() => choose(option.id)}
                  >
                    {String.fromCharCode(65 + i)}. {option.content}
                  </Button>
                  {doc && <DocumentView document={doc} />}
                </div>
              );
            })}
          </div>
        ))}
        {question.response_type === "short_text" && (
          <div className="space-y-2">
            <Label htmlFor={`response-${question.id}`}>{label}</Label>
            <Input
              id={`response-${question.id}`}
              className="min-h-11"
              maxLength={
                typeof config.max_characters === "number"
                  ? config.max_characters
                  : undefined
              }
            />
          </div>
        )}
        {question.response_type === "long_text" && (
          <div className="space-y-2">
            <Label htmlFor={`response-${question.id}`}>
              Votre texte
              {typeof config.min_words === "number"
                ? ` · ${config.min_words} mots minimum`
                : ""}
            </Label>
            <Textarea id={`response-${question.id}`} rows={8} />
          </div>
        )}
        {question.response_type === "matching" &&
          records(config.left_items).map((item) => (
            <div key={String(item.item_id)} className="space-y-2">
              <Label htmlFor={`${question.id}-${String(item.item_id)}`}>
                {String(item.content)}
              </Label>
              <Select>
                <SelectTrigger
                  id={`${question.id}-${String(item.item_id)}`}
                  className="min-h-11"
                >
                  <SelectValue placeholder="Choisir une correspondance" />
                </SelectTrigger>
                <SelectContent>
                  {records(config.right_items).map((right) => (
                    <SelectItem
                      key={String(right.item_id)}
                      value={String(right.item_id)}
                    >
                      {String(right.content)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          ))}
        {question.response_type === "ordering" &&
          order.map((item, i) => (
            <div
              key={String(item.item_id)}
              className="flex items-center justify-between gap-3 rounded-xl bg-muted/40 p-3"
            >
              <span>{String(item.content)}</span>
              <div className="flex">
                <Button
                  variant="ghost"
                  size="icon"
                  className="min-h-11 min-w-11"
                  aria-label={`Monter l’élément ${i + 1}`}
                  disabled={i === 0}
                  onClick={() => move(i, i - 1)}
                >
                  <ArrowUp className="size-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="min-h-11 min-w-11"
                  aria-label={`Descendre l’élément ${i + 1}`}
                  disabled={i === order.length - 1}
                  onClick={() => move(i, i + 1)}
                >
                  <ArrowDown className="size-4" />
                </Button>
              </div>
            </div>
          ))}
        {question.response_type === "gap_fill" &&
          records(config.gaps).map((gap, i) => (
            <div key={String(gap.gap_id)} className="space-y-2">
              <Label htmlFor={`${question.id}-${String(gap.gap_id)}`}>
                Trou {i + 1}
              </Label>
              {gap.input_type === "CHOICE" ? (
                <Select>
                  <SelectTrigger
                    id={`${question.id}-${String(gap.gap_id)}`}
                    className="min-h-11"
                  >
                    <SelectValue placeholder="Choisir une réponse" />
                  </SelectTrigger>
                  <SelectContent>
                    {records(gap.options).map((option) => (
                      <SelectItem
                        key={String(option.id)}
                        value={String(option.id)}
                      >
                        {String(option.content)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Input
                  id={`${question.id}-${String(gap.gap_id)}`}
                  className="min-h-11"
                />
              )}
            </div>
          ))}
        {["spoken_response", "interaction"].includes(
          question.response_type,
        ) && (
          <Alert>
            <AlertTitle>Consigne orale</AlertTitle>
            <AlertDescription>
              {typeof config.learner_role === "string" && (
                <p>Votre rôle : {config.learner_role}</p>
              )}
              {typeof config.objective === "string" && (
                <p>{config.objective}</p>
              )}
              {typeof config.preparation_seconds === "number" && (
                <p>Préparation : {config.preparation_seconds} secondes.</p>
              )}
              {typeof config.max_recording_seconds === "number" && (
                <p>Durée maximale : {config.max_recording_seconds} secondes.</p>
              )}
              {Array.isArray(config.requirements) &&
                config.requirements.map((value, i) => (
                  <p key={i}>{String(value)}</p>
                ))}
              <p>L’enregistrement et l’échange oral se déroulent en session.</p>
            </AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  );
}
