import {
  Briefcase,
  CheckSquare,
  LayoutDashboard,
  Radar,
  Settings,
  Sparkles,
  User,
} from "lucide-react";
import { NavSection } from "../../types";

interface SidebarProps {
  activeSection: NavSection;
  onSelect: (section: NavSection) => void;
}

const navItems: { id: NavSection; label: string; icon: typeof LayoutDashboard }[] = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "recommended", label: "Recommended Jobs", icon: Sparkles },
  { id: "all-jobs", label: "All Jobs", icon: Briefcase },
  { id: "applications", label: "My Applications", icon: CheckSquare },
  { id: "profile", label: "My Profile", icon: User },
  { id: "settings", label: "Settings", icon: Settings },
];

export function Sidebar({ activeSection, onSelect }: SidebarProps) {
  return (
    <aside
      style={{
        width: "248px",
        minHeight: "100vh",
        backgroundColor: "var(--bg-sidebar)",
        color: "#f8fafc",
        display: "flex",
        flexDirection: "column",
        padding: "20px 14px",
        flexShrink: 0,
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "10px",
          padding: "4px 10px 24px",
          borderBottom: "1px solid rgba(148, 163, 184, 0.15)",
          marginBottom: "16px",
        }}
      >
        <Radar size={24} color="#60a5fa" />
        <div>
          <div style={{ fontWeight: 700, fontSize: "16px", letterSpacing: "-0.01em" }}>
            JobRadar AI
          </div>
          <div style={{ fontSize: "11px", color: "#94a3b8" }}>
            Personal Discovery
          </div>
        </div>
      </div>

      <nav style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelect(item.id)}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "10px",
                padding: "10px 12px",
                borderRadius: "8px",
                border: "none",
                backgroundColor: isActive ? "rgba(37, 99, 235, 0.2)" : "transparent",
                color: isActive ? "#ffffff" : "#cbd5e1",
                fontWeight: isActive ? 600 : 500,
                fontSize: "14px",
                textAlign: "left",
                transition: "background-color 0.15s ease",
              }}
            >
              <Icon size={18} color={isActive ? "#60a5fa" : "#94a3b8"} />
              {item.label}
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
