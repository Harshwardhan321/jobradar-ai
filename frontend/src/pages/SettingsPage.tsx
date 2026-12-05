export function SettingsPage() {
  return (
    <div
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-color)",
        borderRadius: "var(--radius)",
        padding: "24px",
        maxWidth: "680px",
        display: "flex",
        flexDirection: "column",
        gap: "16px",
      }}
    >
      <h2 style={{ fontSize: "16px", fontWeight: 600 }}>Application Settings</h2>
      <p style={{ fontSize: "14px", color: "var(--text-secondary)" }}>
        Stage 1 Foundation: Configuration is managed via environment variables (<code>.env</code>).
        Job source scheduling, LLM provider selection, and ranking weights will be configurable here in later stages.
      </p>
      <div
        style={{
          padding: "14px",
          borderRadius: "8px",
          backgroundColor: "#f8fafc",
          border: "1px solid var(--border-color)",
          fontSize: "13px",
          color: "var(--text-secondary)",
        }}
      >
        API Base URL: <code>{import.meta.env.VITE_API_BASE_URL || "http://localhost:8000"}</code>
      </div>
    </div>
  );
}
