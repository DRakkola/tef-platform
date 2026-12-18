import { useState, type ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { CircleHelp, Search, Plus, ArrowUpRight } from "lucide-react";
import { ThemeSwitcher } from "@/components/common/ThemeSwitcher";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogTrigger,
} from "@/components/ui/dialog";
import { SidebarTrigger } from "@/components/ui/sidebar";
import { NotificationCenter } from "@/features/dashboard/NotificationCenter";
import { adminPages } from "./adminNavigation";

export function AdminHeader({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const matches = adminPages.filter((item) =>
    item.title
      .toLocaleLowerCase("fr")
      .includes(query.trim().toLocaleLowerCase("fr")),
  );
  const Heading =
    /^\/admin\/?(usage|expenses|forecast|access|services|support)?$/.test(
      pathname,
    )
      ? "h1"
      : "div";
  return (
    <header className="admin-header">
      <SidebarTrigger aria-label="Ouvrir le menu" className="md:hidden" />
      <Heading className="flex-1 min-w-0">{title}</Heading>
      {children}
      <Button variant="outline" className="hidden xl:flex" asChild>
        <Link to="/admin/support">
          <CircleHelp />
          Support
        </Link>
      </Button>
      <Dialog
        open={open}
        onOpenChange={(v) => {
          setOpen(v);
          setQuery("");
        }}
      >
        <DialogTrigger asChild>
          <Button
            size="icon"
            variant="outline"
            aria-label="Rechercher une page"
          >
            <Search />
          </Button>
        </DialogTrigger>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Rechercher une page</DialogTitle>
            <DialogDescription>
              Accédez aux outils d’administration.
            </DialogDescription>
          </DialogHeader>
          <Label htmlFor="admin-find" className="sr-only">
            Nom de la page
          </Label>
          <Input
            id="admin-find"
            placeholder="Rechercher…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <div className="max-h-[50dvh] overflow-y-auto">
            {matches.map((item) => (
              <Button
                asChild
                key={item.url}
                variant="ghost"
                className="w-full justify-start h-11"
              >
                <Link to={item.url} onClick={() => setOpen(false)}>
                  <item.icon />
                  {item.title}
                  <ArrowUpRight className="ml-auto" />
                </Link>
              </Button>
            ))}
            {!matches.length && <p role="status">Aucune page trouvée.</p>}
          </div>
        </DialogContent>
      </Dialog>
      <ThemeSwitcher size="sm" />
      <NotificationCenter />
      <Button
        size="icon"
        variant="outline"
        aria-label="Accéder aux invitations"
        title="Accéder aux invitations"
        className="admin-invite hidden sm:inline-flex"
        asChild
      >
        <Link to="/admin/access#invitations">
          <Plus />
        </Link>
      </Button>
    </header>
  );
}
