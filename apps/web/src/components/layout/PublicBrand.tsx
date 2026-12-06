import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";

export function PublicBrand({ stacked = false }: { stacked?: boolean }) {
  return (
    <Button
      asChild
      variant="ghost"
      className="h-auto min-h-11 w-fit rounded-lg px-2 py-1 hover:bg-transparent dark:bg-primary-foreground dark:hover:bg-primary-foreground"
    >
      <Link to="/" aria-label="Prep Your TEF, accueil">
        {stacked ? (
          <img
            src="/brand/stacked.webp"
            width={320}
            height={293}
            alt=""
            className="h-28 w-auto"
            loading="lazy"
          />
        ) : (
          <img
            src="/brand/wordmark.webp"
            width={480}
            height={162}
            alt=""
            className="h-12 w-auto"
          />
        )}
      </Link>
    </Button>
  );
}
