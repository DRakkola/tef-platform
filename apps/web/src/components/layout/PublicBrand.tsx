import { Link } from "react-router-dom";
import { BookOpen } from "lucide-react";
import { Button } from "@/components/ui/button";

export function PublicBrand() {
  return (
    <Button
      asChild
      variant="ghost"
      className="min-h-11 gap-2.5 px-0 text-base font-semibold hover:bg-transparent"
    >
      <Link to="/" aria-label="TEF Préparation, accueil">
        <BookOpen className="size-5" aria-hidden="true" />
        TEF Préparation
      </Link>
    </Button>
  );
}
