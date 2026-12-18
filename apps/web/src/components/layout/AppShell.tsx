import * as React from "react";
import { SidebarProvider, SidebarInset } from "@/components/ui/sidebar";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AppSidebar } from "./AppSidebar";
import { AppHeader } from "./AppHeader";
import { useLocation } from "react-router-dom";
import { useAuth } from "@/features/auth";
import { isStudentWorkspace } from "./studentDesign";
import { StudentBottomNav } from "./StudentBottomNav";
import "./student-design.css";
import "./admin-design.css";

export interface AppShellProps {
  children: React.ReactNode;
  headerTitle?: string;
  headerActions?: React.ReactNode;
  studentName?: string;
  studentEmail?: string;
  targetLevel?: string;
  targetExam?: string;
  sidebarVariant?: "student" | "teacher" | "admin";
}

export function AppShell({
  children,
  headerTitle,
  headerActions,
  studentName,
  studentEmail,
  targetLevel,
  targetExam,
  sidebarVariant,
}: AppShellProps) {
  const { pathname } = useLocation();
  const { user } = useAuth();
  const adminDesign = sidebarVariant === "admin" || /^\/admin(\/|$)/.test(pathname);
  const studentDesign =
    sidebarVariant !== "admin" &&
    sidebarVariant !== "teacher" &&
    isStudentWorkspace(pathname, user?.role);
  const showBottomNav =
    studentDesign && user?.role === "student" &&
    !/^\/(diagnostic|attempts|assessment-attempts|practice-pool)(\/|$)|^\/practice\/sessions\/|^\/exercises\/|^\/speaking\/(sessions|exam)\/|^\/writing\/tasks\//.test(pathname);
  return (
    <TooltipProvider delayDuration={0}>
      <SidebarProvider
        defaultOpen={true}
        className={adminDesign ? "admin-workspace" : studentDesign ? "student-workspace" : undefined}
      >
        <div className="student-shell flex min-h-screen w-full bg-sidebar-background text-foreground antialiased selection:bg-primary/20 selection:text-foreground">
          {/* Accessible keyboard skip link */}
          <a
            href="#main-content"
            className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:px-4 focus:py-2 focus:bg-primary focus:text-primary-foreground focus:rounded-lg focus:shadow-md focus:outline-hidden focus:ring-2 focus:ring-ring"
          >
            Aller au contenu principal
          </a>

          {/* Shared navigation; student visual tokens are scoped by the provider. */}
          <AppSidebar
            studentName={studentName}
            studentEmail={studentEmail}
            targetLevel={targetLevel}
            targetExam={targetExam}
            variant={sidebarVariant}
          />

          {/* The workspace owns scrolling; focused exams keep their own layout. */}
          <SidebarInset className="bg-background flex flex-col overflow-hidden min-w-0 md:m-2.5 md:ml-0 md:rounded-2xl md:border md:border-border/60 md:shadow-xs min-h-screen md:min-h-[calc(100vh-1.25rem)]">
            <AppHeader admin={adminDesign} title={headerTitle}>{headerActions}</AppHeader>
            <main
              id="main-content"
              tabIndex={-1}
              className={showBottomNav ? "flex-1 overflow-y-auto pb-[calc(3.5rem+env(safe-area-inset-bottom))] outline-hidden md:pb-0" : "flex-1 overflow-y-auto outline-hidden"}
            >
              {children}
            </main>
          </SidebarInset>
          {showBottomNav && <StudentBottomNav />}
        </div>
      </SidebarProvider>
    </TooltipProvider>
  );
}
