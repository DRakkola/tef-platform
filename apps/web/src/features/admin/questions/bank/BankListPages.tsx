import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Plus, FileText, Layers } from "lucide-react";
import { AdminLayout } from "../../AdminLayout";
import {
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { BankNavigation } from "./BankNavigation";
import { BankError, BankPagination } from "./BankFeedback";
import { bankKeys, listDocuments, listGroups } from "./api";
import { groupLabel, modalityLabels } from "./contracts";
import { DocumentEditor } from "./DocumentEditor";

export function QuestionGroupsPage() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const groups = useQuery({
    queryKey: [...bankKeys.groups, { search, page }],
    queryFn: () => listGroups({ search, page }),
  });
  return (
    <AdminLayout>
      <div className="mx-auto max-w-7xl space-y-6 pb-12">
        <Card className="border-0 bg-transparent shadow-none">
          <CardHeader className="px-0">
            <CardTitle className="text-2xl">Groupes de questions</CardTitle>
            <CardDescription>
              Composez une activité avec des documents partagés et des questions
              ordonnées.
            </CardDescription>
          </CardHeader>
          <CardFooter className="flex-wrap justify-between gap-4 px-0">
            <BankNavigation active="groups" />
            <Button asChild className="min-h-11">
              <Link to="/admin/questions/groups/new">
                <Plus className="size-4" />
                Nouveau groupe
              </Link>
            </Button>
          </CardFooter>
        </Card>
        <div className="max-w-xl space-y-2">
          <Label htmlFor="groups-search">Rechercher dans les groupes</Label>
          <Input
            id="groups-search"
            className="min-h-11"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
        {groups.isPending ? (
          <Skeleton className="h-64" />
        ) : groups.isError ? (
          <BankError
            error={groups.error}
            onRetry={() => void groups.refetch()}
          />
        ) : (
          <>
            {groups.data.items.length === 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg">Aucun groupe trouvé</CardTitle>
                  <CardDescription>
                    Créez une activité ou modifiez votre recherche.
                  </CardDescription>
                </CardHeader>
              </Card>
            )}
            <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
              {groups.data.items.map((row) => (
                <Card key={row.group_id} className="rounded-2xl shadow-none">
                  <CardHeader>
                    <CardDescription>
                      {modalityLabels[row.snapshot.modality]} · v{row.version}
                    </CardDescription>
                    <CardTitle className="line-clamp-2 text-base">
                      {groupLabel(row.snapshot)}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-wrap gap-2">
                    <Badge variant="secondary">
                      <FileText className="mr-1 size-3" />
                      {row.snapshot.stimuli.length} document(s)
                    </Badge>
                    <Badge variant="secondary">
                      <Layers className="mr-1 size-3" />
                      {row.snapshot.questions.length} question(s)
                    </Badge>
                  </CardContent>
                  <CardFooter>
                    <Button variant="outline" className="min-h-11" asChild>
                      <Link to={`/admin/questions/groups/${row.group_id}`}>
                        Ouvrir le groupe
                      </Link>
                    </Button>
                  </CardFooter>
                </Card>
              ))}
            </div>
            <BankPagination
              page={page}
              total={groups.data.total}
              onChange={setPage}
            />
          </>
        )}
      </div>
    </AdminLayout>
  );
}
export function SharedDocumentsPage() {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [editor, setEditor] = useState<{ id?: string }>();
  const docs = useQuery({
    queryKey: [...bankKeys.documents, { search, page }],
    queryFn: () => listDocuments({ search, page }),
  });
  return (
    <AdminLayout>
      <div className="mx-auto max-w-7xl space-y-6 pb-12">
        <Card className="border-0 bg-transparent shadow-none">
          <CardHeader className="px-0">
            <CardTitle className="text-2xl">Documents partagés</CardTitle>
            <CardDescription>
              Modifiez une source et son affichage candidat en conservant les
              versions déjà utilisées.
            </CardDescription>
          </CardHeader>
          <CardFooter className="flex-wrap justify-between gap-4 px-0">
            <BankNavigation active="documents" />
            <Button className="min-h-11" onClick={() => setEditor({})}>
              <Plus className="size-4" />
              Nouveau document
            </Button>
          </CardFooter>
        </Card>
        <div className="max-w-xl space-y-2">
          <Label htmlFor="documents-search">Rechercher un document</Label>
          <Input
            id="documents-search"
            className="min-h-11"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
        {docs.isPending ? (
          <Skeleton className="h-64" />
        ) : docs.isError ? (
          <BankError error={docs.error} onRetry={() => void docs.refetch()} />
        ) : (
          <>
            {docs.data.items.length === 0 && (
              <p className="text-muted-foreground">Aucun document trouvé.</p>
            )}
            <div className="grid items-start gap-4 md:grid-cols-2 xl:grid-cols-3">
              {docs.data.items.map((doc) => (
                <Card key={doc.id} className="rounded-2xl shadow-none">
                  <CardHeader>
                    <CardDescription>
                      {modalityLabels[doc.modality]} · v{doc.version}
                    </CardDescription>
                    <CardTitle className="line-clamp-2 text-base">
                      {doc.title}
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <Badge variant="secondary">
                      {doc.student_presentation
                        ? "Présentation enrichie"
                        : "Texte"}
                    </Badge>
                  </CardContent>
                  <CardFooter>
                    <Button
                      variant="outline"
                      className="min-h-11"
                      onClick={() => setEditor({ id: doc.id })}
                    >
                      Modifier et prévisualiser
                    </Button>
                  </CardFooter>
                </Card>
              ))}
            </div>
            <BankPagination
              page={page}
              total={docs.data.total}
              onChange={setPage}
            />
          </>
        )}
        <DocumentEditor
          id={editor?.id}
          open={Boolean(editor)}
          onOpenChange={(open) => {
            if (!open) setEditor(undefined);
          }}
        />
      </div>
    </AdminLayout>
  );
}
