import * as React from "react"
import { Link, useLocation, useNavigate } from "react-router-dom"
import {
  LayoutDashboard,
  Dumbbell,
  TrendingUp,
  GraduationCap,
  Users,
  FileCheck2,
  PenTool,
  LifeBuoy,
  CreditCard,
  Settings,
  HelpCircle,
  LogOut,
  ChevronsUpDown,
  Calendar,
  Video,
  Clock,
  Bell,
  Mic,
  ShieldAlert,
  Sliders,
  Sparkles,
  Activity,
  BarChart3,
  GitBranch,
  Image as ImageIcon,
  ExternalLink,
  Upload,
} from "lucide-react"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  useSidebar,
} from "@/components/ui/sidebar"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { useAuth } from "@/features/auth"

const primaryNavigation = [
  {
    title: "Aujourd’hui",
    url: "/dashboard",
    icon: LayoutDashboard,
  },
  {
    title: "Pratique",
    url: "/practice",
    icon: Dumbbell,
  },
  { title: "Simulations TEF", url: "/assessments", icon: FileCheck2 },
  { title: "Atelier d'écriture", url: "/writing", icon: PenTool },
  { title: "Expression orale", url: "/speaking", icon: Mic },
  {
    title: "Progression",
    url: "/progress",
    icon: TrendingUp,
  },
]

const secondaryNavigation = [
  {
    title: "Professeurs",
    url: "/teachers",
    icon: GraduationCap,
  },
  {
    title: "Practice Pool",
    url: "/practice-pool",
    icon: Users,
  },
  {
    title: "Mes Séances",
    url: "/bookings",
    icon: Calendar,
  },
  { title: "Facturation", url: "/billing", icon: CreditCard },
  { title: "Inviter des amis", url: "/referrals", icon: Users },
  {
    title: "Centre d'aide",
    url: "/help",
    icon: HelpCircle,
  },
]

const adminPilotNavigation = [
  { title: "Tableau de bord", url: "/admin", icon: LayoutDashboard },
  { title: "Accès et utilisateurs", url: "/admin/access", icon: Users },
  { title: "Consommation IA", url: "/admin/usage", icon: Sparkles },
  { title: "Dépenses et facturation", url: "/admin/expenses", icon: CreditCard },
  { title: "Prévisions", url: "/admin/forecast", icon: BarChart3 },
  { title: "Services et tâches", url: "/admin/services", icon: Activity },
  { title: "Support et incidents", url: "/admin/support", icon: LifeBuoy },
]

const adminContentNavigation = [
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
  {title:"Expression orale",url:"/admin/speaking",icon:Mic},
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
    title: "Médias & Audio",
    url: "/admin/media",
    icon: ImageIcon,
  },
]

const adminGovernanceNavigation = [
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
]

const adminNavigation = adminPilotNavigation

const teacherPrimaryNavigation = [
  {
    title: "Tableau de bord",
    url: "/teacher",
    icon: LayoutDashboard,
  },
  {
    title: "Réservations",
    url: "/teacher/bookings",
    icon: Calendar,
  },
  {
    title: "Corrections",
    url: "/teacher/corrections",
    icon: PenTool,
  },
  {
    title: "Séances",
    url: "/speaking",
    icon: Video,
  },
  {
    title: "Disponibilités",
    url: "/teacher/availability",
    icon: Clock,
  },
  {
    title: "Revenus",
    url: "/teacher/earnings",
    icon: CreditCard,
  },
]

const teacherSecondaryNavigation = [
  {
    title: "Notifications",
    url: "/notifications",
    icon: Bell,
  },
  {
    title: "Centre d'aide",
    url: "/help",
    icon: HelpCircle,
  },
]

export interface AppSidebarProps extends Omit<React.ComponentProps<typeof Sidebar>, "variant"> {
  studentName?: string
  studentEmail?: string
  targetLevel?: string
  targetExam?: string
  variant?: "student" | "teacher" | "admin"
  sidebarVariant?: "sidebar" | "floating" | "inset"
}

export function AppSidebar({
  studentName = "Candidat TEF",
  studentEmail = "",
  targetLevel,
  targetExam: _targetExam = "TEF Canada",
  variant,
  sidebarVariant: _sidebarVariant,
  ...props
}: AppSidebarProps) {
  const location = useLocation()
  const navigate = useNavigate()
  const { isMobile, setOpenMobile } = useSidebar()
  const { user, logout } = useAuth()

  const effectiveName =
    user?.first_name && user?.last_name
      ? `${user.first_name} ${user.last_name}`
      : user?.email
        ? user.email.split("@")[0]
        : studentName

  const effectiveEmail = user?.email || studentEmail

  const handleLogout = async () => {
    await logout()
    navigate("/login")
  }

  const initials = effectiveName
    .split(" ")
    .map((n) => n[0])
    .slice(0, 2)
    .join("")
    .toUpperCase()

  const isAdminView =
    variant === "admin" || location.pathname.startsWith("/admin")
  const isTeacherView =
    !isAdminView &&
    (variant === "teacher" || user?.role === "teacher" || location.pathname.startsWith("/teacher"))

  const effectivePrimaryNav = isTeacherView ? teacherPrimaryNavigation : primaryNavigation
  const effectiveSecondaryNav = isTeacherView ? teacherSecondaryNavigation : secondaryNavigation

  return (
    <Sidebar
      collapsible="icon"
      className="bg-sidebar-background text-sidebar-foreground "
      {...props}
    >
      {/* 1. Header: Brand + Exam Target */}
      <SidebarHeader className="p-3 group-data-[collapsible=icon]:p-2">
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton
              size="lg"
              asChild
              className="hover:bg-sidebar-muted/60 data-[state=open]:bg-sidebar-muted"
            >
              <Link to={isAdminView ? "/admin" : isTeacherView ? "/teacher" : "/dashboard"} className="flex items-center gap-3">
                <img src="/brand/mark.png" width={64} height={64} alt="" className="size-8 shrink-0" />
                <div className="grid flex-1 text-left text-xs leading-tight">
                  <span className="truncate font-semibold text-sidebar-foreground text-sm">
                    {isAdminView ? "Administration" : isTeacherView ? "Portail Enseignant" : "Portail TEF"}
                  </span>
                  <span className="truncate text-sidebar-foreground/70 font-mono">
                    {isAdminView ? "Console Admin" : isTeacherView ? "Espace Professeur" : `Objectif : ${user?.target_level || targetLevel || "À définir"}`}
                  </span>
                </div>
              </Link>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>

      {/* 2. Main Navigation */}
      <SidebarContent className="px-2 py-3 gap-4">
        {isAdminView ? (
          <>
            {/* Admin Pilotage */}
            <SidebarGroup>
              <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1">
                Pilotage
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {adminPilotNavigation.map((item) => {
                    const isActive =
                      item.url === "/admin"
                        ? location.pathname === "/admin"
                        : location.pathname.startsWith(item.url)

                    return (
                      <SidebarMenuItem key={item.title}>
                        <SidebarMenuButton
                          asChild
                          isActive={isActive}
                          tooltip={item.title}
                          className="text-sidebar-foreground/80 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 data-[active=true]:bg-sidebar-active data-[active=true]:text-sidebar-active-foreground data-[active=true]:font-medium transition-colors"
                          onClick={() => {
                            if (isMobile) setOpenMobile(false)
                          }}
                        >
                          <Link to={item.url}>
                            <item.icon className="size-4 shrink-0 text-sidebar-foreground/70 group-data-[active=true]/menu-button:text-teal" />
                            <span>{item.title}</span>
                          </Link>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    )
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>

            {/* Admin Content & Pedagogy */}
            <SidebarGroup>
              <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1">
                Contenu & Pédagogie
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {adminContentNavigation.map((item) => {
                    const isActive = location.pathname.startsWith(item.url)
                    return (
                      <SidebarMenuItem key={item.title}>
                        <SidebarMenuButton
                          asChild
                          isActive={isActive}
                          tooltip={item.title}
                          className="text-sidebar-foreground/80 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 data-[active=true]:bg-sidebar-active data-[active=true]:text-sidebar-active-foreground transition-colors"
                          onClick={() => {
                            if (isMobile) setOpenMobile(false)
                          }}
                        >
                          <Link to={item.url}>
                            <item.icon className="size-4 shrink-0 text-sidebar-foreground/60" />
                            <span>{item.title}</span>
                          </Link>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    )
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>

            {/* Admin Governance & System */}
            <SidebarGroup>
              <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1">
                Gouvernance & Système
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {adminGovernanceNavigation.map((item) => {
                    const isActive = location.pathname.startsWith(item.url)
                    return (
                      <SidebarMenuItem key={item.title}>
                        <SidebarMenuButton
                          asChild
                          isActive={isActive}
                          tooltip={item.title}
                          className="text-sidebar-foreground/80 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 data-[active=true]:bg-sidebar-active data-[active=true]:text-sidebar-active-foreground transition-colors"
                          onClick={() => {
                            if (isMobile) setOpenMobile(false)
                          }}
                        >
                          <Link to={item.url}>
                            <item.icon className="size-4 shrink-0 text-sidebar-foreground/60" />
                            <span>{item.title}</span>
                          </Link>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    )
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>

            {/* Switch Workspace */}
            <SidebarGroup>
              <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1">
                Changer d'espace
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  <SidebarMenuItem>
                    <SidebarMenuButton
                      asChild
                      tooltip="Vue Étudiant (Candidat)"
                      className="text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 transition-colors"
                    >
                      <Link to="/dashboard">
                        <ExternalLink className="size-4 shrink-0 text-sidebar-foreground/50" />
                        <span>Vue Étudiant</span>
                      </Link>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                  <SidebarMenuItem>
                    <SidebarMenuButton
                      asChild
                      tooltip="Portail Enseignant"
                      className="text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 transition-colors"
                    >
                      <Link to="/teacher">
                        <GraduationCap className="size-4 shrink-0 text-sidebar-foreground/50" />
                        <span>Portail Enseignant</span>
                      </Link>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>
          </>
        ) : (
          <>
            {/* Core Pillars */}
            <SidebarGroup>
              <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1">
                {isTeacherView ? "Enseignement" : "Ma préparation"}
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {effectivePrimaryNav.map((item) => {
                    const isActive =
                      location.pathname === item.url ||
                      (item.url !== "/dashboard" &&
                        item.url !== "/teacher" &&
                        location.pathname.startsWith(item.url))
                    return (
                      <SidebarMenuItem key={item.title}>
                        <SidebarMenuButton
                          asChild
                          isActive={isActive}
                          tooltip={item.title}
                          className="text-sidebar-foreground/80 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 data-[active=true]:bg-sidebar-active data-[active=true]:text-sidebar-active-foreground data-[active=true]:font-medium transition-colors"
                          onClick={() => {
                            if (isMobile) setOpenMobile(false)
                          }}
                        >
                          <Link to={item.url}>
                            <item.icon className="size-4 shrink-0 text-sidebar-foreground/70 group-data-[active=true]/menu-button:text-primary-foreground" />
                            <span>{item.title}</span>
                          </Link>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    )
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>

            {/* Secondary Modules */}
            <SidebarGroup>
              <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1">
                {isTeacherView ? "Outils & Support" : "Échanges & accompagnement"}
              </SidebarGroupLabel>
              <SidebarGroupContent>
                <SidebarMenu>
                  {effectiveSecondaryNav.map((item) => {
                    const isActive = location.pathname.startsWith(item.url)
                    return (
                      <SidebarMenuItem key={item.title}>
                        <SidebarMenuButton
                          asChild
                          isActive={isActive}
                          tooltip={item.title}
                          className="text-sidebar-foreground/80 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 data-[active=true]:bg-sidebar-active data-[active=true]:text-sidebar-active-foreground transition-colors"
                          onClick={() => {
                            if (isMobile) setOpenMobile(false)
                          }}
                        >
                          <Link to={item.url} >
                            <item.icon className="size-4 shrink-0 text-sidebar-foreground/60" />
                            <span>{item.title}</span>
                          </Link>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    )
                  })}
                </SidebarMenu>
              </SidebarGroupContent>
            </SidebarGroup>

            {/* Admin Navigation (rendered for admin role) */}
            {user?.role === "admin" && (
              <SidebarGroup>
                <SidebarGroupLabel className="text-[11px] font-medium tracking-wider uppercase text-sidebar-foreground/50 px-2 mb-1 flex items-center justify-between">
                  <span>Administration</span>
                  <span className="text-[10px] bg-primary/10 text-primary font-semibold px-1.5 py-0.5 rounded">ADMIN</span>
                </SidebarGroupLabel>
                <SidebarGroupContent>
                  <SidebarMenu>
                    {adminNavigation.map((item) => {
                      const isActive = location.pathname.startsWith(item.url)
                      return (
                        <SidebarMenuItem key={item.title}>
                          <SidebarMenuButton
                            asChild
                            isActive={isActive}
                            tooltip={item.title}
                            className="text-sidebar-foreground/80 hover:text-sidebar-foreground hover:bg-sidebar-muted/60 data-[active=true]:bg-sidebar-active data-[active=true]:text-sidebar-active-foreground transition-colors"
                            onClick={() => {
                              if (isMobile) setOpenMobile(false)
                            }}
                          >
                            <Link to={item.url}>
                              <item.icon className="size-4 shrink-0 text-sidebar-foreground/60" />
                              <span>{item.title}</span>
                            </Link>
                          </SidebarMenuButton>
                        </SidebarMenuItem>
                      )
                    })}
                  </SidebarMenu>
                </SidebarGroupContent>
              </SidebarGroup>
            )}
          </>
        )}
      </SidebarContent>

      {/* 3. Footer: User Account / Menu */}
      <SidebarFooter className="border-t border-sidebar-border/80 p-2">
        <SidebarMenu>
          <SidebarMenuItem>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton
                  size="lg"
                  className="data-[state=open]:bg-sidebar-muted text-sidebar-foreground hover:bg-sidebar-muted/60"
                  aria-label="Menu du compte utilisateur"
                >
                  <Avatar className="size-8 rounded-lg bg-sidebar-muted border border-sidebar-border text-sidebar-foreground">
                    <AvatarFallback className="rounded-lg text-xs font-bold bg-primary text-primary-foreground">
                      {initials}
                    </AvatarFallback>
                  </Avatar>
                  <div className="grid flex-1 text-left text-xs leading-tight">
                    <span className="truncate font-medium text-sidebar-foreground">
                      {effectiveName}
                    </span>
                    <span className="truncate text-sidebar-foreground/60">
                      {effectiveEmail}
                    </span>
                  </div>
                  <ChevronsUpDown className="ml-auto size-4 text-sidebar-foreground/60" />
                </SidebarMenuButton>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                className="w-56 rounded-xl bg-card text-card-foreground border border-border shadow-lg p-1.5"
                side={isMobile ? "bottom" : "right"}
                align="end"
                sideOffset={6}
              >
                <DropdownMenuLabel className="p-2 font-normal">
                  <div className="flex flex-col space-y-1">
                    <p className="text-xs font-semibold leading-none text-foreground">
                      {effectiveName}
                    </p>
                    <p className="text-xs leading-none text-muted-foreground">
                      {effectiveEmail}
                    </p>
                  </div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator className="bg-border" />
                <DropdownMenuGroup>
                  <DropdownMenuItem
                    className="cursor-pointer text-xs"
                    onClick={() => navigate("/settings")}
                  >
                    <Settings className="size-4 mr-2" />
                    <span>Paramètres du compte</span>
                  </DropdownMenuItem>

                  {isAdminView ? (
                    <>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/admin")}
                      >
                        <ShieldAlert className="size-4 mr-2" />
                        <span>Tableau de bord Admin</span>
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/dashboard")}
                      >
                        <ExternalLink className="size-4 mr-2" />
                        <span>Basculer vers Vue Candidat</span>
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/admin/design-system")}
                      >
                        <Sliders className="size-4 mr-2" />
                        <span>Système de Design & Tokens</span>
                      </DropdownMenuItem>
                    </>
                  ) : isTeacherView ? (
                    <>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/teacher/earnings")}
                      >
                        <CreditCard className="size-4 mr-2" />
                        <span>Mes revenus</span>
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/teacher/availability")}
                      >
                        <Clock className="size-4 mr-2" />
                        <span>Mes disponibilités</span>
                      </DropdownMenuItem>
                    </>
                  ) : (
                    <>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/billing")}
                      >
                        <CreditCard className="size-4 mr-2" />
                        <span>Abonnement & Facturation</span>
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        className="cursor-pointer text-xs"
                        onClick={() => navigate("/onboarding")}
                      >
                        <LifeBuoy className="size-4 mr-2" />
                        <span>Profil & Objectif NCLC</span>
                      </DropdownMenuItem>
                    </>
                  )}

                  <DropdownMenuItem
                    className="cursor-pointer text-xs"
                    onClick={() => navigate("/help")}
                  >
                    <HelpCircle className="size-4 mr-2" />
                    <span>Centre d'aide & Support</span>
                  </DropdownMenuItem>
                </DropdownMenuGroup>
                <DropdownMenuSeparator className="bg-border" />
                <DropdownMenuItem
                  className="cursor-pointer text-xs text-destructive focus:text-destructive focus:bg-destructive/10"
                  onClick={handleLogout}
                >
                  <LogOut className="size-4 mr-2" />
                  <span>Se déconnecter</span>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  )
}
