import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { bankKeys, listGroups } from "./api";
import { groupLabel, type BankStimulus } from "./contracts";
import { DocumentEditor } from "./DocumentEditor";
import { RichStimulus } from "./RichStimulus";
import type { QuestionItem } from "../../types";
import { BankError } from "./BankFeedback";

export function SharedQuestionDocument({
  question,
  onSaved,
  disabled = false,
}: {
  question: Partial<QuestionItem>;
  onSaved: (doc: BankStimulus) => void;
  disabled?: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const doc = question.stimulus;
  if (!doc?.id) return null;
  return (
    <Card className="rounded-2xl shadow-none">
      <CardHeader>
        <CardTitle className="text-lg">Document partagé</CardTitle>
        <CardDescription>
          {doc.title} · version {doc.version ?? 1}. Les groupes conservent les
          versions qu’ils ont choisies.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {doc.student_presentation ? (
          <RichStimulus
            presentation={doc.student_presentation}
            stimulusId={doc.id}
            version={doc.version}
          />
        ) : (
          <p className="whitespace-pre-wrap text-sm">
            {doc.content_text || doc.content}
          </p>
        )}
      </CardContent>
      <CardFooter>
        <Button
          type="button"
          variant="outline"
          className="min-h-11"
          disabled={disabled}
          onClick={() => setEditing(true)}
        >
          Modifier le document partagé
        </Button>
      </CardFooter>
      <DocumentEditor
        id={doc.id}
        open={editing}
        onOpenChange={setEditing}
        onSaved={onSaved}
      />
    </Card>
  );
}
export function QuestionBankContext({ questionId }: { questionId: string }) {
  const groups = useQuery({
    queryKey: [...bankKeys.groups, "question", questionId],
    queryFn: () => listGroups({ question_id: questionId, page_size: 5 }),
  });
  if (groups.isPending) return null;
  if (groups.isError)
    return (
      <BankError error={groups.error} onRetry={() => void groups.refetch()} />
    );
  return (
    <Card className="rounded-2xl shadow-none">
      <CardHeader>
        <CardTitle className="text-lg">Groupes associés</CardTitle>
        <CardDescription>
          Après une modification de la question, choisissez sa nouvelle version
          dans les groupes concernés.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {groups.data.items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Cette question n’appartient pas encore à un groupe.
          </p>
        ) : (
          groups.data.items.map((group) => (
            <div
              key={group.group_id}
              className="flex flex-wrap items-center justify-between gap-3"
            >
              <span className="text-sm">
                {groupLabel(group.snapshot)}{" "}
                <Badge variant="secondary">v{group.version}</Badge>
              </span>
              <Button asChild variant="outline" className="min-h-11">
                <Link to={`/admin/questions/groups/${group.group_id}`}>
                  Gérer le groupe
                </Link>
              </Button>
            </div>
          ))
        )}
      </CardContent>
      <CardFooter>
        <Button asChild variant="ghost" className="min-h-11">
          <Link to="/admin/questions/groups">
            Voir les groupes ({groups.data.total})
          </Link>
        </Button>
      </CardFooter>
    </Card>
  );
}
