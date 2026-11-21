import { useNavigate } from "react-router-dom";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

export function BankNavigation({
  active,
}: {
  active: "questions" | "groups" | "documents";
}) {
  const navigate = useNavigate();
  return (
    <Tabs
      value={active}
      onValueChange={(value) =>
        navigate(
          value === "questions"
            ? "/admin/questions"
            : `/admin/questions/${value}`,
        )
      }
    >
      <TabsList
        aria-label="Organisation de la banque"
        className="h-auto flex-wrap justify-start"
      >
        <TabsTrigger className="min-h-11" value="questions">
          Questions
        </TabsTrigger>
        <TabsTrigger className="min-h-11" value="groups">
          Groupes
        </TabsTrigger>
        <TabsTrigger className="min-h-11" value="documents">
          Documents partagés
        </TabsTrigger>
      </TabsList>
    </Tabs>
  );
}
