import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import { Alert, AlertTitle, AlertDescription } from "@/components/ui/alert";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import type { QuestionItem } from "../../types";
import { getGroupPreview, listGroups } from "./api";
import { BankError } from "./BankFeedback";
import { PublicGroupView } from "./GroupPreview";

export function QuestionBankPreview({
  question,
}: {
  question: Partial<QuestionItem>;
}) {
  const groups = useQuery({
    queryKey: ["question-bank", "preview-context", question.id],
    queryFn: () => listGroups({ question_id: question.id, page_size: 100 }),
    enabled: Boolean(question.id),
  });
  const [choice, setChoice] = useState("");
  const selected =
    groups.data?.items.find((g) => g.group_id === choice) ||
    groups.data?.items[0];
  const preview = useQuery({
    queryKey: [
      "question-bank",
      "preview",
      selected?.group_id,
      selected?.version,
    ],
    queryFn: () => getGroupPreview(selected!.group_id, selected!.version),
    enabled: Boolean(selected),
  });
  const current = preview.data?.questions.find((q) => q.id === question.id);
  // Copy only explicit visible fields from the working editor; private answer flags never enter this model.
  const local = current && {
    ...current,
    prompt: question.prompt || "",
    options: (question.options || []).map((o, i) => ({
      id: o.id || `option-${i}`,
      content: o.content,
      order_index: i,
      stimulus_target: current.options.find((old) => old.id === o.id)
        ?.stimulus_target,
      image: current.options.find((old) => old.id === o.id)?.image,
    })),
  };
  return (
    <Tabs defaultValue="candidate">
      <TabsList className="h-auto">
        <TabsTrigger value="candidate" className="min-h-11">
          Vue candidat
        </TabsTrigger>
        <TabsTrigger value="correction" className="min-h-11">
          Correction
        </TabsTrigger>
      </TabsList>
      <TabsContent value="candidate" className="space-y-4 pt-4">
        {groups.isPending || (selected && preview.isPending) ? (
          <Skeleton className="h-72" />
        ) : groups.isError || preview.isError ? (
          <BankError error={groups.error || preview.error} />
        ) : !selected ? (
          <Alert>
            <AlertTitle>Contexte de groupe manquant</AlertTitle>
            <AlertDescription>
              Associez cette question à un groupe pour prévisualiser tous ses
              documents.
              <Button asChild variant="outline" className="mt-3 min-h-11">
                <Link to="/admin/questions/groups">Gérer les groupes</Link>
              </Button>
            </AlertDescription>
          </Alert>
        ) : (
          <>
            <Alert>
              <AlertTitle>Brouillon dans son contexte documentaire</AlertTitle>
              <AlertDescription>
                L’énoncé et les options reflètent votre éditeur. Les documents
                restent ceux de la version enregistrée du groupe.
                <Button asChild variant="ghost" className="min-h-11">
                  <Link to={`/admin/questions/groups/${selected.group_id}`}>
                    Actualiser le contexte dans le groupe
                  </Link>
                </Button>
              </AlertDescription>
            </Alert>
            {groups.data && groups.data.items.length > 1 && (
              <Select value={selected.group_id} onValueChange={setChoice}>
                <SelectTrigger
                  aria-label="Groupe à prévisualiser"
                  className="min-h-11"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {groups.data.items.map((g) => (
                    <SelectItem key={g.group_id} value={g.group_id}>
                      {g.snapshot.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            {preview.data && (
              <PublicGroupView
                preview={{ ...preview.data, questions: local ? [local] : [] }}
              />
            )}
          </>
        )}
      </TabsContent>
      <TabsContent value="correction" className="space-y-4 pt-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">
              Réponse attendue en cours de révision
            </CardTitle>
            <CardDescription>
              Cette vue est réservée à la préparation éditoriale.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {!(question.options || []).some((o) => o.is_correct) && (
              <p>Réponse non définie.</p>
            )}
            {(question.options || [])
              .filter((o) => o.is_correct)
              .map((option, i) => (
                <p key={option.id || i} className="font-medium">
                  {option.content}
                </p>
              ))}
            <p className="whitespace-pre-wrap text-sm text-muted-foreground">
              {question.explanation || "Explication à compléter."}
            </p>
          </CardContent>
        </Card>
      </TabsContent>
    </Tabs>
  );
}
