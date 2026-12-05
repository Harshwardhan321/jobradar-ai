import { ReactNode } from "react";
import { HealthStatus, NavSection } from "../../types";
import { Header } from "./Header";
import { Sidebar } from "./Sidebar";

interface DashboardLayoutProps {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  title: string;
  health: HealthStatus | null;
  healthError: boolean;
  children: ReactNode;
}

export function DashboardLayout({
  activeSection,
  onSelectSection,
  title,
  health,
  healthError,
  children,
}: DashboardLayoutProps) {
  return (
    <div style={{ display: "flex", minHeight: "100vh" }}>
      <Sidebar activeSection={activeSection} onSelect={onSelectSection} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <Header title={title} health={health} healthError={healthError} />
        <main style={{ padding: "28px", flex: 1, minWidth: 0 }}>{children}</main>
      </div>
    </div>
  );
}
