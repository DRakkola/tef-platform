import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
} from "@/components/ui/card";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
  SheetClose,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchQuestions } from "../../api";
import type { QuestionItem } from "../../types";
import { listDocuments } from "./api";
import type { BankStimulus } from "./contracts";
import { BankError, BankPagination } from "./BankFeedback";

type Props = {
  open: boolean;
  onOpenChange: (value: boolean) => void;
  modality: string;
  selected: string[];
} & (
  | { kind: "document"; onSelect: (doc: BankStimulus) => void }
  | { kind: "question"; onSelect: (question: QuestionItem) => void }
);
export function EntityPicker(props: Props) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: [
      "question-bank",
      "picker",
      props.kind,
      props.modality,
      search,
      page,
    ],
    queryFn: async () =>
      props.kind === "document"
        ? listDocuments({ modality: props.modality, search, page })
        : fetchQuestions({
            modality: props.modality,
            search,
            page,
            page_size: 15,
          }),
    enabled: props.open,
  });
  return (
    <Sheet open={props.open} onOpenChange={props.onOpenChange}>
      <SheetContent
        side="bottom"
        className="mx-auto max-h-[85dvh] max-w-3xl rounded-t-2xl p-0"
      >
        <SheetHeader className="px-6">
          <SheetTitle>
            {props.kind === "document"
              ? "Ajouter un document"
              : "Ajouter une question"}
          </SheetTitle>
          <SheetDescription>
            Choisissez un élément de la bibliothèque. Son ordre et sa version
            restent modifiables dans le groupe.
          </SheetDescription>
        </SheetHeader>
        <div className="min-h-0 space-y-4 overflow-y-auto px-6 pb-4">
          <Label htmlFor={`search-${props.kind}`}>Rechercher</Label>
          <Input
            id={`search-${props.kind}`}
            className="min-h-11"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
          {query.isPending ? (
            <Skeleton className="h-40" />
          ) : query.isError ? (
            <BankError
              error={query.error}
              onRetry={() => void query.refetch()}
            />
          ) : (
            <>
              {query.data.items.length === 0 && (
                <p className="py-6 text-sm text-muted-foreground">
                  Aucun résultat pour cette recherche.
                </p>
              )}
              {query.data.items.map((row) => (
                <Card key={row.id} className="mb-3 shadow-none">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">
                      {"title" in row ? String(row.title) : String(row.prompt)}
                    </CardTitle>
                    <CardDescription>
                      Version {row.version ?? 1}
                      {"status" in row ? ` · ${row.status}` : ""}
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <Button
                      type="button"
                      variant="outline"
                      className="min-h-11"
                      disabled={props.selected.includes(row.id)}
                      onClick={() => {
                        if (props.kind === "document")
                          props.onSelect(row as BankStimulus);
                        else props.onSelect(row as QuestionItem);
                        props.onOpenChange(false);
                      }}
                    >
                      {props.selected.includes(row.id)
                        ? "Déjà ajouté"
                        : "Ajouter au groupe"}
                    </Button>
                  </CardContent>
                </Card>
              ))}
              <BankPagination
                page={page}
                total={query.data.total}
                onChange={setPage}
              />
            </>
          )}
        </div>
        <SheetFooter className="px-6">
          <SheetClose asChild>
            <Button type="button" variant="outline" className="min-h-11">
              Fermer
            </Button>
          </SheetClose>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
