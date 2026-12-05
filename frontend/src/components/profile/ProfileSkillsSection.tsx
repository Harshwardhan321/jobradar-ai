import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  addProfileSkill,
  fetchProfileSkills,
  removeProfileSkill,
} from "../../api/client";
import { ProfileSkill } from "../../types";

const SKILL_CATEGORIES = [
  "Programming Languages",
  "Frameworks & Libraries",
  "Databases",
  "Cloud & Infrastructure",
  "Tools",
  "Other",
];

const PROFICIENCY_LEVELS = ["Beginner", "Intermediate", "Advanced", "Expert"];

interface ProfileSkillsSectionProps {
  profileId: number;
  onSkillsChanged?: () => void;
}

export function ProfileSkillsSection({
  profileId,
  onSkillsChanged,
}: ProfileSkillsSectionProps) {
  const [skills, setSkills] = useState<ProfileSkill[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [removingId, setRemovingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [category, setCategory] = useState(SKILL_CATEGORIES[0]);
  const [proficiency, setProficiency] = useState("");

  const loadSkills = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchProfileSkills(profileId);
      setSkills(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load skills");
    } finally {
      setLoading(false);
    }
  }, [profileId]);

  useEffect(() => {
    setSuccess(null);
    setError(null);
    void loadSkills();
  }, [loadSkills]);

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = name.trim().replace(/\s+/g, " ");
    if (!cleaned) {
      setError("Please enter a skill name.");
      return;
    }

    const duplicate = skills.some(
      (s) => s.name.toLowerCase() === cleaned.toLowerCase()
    );
    if (duplicate) {
      setError(`"${cleaned}" is already added to this profile.`);
      return;
    }

    setSubmitting(true);
    setError(null);
    setSuccess(null);
    try {
      const added = await addProfileSkill(profileId, {
        name: cleaned,
        category,
        proficiency: proficiency || null,
      });
      setName("");
      setProficiency("");
      await loadSkills();
      onSkillsChanged?.();
      setSuccess(`Added skill "${added.name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add skill");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRemove = async (skill: ProfileSkill) => {
    setRemovingId(skill.skill_id);
    setError(null);
    setSuccess(null);
    try {
      await removeProfileSkill(profileId, skill.skill_id);
      await loadSkills();
      onSkillsChanged?.();
      setSuccess(`Removed skill "${skill.name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove skill");
    } finally {
      setRemovingId(null);
    }
  };

  return (
    <div
      style={{
        backgroundColor: "var(--bg-surface)",
        border: "1px solid var(--border-color)",
        borderRadius: "var(--radius)",
        padding: "20px",
        display: "flex",
        flexDirection: "column",
        gap: "14px",
      }}
    >
      <h3 style={{ fontSize: "15px", fontWeight: 600 }}>Skills</h3>

      {error && (
        <div
          style={{
            padding: "8px 12px",
            borderRadius: "6px",
            backgroundColor: "var(--danger-soft)",
            color: "var(--danger)",
            fontSize: "12px",
          }}
        >
          {error}
        </div>
      )}

      {success && (
        <div
          style={{
            padding: "8px 12px",
            borderRadius: "6px",
            backgroundColor: "var(--success-soft)",
            color: "var(--success)",
            fontSize: "12px",
          }}
        >
          {success}
        </div>
      )}

      {loading ? (
        <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
          Loading skills...
        </p>
      ) : skills.length === 0 ? (
        <p style={{ fontSize: "13px", color: "var(--text-muted)" }}>
          No skills added to this profile yet.
        </p>
      ) : (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
          {skills.map((skill) => (
            <span
              key={skill.skill_id}
              title={skill.category || undefined}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                padding: "5px 10px",
                borderRadius: "8px",
                backgroundColor: "#f1f5f9",
                border: "1px solid var(--border-color)",
                fontSize: "13px",
                color: "var(--text-primary)",
              }}
            >
              <span style={{ fontWeight: 600 }}>{skill.name}</span>
              {skill.proficiency && (
                <span style={{ fontSize: "11px", color: "var(--text-secondary)" }}>
                  · {skill.proficiency}
                </span>
              )}
              <button
                type="button"
                aria-label={`Remove ${skill.name}`}
                disabled={removingId === skill.skill_id}
                onClick={() => void handleRemove(skill)}
                style={{
                  border: "none",
                  background: "transparent",
                  color: "var(--text-muted)",
                  fontWeight: 700,
                  fontSize: "14px",
                  lineHeight: 1,
                  padding: "0 2px",
                }}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}

      <form
        onSubmit={(e) => void handleAdd(e)}
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "8px",
          alignItems: "center",
          paddingTop: "8px",
          borderTop: "1px solid var(--border-color)",
        }}
      >
        <input
          type="text"
          placeholder="Skill name (e.g. Python)"
          value={name}
          onChange={(e) => setName(e.target.value)}
          style={{
            flex: "1 1 180px",
            padding: "7px 10px",
            borderRadius: "6px",
            border: "1px solid var(--border-color)",
            fontSize: "13px",
          }}
        />
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          style={{
            padding: "7px 10px",
            borderRadius: "6px",
            border: "1px solid var(--border-color)",
            fontSize: "13px",
            backgroundColor: "#ffffff",
          }}
        >
          {SKILL_CATEGORIES.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
        <select
          value={proficiency}
          onChange={(e) => setProficiency(e.target.value)}
          style={{
            padding: "7px 10px",
            borderRadius: "6px",
            border: "1px solid var(--border-color)",
            fontSize: "13px",
            backgroundColor: "#ffffff",
          }}
        >
          <option value="">Proficiency (optional)</option>
          {PROFICIENCY_LEVELS.map((level) => (
            <option key={level} value={level}>
              {level}
            </option>
          ))}
        </select>
        <button
          type="submit"
          disabled={submitting}
          style={{
            padding: "7px 14px",
            borderRadius: "8px",
            border: "none",
            backgroundColor: "var(--accent)",
            color: "#ffffff",
            fontSize: "13px",
            fontWeight: 600,
            opacity: submitting ? 0.6 : 1,
          }}
        >
          {submitting ? "Adding..." : "Add Skill"}
        </button>
      </form>
    </div>
  );
}
