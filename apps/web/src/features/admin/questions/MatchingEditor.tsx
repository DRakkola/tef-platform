import React, { useMemo } from "react";
import { Plus, Trash2, ArrowRight, Layers } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { QuestionOption } from "../types";

export interface TargetChoice {
  id: string;
  label: string; // e.g. "A", "B", "C"
  text: string;
}

export interface SourceItem {
  id: string;
  label: string; // e.g. "Document 1", "Situation 1"
  text: string;
  target_id: string; // references TargetChoice.id
  explanation?: string;
}

interface MatchingEditorProps {
  metadata: Record<string, any>;
  options?: QuestionOption[];
  onChange: (metadata: Record<string, any>, synthesizedOptions?: QuestionOption[]) => void;
  disabled?: boolean;
}

export const MatchingEditor: React.FC<MatchingEditorProps> = ({
  metadata,
  onChange,
  disabled = false,
}) => {
  // Initialize target pool
  const targetPool: TargetChoice[] = useMemo(() => {
    if (Array.isArray(metadata.target_pool) && metadata.target_pool.length > 0) {
      return metadata.target_pool;
    }
    // Fallback: derive from existing pairs or default 4 choices
    if (Array.isArray(metadata.pairs) && metadata.pairs.length > 0) {
      const derived: TargetChoice[] = [];
      metadata.pairs.forEach((p: any, idx: number) => {
        const id = p.target_id || `T${idx + 1}`;
        const text = p.right || p.right_text || `Option ${String.fromCharCode(65 + idx)}`;
        if (!derived.some((t) => t.id === id)) {
          derived.push({ id, label: String.fromCharCode(65 + derived.length), text });
        }
      });
      if (derived.length >= 2) return derived;
    }
    return [
      { id: "T1", label: "A", text: "Correspondance / Catégorie A" },
      { id: "T2", label: "B", text: "Correspondance / Catégorie B" },
      { id: "T3", label: "C", text: "Correspondance / Catégorie C" },
      { id: "T4", label: "D", text: "Distracteur / Catégorie D" },
    ];
  }, [metadata.target_pool, metadata.pairs]);

  // Initialize sources
  const sources: SourceItem[] = useMemo(() => {
    if (Array.isArray(metadata.sources) && metadata.sources.length > 0) {
      return metadata.sources;
    }
    // Fallback: derive from existing pairs
    if (Array.isArray(metadata.pairs) && metadata.pairs.length > 0) {
      return metadata.pairs.map((p: any, idx: number) => ({
        id: p.source_id || `S${idx + 1}`,
        label: p.left_label || `Élément ${idx + 1}`,
        text: p.left || p.left_text || `Élément ${idx + 1}`,
        target_id: p.target_id || (targetPool[idx] ? targetPool[idx].id : targetPool[0]?.id || "T1"),
        explanation: p.explanation || "",
      }));
    }
    return [
      { id: "S1", label: "Élément 1", text: "Situation / Énoncé 1", target_id: targetPool[0]?.id || "T1" },
      { id: "S2", label: "Élément 2", text: "Situation / Énoncé 2", target_id: targetPool[1]?.id || "T2" },
      { id: "S3", label: "Élément 3", text: "Situation / Énoncé 3", target_id: targetPool[2]?.id || "T3" },
    ];
  }, [metadata.sources, metadata.pairs, targetPool]);

  // Helper to commit state changes and sync synthesized options
  const commitChanges = (nextPool: TargetChoice[], nextSources: SourceItem[]) => {
    // Generate canonical pairs for scoring engine
    const pairs = nextSources.map((s) => {
      const matchedTarget = nextPool.find((t) => t.id === s.target_id);
      return {
        source_id: s.id,
        left_id: s.id,
        left: s.text,
        left_text: s.text,
        target_id: s.target_id,
        right_id: s.target_id,
        right: matchedTarget ? matchedTarget.text : "",
        right_text: matchedTarget ? matchedTarget.text : "",
        explanation: s.explanation || "",
      };
    });

    // Synthesize options for database constraints and legacy format compatibility
    const synthesized: QuestionOption[] = [];
    pairs.forEach((p, idx) => {
      synthesized.push({
        content: `${p.left} -> [${p.right}]`,
        is_correct: true,
        order_index: idx,
        explanation: p.explanation,
      });
    });

    // Also include distractors in options so DB has full picture
    const usedTargetIds = new Set(nextSources.map((s) => s.target_id));
    nextPool.forEach((t) => {
      if (!usedTargetIds.has(t.id)) {
        synthesized.push({
          content: `[Distracteur] ${t.label}: ${t.text}`,
          is_correct: false,
          order_index: synthesized.length,
          explanation: "Option du réservoir non associée (distracteur).",
        });
      }
    });

    onChange(
      {
        ...metadata,
        target_pool: nextPool,
        sources: nextSources,
        pairs,
      },
      synthesized
    );
  };

  // --- Target Pool Handlers ---
  const handleAddTarget = () => {
    const nextIdx = targetPool.length + 1;
    const nextLabel = String.fromCharCode(64 + nextIdx);
    const newTarget: TargetChoice = {
      id: `T${Date.now()}_${nextIdx}`,
      label: nextLabel,
      text: `Option ${nextLabel}`,
    };
    commitChanges([...targetPool, newTarget], sources);
  };

  const handleUpdateTargetText = (targetId: string, text: string) => {
    const updated = targetPool.map((t) => (t.id === targetId ? { ...t, text } : t));
    commitChanges(updated, sources);
  };

  const handleRemoveTarget = (targetId: string) => {
    if (targetPool.length <= 2) return;
    const updatedPool = targetPool.filter((t) => t.id !== targetId);
    // Reassign any source pointing to removed target to the first available target
    const fallbackId = updatedPool[0]?.id || "";
    const updatedSources = sources.map((s) =>
      s.target_id === targetId ? { ...s, target_id: fallbackId } : s
    );
    commitChanges(updatedPool, updatedSources);
  };

  // --- Sources Handlers ---
  const handleAddSource = () => {
    const nextIdx = sources.length + 1;
    const defaultTargetId = targetPool[Math.min(nextIdx - 1, targetPool.length - 1)]?.id || targetPool[0]?.id || "T1";
    const newSource: SourceItem = {
      id: `S${Date.now()}_${nextIdx}`,
      label: `Élément ${nextIdx}`,
      text: `Énoncé ou situation ${nextIdx}`,
      target_id: defaultTargetId,
    };
    commitChanges(targetPool, [...sources, newSource]);
  };

  const handleUpdateSourceText = (sourceId: string, text: string) => {
    const updated = sources.map((s) => (s.id === sourceId ? { ...s, text } : s));
    commitChanges(targetPool, updated);
  };

  const handleUpdateSourceTarget = (sourceId: string, target_id: string) => {
    const updated = sources.map((s) => (s.id === sourceId ? { ...s, target_id } : s));
    commitChanges(targetPool, updated);
  };

  const handleRemoveSource = (sourceId: string) => {
    if (sources.length <= 1) return;
    const updated = sources.filter((s) => s.id !== sourceId);
    commitChanges(targetPool, updated);
  };

  // Detect unassigned distractors
  const assignedTargetIds = new Set(sources.map((s) => s.target_id));
  const distractorsCount = targetPool.filter((t) => !assignedTargetIds.has(t.id)).length;

  return (
    <div className="space-y-6">
      {/* 1. Target Choices Pool (Right column options) */}
      <div className="p-4 rounded-xl border border-border/80 bg-muted/20 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-border/60 pb-2.5">
          <div>
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Layers className="h-4 w-4 text-primary" />
              1. Réservoir de propositions cibles ({targetPool.length} options)
            </h4>
            <p className="text-2xs text-muted-foreground">
              Les options parmi lesquelles le candidat doit choisir (lettres A, B, C...).
              {distractorsCount > 0 ? (
                <span className="ml-1 text-amber-600 dark:text-amber-400 font-semibold">
                  ({distractorsCount} distracteur{distractorsCount > 1 ? "s" : ""} non associé{distractorsCount > 1 ? "s" : ""})
                </span>
              ) : (
                <span className="ml-1 text-emerald-600 dark:text-emerald-400 font-semibold">
                  (Toutes les options sont actuellement associées - appariement 1:1)
                </span>
              )}
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={handleAddTarget}
            disabled={disabled}
            className="h-7 text-xs gap-1 font-semibold"
          >
            <Plus className="h-3 w-3" /> Ajouter une proposition
          </Button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          {targetPool.map((target, idx) => {
            const isAssigned = assignedTargetIds.has(target.id);
            return (
              <div
                key={target.id}
                className={`flex items-center gap-2 p-2 rounded-lg border text-xs transition ${
                  isAssigned
                    ? "border-border bg-card"
                    : "border-amber-500/30 bg-amber-500/5"
                }`}
              >
                <span className="h-6 w-6 rounded-md bg-primary/10 text-primary flex items-center justify-center font-bold text-xs shrink-0">
                  {target.label || String.fromCharCode(65 + idx)}
                </span>
                <Input
                  value={target.text}
                  onChange={(e) => handleUpdateTargetText(target.id, e.target.value)}
                  placeholder={`Texte de l'option ${target.label}`}
                  disabled={disabled}
                  className="h-7 text-xs flex-1"
                />
                {!isAssigned && (
                  <span className="text-3xs uppercase font-bold px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-700 dark:text-amber-300 shrink-0">
                    Distracteur
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => handleRemoveTarget(target.id)}
                  disabled={disabled || targetPool.length <= 2}
                  className="p-1 text-muted-foreground hover:text-rose-600 disabled:opacity-30"
                  title="Supprimer la proposition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* 2. Source Items & Associated Targets (Left column prompts) */}
      <div className="p-4 rounded-xl border border-border/80 bg-card space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-border/60 pb-2.5">
          <div>
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <ArrowRight className="h-4 w-4 text-emerald-600" />
              2. Éléments sources et correspondances attendues ({sources.length} items)
            </h4>
            <p className="text-2xs text-muted-foreground">
              Définissez chaque document / situation et sélectionnez l'option correcte du réservoir.
            </p>
          </div>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={handleAddSource}
            disabled={disabled}
            className="h-7 text-xs gap-1 font-semibold"
          >
            <Plus className="h-3 w-3" /> Ajouter un élément source
          </Button>
        </div>

        <div className="space-y-2.5">
          {sources.map((source, idx) => (
            <div
              key={source.id}
              className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 p-2.5 rounded-xl border border-border bg-background text-xs"
            >
              <div className="flex items-center gap-2 flex-1">
                <span className="h-6 w-6 rounded bg-muted text-muted-foreground flex items-center justify-center font-mono font-bold text-2xs shrink-0">
                  #{idx + 1}
                </span>
                <Input
                  value={source.text}
                  onChange={(e) => handleUpdateSourceText(source.id, e.target.value)}
                  placeholder={`Énoncé source ${idx + 1} (ex: Titre de l'article ou profil)`}
                  disabled={disabled}
                  className="h-8 text-xs flex-1"
                />
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <ArrowRight className="h-4 w-4 text-emerald-600 shrink-0 hidden sm:block" />
                <div className="flex items-center gap-1.5">
                  <Label className="text-3xs font-semibold text-muted-foreground sm:hidden">
                    Associer à :
                  </Label>
                  <select
                    value={source.target_id}
                    onChange={(e) => handleUpdateSourceTarget(source.id, e.target.value)}
                    disabled={disabled}
                    className="h-8 rounded-md border border-border bg-muted/40 px-2 text-xs font-semibold text-foreground max-w-[200px]"
                  >
                    {targetPool.map((target, tIdx) => (
                      <option key={target.id} value={target.id}>
                        {target.label || String.fromCharCode(65 + tIdx)}: {target.text.slice(0, 28)}
                        {target.text.length > 28 ? "..." : ""}
                      </option>
                    ))}
                  </select>
                </div>

                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => handleRemoveSource(source.id)}
                  disabled={disabled || sources.length <= 1}
                  className="h-8 w-8 p-0 text-muted-foreground hover:text-rose-600 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
