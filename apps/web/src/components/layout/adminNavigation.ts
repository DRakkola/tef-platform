import {
  Activity,
  AudioLines,
  BarChart3,
  Clock,
  CreditCard,
  Dumbbell,
  FileCheck2,
  GitBranch,
  HelpCircle,
  Image as ImageIcon,
  LayoutDashboard,
  LifeBuoy,
  Mic,
  PenTool,
  ShieldAlert,
  Sliders,
  Sparkles,
  Upload,
  Users,
} from "lucide-react";
export const adminPilotNavigation = [
  { title: "Tableau de bord", url: "/admin", icon: LayoutDashboard },
  { title: "Accès et utilisateurs", url: "/admin/access", icon: Users },
  { title: "Consommation IA", url: "/admin/usage", icon: Sparkles },
  {
    title: "Dépenses et facturation",
    url: "/admin/expenses",
    icon: CreditCard,
  },
  { title: "Prévisions", url: "/admin/forecast", icon: BarChart3 },
  { title: "Services et tâches", url: "/admin/services", icon: Activity },
  { title: "Support et incidents", url: "/admin/support", icon: LifeBuoy },
];

export const adminContentNavigation = [
  {
    title: "Diagnostic de lecture",
    url: "/admin/diagnostic",
    icon: Sliders,
  },
  {
    title: "Taxonomie Compétences",
    url: "/admin/skills",
    icon: GitBranch,
  },
  {
    title: "Simulations & Épreuves",
    url: "/admin/assessments",
    icon: FileCheck2,
  },
  {
    title: "Banque de Questions",
    url: "/admin/questions",
    icon: HelpCircle,
  },
  { title: "Expression orale", url: "/admin/speaking", icon: Mic },
  {
    title: "Exercices Drill",
    url: "/admin/exercises",
    icon: Dumbbell,
  },
  {
    title: "Lots & Staging IA",
    url: "/admin/exercises/import",
    icon: Upload,
  },
  {
    title: "Sujets d'écriture",
    url: "/admin/writing-tasks",
    icon: PenTool,
  },
  {
    title: "Studio audio IA",
    url: "/admin/studio-audio",
    icon: AudioLines,
  },
  {
    title: "Médias & Audio",
    url: "/admin/media",
    icon: ImageIcon,
  },
];

export const adminGovernanceNavigation = [
  {
    title: "File de Révision",
    url: "/admin/reviews",
    icon: Clock,
  },
  {
    title: "Journal d'Audit",
    url: "/admin/audit-logs",
    icon: ShieldAlert,
  },
  {
    title: "Système de Design",
    url: "/admin/design-system",
    icon: Sliders,
  },
];

export const adminPages = [
  ...adminPilotNavigation,
  ...adminContentNavigation,
  ...adminGovernanceNavigation,
];
