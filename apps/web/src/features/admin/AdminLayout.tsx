import * as React from "react";
import { AppShell } from "@/components/layout/AppShell";

export interface AdminLayoutProps {
  children: React.ReactNode;
  activeTab?: string;
  headerTitle?: string;
  headerActions?: React.ReactNode;
}

export const AdminLayout: React.FC<AdminLayoutProps> = ({
  children,
  headerTitle,
  headerActions,
}) => {
  return (
    <AppShell
      headerTitle={headerTitle}
      headerActions={headerActions}
      sidebarVariant="admin"
    >
      <div className="admin-content flex-1 min-w-0 mx-auto space-y-6">
        {children}
      </div>
    </AppShell>
  );
};
