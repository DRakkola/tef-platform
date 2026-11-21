import { useCallback, useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm, Controller, useWatch } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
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
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import {
  bankKeys,
  documentAssets,
  getDocument,
  listGroups,
  saveDocument,
} from "./api";
import {
  documentTypes,
  modalityLabels,
  modalitySchema,
  presentationSchema,
  type BankStimulus,
  type Presentation,
  type RichBlock,
} from "./contracts";
import { BankError } from "./BankFeedback";
import { RichStimulus } from "./RichStimulus";
import { SourceBlocksEditor } from "./SourceBlocksEditor";
import { compilePresentation } from "./documentSource";

const schema = z.object({
  title: z.string().trim().min(1, "Donnez un titre au document.").max(255),
  modality: modalitySchema,
  document_type: z.enum(documentTypes),
  markdown: z.string().min(1, "Renseignez le document affiché.").max(100000),
});
type Values = z.infer<typeof schema>;
const defaultPresentation: Presentation = {
  version: "tef.stimulus.presentation.v1.0.0",
  format: "GFM",
  document_type: "PUBLIC_NOTICE",
  markdown: "",
  source_block_ids: ["P:MAIN"],
  gap_tokens: [],
  asset_refs: [],
  data_basis: "SOURCE_TEXT",
};
const typeLabels: Partial<Record<Presentation["document_type"], string>> = {
  EMAIL: "Courriel",
  E_TICKET: "Billet électronique",
  EVENT_TICKET: "Billet d’événement",
  PUBLIC_NOTICE: "Avis public",
  NOTICE_SIGN: "Affiche / panneau",
  INTERNAL_MEMO: "Note interne",
  PRESS_ARTICLE: "Article de presse",
  ARTICLE_EXCERPT: "Extrait d’article",
  REGULATIONS: "Règlement",
  PROCEDURE: "Procédure",
  CONTRACT_EXCERPT: "Extrait de contrat",
  CHART: "Graphique",
  CLOZE_SENTENCE: "Phrase à compléter",
  CLOZE_DOCUMENT: "Texte à compléter",
  REPORT_INTRO: "Introduction de rapport",
  DELIVERY_NOTICE: "Avis de livraison",
  APPOINTMENT_NOTICE: "Confirmation de rendez-vous",
  ENROLMENT_NOTICE: "Avis d’inscription",
  SERVICE_NOTICE: "Avis de service",
  PROPERTY_LISTING: "Annonce immobilière",
  CLASSIFIED_AD: "Petite annonce",
  JOB_AD: "Offre d’emploi",
  PRODUCT_LISTING: "Fiche produit",
  SERVICE_LISTING: "Offre de service",
  TRAVEL_OFFER: "Offre de voyage",
  RESTAURANT_LISTING: "Annonce de restaurant",
  BOOK_LISTING: "Présentation de livre",
  PET_AD: "Annonce animalière",
  PUBLIC_BULLETIN: "Bulletin public",
};

export function DocumentEditor({
  id,
  open,
  onOpenChange,
  onSaved,
}: {
  id?: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSaved?: (doc: BankStimulus) => void;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="bottom"
        className="inset-x-0 mx-auto max-h-[92dvh] max-w-5xl rounded-t-2xl p-0"
      >
        <SheetHeader className="px-6">
          <SheetTitle>
            {id ? "Modifier le document partagé" : "Créer un document partagé"}
          </SheetTitle>
          <SheetDescription>
            L’affichage candidat et la source restent associés à une version du
            document.
          </SheetDescription>
        </SheetHeader>
        {open && (
          <DocumentForm
            key={id || "new"}
            id={id}
            onSaved={(doc) => {
              onSaved?.(doc);
              onOpenChange(false);
            }}
          />
        )}
      </SheetContent>
    </Sheet>
  );
}
function DocumentForm({
  id,
  onSaved,
}: {
  id?: string;
  onSaved: (doc: BankStimulus) => void;
}) {
  const client = useQueryClient();
  const document = useQuery({
    queryKey: [...bankKeys.documents, id],
    queryFn: () => getDocument(id!),
    enabled: Boolean(id),
    refetchOnWindowFocus: false,
  });
  const usage = useQuery({
    queryKey: [...bankKeys.groups, "document", id],
    queryFn: () => listGroups({ stimulus_id: id, page_size: 1 }),
    enabled: Boolean(id),
  });
  const [original, setOriginal] = useState<BankStimulus>();
  const [presentation, setPresentation] = useState(defaultPresentation);
  const [blocks, setBlocks] = useState<RichBlock[]>([
    {
      block_id: "P:MAIN",
      type: "paragraph",
      audience: "CANDIDATE",
      runs: [{ type: "text", text: "" }],
    },
  ]);
  const [needsSync, setNeedsSync] = useState(!id);
  const [localError, setLocalError] = useState<unknown>();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: "",
      modality: "reading",
      document_type: "PUBLIC_NOTICE",
      markdown: "",
    },
  });
  const values = useWatch({ control: form.control }) as Values;
  const assets = useQuery({
    queryKey: ["question-bank", "assets", id, original?.version],
    queryFn: () => documentAssets(id!, original?.version),
    enabled: Boolean(id && original?.student_presentation?.asset_refs.length),
    staleTime: 120000,
  });
  const { reset } = form;
  const load = useCallback(
    (doc: BankStimulus) => {
      const source = doc.content_blocks || [
        {
          block_id: "P:MAIN",
          type: "paragraph" as const,
          audience: "CANDIDATE" as const,
          runs: [{ type: "text", text: doc.content_text || doc.content || "" }],
        },
      ];
      const view = doc.student_presentation || {
        ...defaultPresentation,
        markdown: doc.content_text || doc.content || "",
        source_block_ids: source
          .filter((b) => b.audience === "CANDIDATE")
          .map((b) => b.block_id),
      };
      setOriginal(doc);
      setBlocks(source);
      setPresentation(view);
      setNeedsSync(false);
      reset({
        title: doc.title,
        modality: doc.modality,
        document_type: view.document_type,
        markdown: view.markdown,
      });
    },
    [reset],
  );
  useEffect(() => {
    if (document.data && !original) load(document.data);
  }, [document.data, original, load]); // Initialize once; background refetches never overwrite edits.
  const mutation = useMutation({
    mutationFn: (payload: unknown) => saveDocument(id, payload),
    onSuccess: (doc) => {
      client.setQueryData([...bankKeys.documents, id], doc);
      void client.invalidateQueries({ queryKey: bankKeys.all });
      onSaved(doc);
    },
  });
  const submit = form.handleSubmit(
    (values) => {
      try {
        if (needsSync)
          throw new Error(
            "Actualisez l’affichage à partir de la source avant d’enregistrer.",
          );
        const source = blocks;
        const view = presentationSchema.parse({
          ...presentation,
          document_type: values.document_type,
          markdown: values.markdown,
        });
        mutation.mutate({
          title: values.title,
          modality: values.modality,
          content_type: original?.content_type || "DOCUMENT",
          content_blocks: source,
          student_presentation: view,
          ...(id ? { expected_version: original!.version } : {}),
        });
      } catch (error) {
        setLocalError(error);
      }
    },
    (errors) =>
      setLocalError(
        new Error(
          Object.entries(errors)
            .map(([field, error]) => `${field}: ${error.message}`)
            .join(" · "),
        ),
      ),
  );
  if (id && document.isPending) return <Skeleton className="m-6 h-64" />;
  if (document.isError)
    return (
      <div className="p-6">
        <BankError
          error={document.error}
          onRetry={() => void document.refetch()}
        />
      </div>
    );
  return (
    <form
      onSubmit={submit}
      className="flex min-h-0 flex-1 flex-col overflow-hidden"
    >
      <div className="min-h-0 space-y-5 overflow-y-auto px-6 pb-6">
        {original && (
          <Alert>
            <AlertTitle>
              Version {original.version} · {usage.data?.total ?? "…"} groupe(s)
              associé(s)
            </AlertTitle>
            <AlertDescription>
              Les groupes gardent leur version actuelle. Après cette
              modification, choisissez la nouvelle version dans chaque groupe
              concerné.
            </AlertDescription>
          </Alert>
        )}
        {(localError || mutation.error) && (
          <BankError
            error={localError || mutation.error}
            onRetry={
              id
                ? () => {
                    void document.refetch().then((result) => {
                      if (result.data) load(result.data);
                    });
                    setLocalError(undefined);
                    mutation.reset();
                  }
                : undefined
            }
          />
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="document-title">Titre de gestion</Label>
            <Input
              id="document-title"
              className="min-h-11"
              {...form.register("title")}
            />
            {form.formState.errors.title && (
              <p role="alert" className="text-sm text-destructive">
                {form.formState.errors.title.message}
              </p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="document-modality">Modalité</Label>
            <Controller
              control={form.control}
              name="modality"
              render={({ field }) => (
                <Select
                  value={field.value}
                  onValueChange={(value) => {
                    if (value) field.onChange(value);
                  }}
                >
                  <SelectTrigger id="document-modality" className="min-h-11">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(modalityLabels).map(([value, title]) => (
                      <SelectItem key={value} value={value}>
                        {title}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
          </div>
        </div>
        <Tabs defaultValue={id ? "presentation" : "source"}>
          <TabsList className="flex h-auto flex-wrap justify-start">
            <TabsTrigger className="min-h-11" value="presentation">
              Document affiché
            </TabsTrigger>
            <TabsTrigger className="min-h-11" value="source">
              Contenu source
            </TabsTrigger>
            <TabsTrigger className="min-h-11" value="preview">
              Aperçu candidat
            </TabsTrigger>
          </TabsList>
          <TabsContent value="presentation" className="space-y-4 pt-3">
            <Label htmlFor="document-template">Type de document</Label>
            <Controller
              control={form.control}
              name="document_type"
              render={({ field }) => (
                <Select
                  value={field.value}
                  onValueChange={(value) => {
                    if (value) field.onChange(value);
                  }}
                >
                  <SelectTrigger id="document-template" className="min-h-11">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {documentTypes.map((type) => (
                      <SelectItem key={type} value={type}>
                        {typeLabels[type]}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            />
            <Label htmlFor="document-markdown">
              Contenu mis en forme (Markdown)
            </Label>
            <Textarea
              id="document-markdown"
              rows={15}
              className="font-mono text-sm"
              {...form.register("markdown")}
            />
            {form.formState.errors.markdown && (
              <p role="alert" className="text-sm text-destructive">
                {form.formState.errors.markdown.message}
              </p>
            )}
          </TabsContent>
          <TabsContent value="source" className="space-y-4 pt-3">
            <SourceBlocksEditor
              blocks={blocks}
              references={presentation.source_block_ids}
              onReferenceChange={(ids) => {
                setPresentation((previous) => ({
                  ...previous,
                  source_block_ids: ids,
                }));
                setNeedsSync(true);
              }}
              onChange={(next) => {
                setBlocks(next);
                setNeedsSync(true);
              }}
            />
            {needsSync && (
              <Alert>
                <AlertTitle>La source a été modifiée</AlertTitle>
                <AlertDescription>
                  Vérifiez le document affiché et ses repères. Les extraits
                  volontairement exclus ne sont pas réintroduits
                  automatiquement.
                </AlertDescription>
              </Alert>
            )}
            {id && original?.student_presentation ? (
              <Label className="flex min-h-11 items-center gap-3">
                <Checkbox
                  checked={!needsSync}
                  onCheckedChange={(checked) => setNeedsSync(checked !== true)}
                />
                J’ai vérifié la cohérence de l’affichage candidat avec la
                source.
              </Label>
            ) : (
              <Button
                type="button"
                variant="outline"
                className="min-h-11"
                disabled={assets.isFetching}
                onClick={() => {
                  try {
                    const next = compilePresentation(
                      blocks,
                      presentation,
                      assets.data?.items || [],
                    );
                    setPresentation(next);
                    form.setValue("markdown", next.markdown, {
                      shouldDirty: true,
                    });
                    setNeedsSync(false);
                    setLocalError(undefined);
                  } catch (error) {
                    setLocalError(error);
                  }
                }}
              >
                Composer l’affichage à partir de la source
              </Button>
            )}
          </TabsContent>
          <TabsContent value="preview" className="pt-3">
            <RichStimulus
              stimulusId={id}
              version={original?.version}
              presentation={{
                ...presentation,
                document_type: values.document_type,
                markdown: values.markdown,
              }}
            />
          </TabsContent>
        </Tabs>
      </div>
      <SheetFooter className="flex-row justify-end border-t px-6">
        <SheetClose asChild>
          <Button type="button" variant="outline" className="min-h-11">
            Annuler
          </Button>
        </SheetClose>
        <Button
          type="submit"
          className="min-h-11"
          disabled={mutation.isPending || needsSync}
        >
          {mutation.isPending
            ? "Enregistrement…"
            : id
              ? "Enregistrer une nouvelle version"
              : "Créer le document"}
        </Button>
      </SheetFooter>
    </form>
  );
}
