import React, { useEffect, useState } from "react";
import { fetchSkills } from "../../api";
import type { SkillItem } from "../../types";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Plus, Trash2, Tag } from "lucide-react";

export interface SkillTagConfig {
  skill_id: string;
  subskill_id?: string | null;
  role: "primary" | "secondary";
  weight: number;
}

interface TaxonomyPickerProps {
  value: SkillTagConfig[];
  onChange: (tags: SkillTagConfig[]) => void;
  disabled?: boolean;
}

export const TaxonomyPicker: React.FC<TaxonomyPickerProps> = ({
  value,
  onChange,
  disabled = false,
}) => {
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let mounted = true;
    fetchSkills()
      .then((data) => {
        if (mounted) {
          setSkills((data || []).filter((s) => s.is_active !== false));
        }
      })
      .catch((err) => {
        console.error("Failed to load skills in TaxonomyPicker:", err);
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const primaryTag = value.find((t) => t.role === "primary");
  const secondaryTags = value.filter((t) => t.role === "secondary");

  const selectedPrimarySkill = skills.find((s) => s.id === primaryTag?.skill_id);
  const primarySubskills = selectedPrimarySkill?.subskills || [];

  const handlePrimarySkillChange = (skillId: string) => {
    const updatedSecondary = value.filter((t) => t.role === "secondary");
    if (!skillId) {
      onChange(updatedSecondary);
      return;
    }
    const newPrimary: SkillTagConfig = {
      skill_id: skillId,
      subskill_id: null,
      role: "primary",
      weight: 1.0,
    };
    onChange([newPrimary, ...updatedSecondary]);
  };

  const handlePrimarySubskillChange = (subskillId: string) => {
    if (!primaryTag) return;
    const newPrimary: SkillTagConfig = {
      ...primaryTag,
      subskill_id: subskillId ? subskillId : null,
    };
    onChange([newPrimary, ...secondaryTags]);
  };

  const addSecondaryTag = () => {
    if (skills.length === 0) return;
    const availableSecondary = skills.find(
      (s) => s.id !== primaryTag?.skill_id && !secondaryTags.some((st) => st.skill_id === s.id)
    ) || skills[0];

    const newTag: SkillTagConfig = {
      skill_id: availableSecondary.id,
      subskill_id: null,
      role: "secondary",
      weight: 0.5,
    };
    onChange([...value, newTag]);
  };

  const updateSecondaryTag = (index: number, updates: Partial<SkillTagConfig>) => {
    const updated = [...secondaryTags];
    updated[index] = { ...updated[index], ...updates };
    const newTags = primaryTag ? [primaryTag, ...updated] : updated;
    onChange(newTags);
  };

  const removeSecondaryTag = (index: number) => {
    const updated = secondaryTags.filter((_, idx) => idx !== index);
    const newTags = primaryTag ? [primaryTag, ...updated] : updated;
    onChange(newTags);
  };

  if (loading) {
    return <div className="text-xs text-muted-foreground animate-pulse">Chargement de la taxonomie TEF...</div>;
  }

  return (
    <div className="space-y-4">
      {/* Primary Skill */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 bg-muted/20 border rounded-lg">
        <div>
          <Label htmlFor="primary-skill-select" className="text-xs font-semibold flex items-center gap-1.5 mb-1.5">
            <Tag className="w-3.5 h-3.5 text-primary" />
            Compétence Principale (Obligatoire)
          </Label>
          <select
            id="primary-skill-select"
            aria-label="Compétence Canonique Principale"
            value={primaryTag?.skill_id || ""}
            disabled={disabled}
            onChange={(e) => handlePrimarySkillChange(e.target.value)}
            className="w-full h-9 px-3 rounded-md border border-input bg-background text-sm focus:outline-none focus:ring-1 focus:ring-ring"
          >
            <option value="">-- Sélectionner la compétence TEF --</option>
            {skills.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} ({s.code}) — {s.category}
              </option>
            ))}
          </select>
        </div>

        <div>
          <Label htmlFor="primary-subskill-select" className="text-xs font-semibold text-muted-foreground block mb-1.5">
            Sous-compétence Principale (Optionnel)
          </Label>
          <select
            id="primary-subskill-select"
            aria-label="Sous-compétence Principale"
            value={primaryTag?.subskill_id || ""}
            disabled={disabled || !primaryTag?.skill_id || primarySubskills.length === 0}
            onChange={(e) => handlePrimarySubskillChange(e.target.value)}
            className="w-full h-9 px-3 rounded-md border border-input bg-background text-sm focus:outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
          >
            <option value="">
              {primarySubskills.length === 0
                ? "Aucune sous-compétence disponible"
                : "-- Sélectionner une sous-compétence --"}
            </option>
            {primarySubskills.map((sub) => (
              <option key={sub.id} value={sub.id}>
                {sub.name} ({sub.code})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Secondary Skills */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <Label className="text-xs font-medium text-muted-foreground">
            Compétences Secondaires & Pondérations (Optionnel)
          </Label>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={addSecondaryTag}
            disabled={disabled}
            className="h-7 text-xs flex items-center gap-1"
          >
            <Plus className="w-3 h-3" /> Ajouter une compétence secondaire
          </Button>
        </div>

        {secondaryTags.length === 0 ? (
          <div className="text-xs text-muted-foreground italic p-2 border border-dashed rounded text-center">
            Aucune compétence secondaire associée.
          </div>
        ) : (
          <div className="space-y-2">
            {secondaryTags.map((tag, idx) => {
              const secSkill = skills.find((s) => s.id === tag.skill_id);
              const secSubskills = secSkill?.subskills || [];

              return (
                <div
                  key={idx}
                  className="flex flex-wrap items-center gap-2 p-2 border rounded-md bg-background text-xs"
                >
                  <select
                    value={tag.skill_id}
                    disabled={disabled}
                    onChange={(e) =>
                      updateSecondaryTag(idx, {
                        skill_id: e.target.value,
                        subskill_id: null,
                      })
                    }
                    className="h-8 px-2 rounded border border-input bg-background text-xs flex-1 min-w-[140px]"
                  >
                    {skills.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.code})
                      </option>
                    ))}
                  </select>

                  {secSubskills.length > 0 && (
                    <select
                      value={tag.subskill_id || ""}
                      disabled={disabled}
                      onChange={(e) =>
                        updateSecondaryTag(idx, {
                          subskill_id: e.target.value || null,
                        })
                      }
                      className="h-8 px-2 rounded border border-input bg-background text-xs flex-1 min-w-[140px]"
                    >
                      <option value="">Sans sous-compétence</option>
                      {secSubskills.map((sub) => (
                        <option key={sub.id} value={sub.id}>
                          {sub.name}
                        </option>
                      ))}
                    </select>
                  )}

                  <div className="flex items-center gap-1 shrink-0">
                    <span className="text-[11px] text-muted-foreground">Poids:</span>
                    <input
                      type="number"
                      step="0.1"
                      min="0.1"
                      max="1.0"
                      value={tag.weight}
                      disabled={disabled}
                      onChange={(e) =>
                        updateSecondaryTag(idx, {
                          weight: parseFloat(e.target.value) || 0.5,
                        })
                      }
                      className="w-14 h-8 px-1.5 rounded border border-input bg-background text-center text-xs"
                    />
                  </div>

                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={disabled}
                    onClick={() => removeSecondaryTag(idx)}
                    className="h-8 w-8 p-0 text-destructive hover:bg-destructive/10"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </Button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
