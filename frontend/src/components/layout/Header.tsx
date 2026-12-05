import { HealthStatus } from "../../types";

interface HeaderProps {
  title: string;
  health: HealthStatus | null;
  healthError: boolean;
}

export function Header({ title, health, healthError }: HeaderProps) {
  const isHealthy = health?.status === "ok" && health?.database === "connected";

  return (
    <header
      style={{
        height: "64px",
        backgroundColor: "var(--bg-surface)",
        borderBottom: "1px solid var(--border-color)",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "0 28px",
      }}
    >
      <h1 style={{ fontSize: "18px", fontWeight: 600 }}>{title}</h1>

      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "8px",
          padding: "6px 12px",
          borderRadius: "9999px",
          fontSize: "12px",
          fontWeight: 500,
          backgroundColor: isHealthy
            ? "var(--success-soft)"
            : healthError
              ? "var(--danger-soft)"
              : "var(--warning-soft)",
          color: isHealthy
            ? "var(--success)"
            : healthError
              ? "var(--danger)"
              : "var(--warning)",
        }}
      >
        <span
          style={{
            width: "8px",
            height: "8px",
            borderRadius: "50%",
            backgroundColor: isHealthy
              ? "var(--success)"
              : healthError
                ? "var(--danger)"
                : "var(--warning)",
          }}
        />
        {isHealthy
          ? "API & DB Connected"
          : healthError
            ? "Backend Offline"
            : "Checking API..."}
      </div>
    </header>
  );
}
