/**
 * WeaknessesSection Component.
 * Identifies 1 to 3 priority weaknesses impacting current performance with direct practice action.
 * Supports structured weaknesses with canonical skill IDs and published exercise drills.
 */

import React, { useState } from "react"
import { AlertTriangle, ArrowRight, Loader2 } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import type { StructuredWeaknessItem } from "../types"

export interface WeaknessesSectionProps {
  weaknesses?: string[]
  structuredWeaknesses?: StructuredWeaknessItem[]
  onPracticeClick?: (weakness: StructuredWeaknessItem | string) => void
  className?: string
}

export const WeaknessesSection: React.FC<WeaknessesSectionProps> = ({
  weaknesses = [],
  structuredWeaknesses = [],
  onPracticeClick,
  className,
}) => {
  const [loadingSkillId, setLoadingSkillId] = useState<string | null>(null)
  const [unavailableSkillIds, setUnavailableSkillIds] = useState<Set<string>>(new Set())

  const hasStructured = structuredWeaknesses.length > 0
  const hasLegacy = weaknesses.length > 0

  const handleActionClick = async (item: StructuredWeaknessItem) => {
    if (!onPracticeClick) return

    // 1. Direct match available
    if (item.exercise_id) {
      onPracticeClick(item)
      return
    }

    // 2. No canonical skill ID available: cannot guess
    if (!item.skill_id) {
      setUnavailableSkillIds((prev) => new Set(prev).add(item.skill_code))
      return
    }

    // 3. Query published drills tagged to this canonical skill
    setLoadingSkillId(item.skill_id)
    try {
      const token = typeof window !== "undefined" ? localStorage.getItem("auth_token") : null
      const resp = await fetch(`/api/v1/exercises?skill_id=${item.skill_id}`, {
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
      })

      if (resp.ok) {
        const exercises = await resp.json()
        const suitableDrill = Array.isArray(exercises)
          ? exercises.find((ex: any) => ex.response_type === "single_choice" || !ex.response_type)
          : null

        if (suitableDrill) {
          onPracticeClick({
            ...item,
            exercise_id: suitableDrill.id,
            exercise_title: suitableDrill.title,
          })
          return
        }
      }

      // No suitable drill found for this skill
      setUnavailableSkillIds((prev) => new Set(prev).add(item.skill_id!))
    } catch {
      setUnavailableSkillIds((prev) => new Set(prev).add(item.skill_id!))
    } finally {
      setLoadingSkillId(null)
    }
  }

  return (
    <Card className={cn("border-border/80 bg-card shadow-xs", className)}>
      <CardHeader className="pb-3 border-b border-border/60">
        <div className="flex items-center gap-2">
          <AlertTriangle className="size-4 text-warning" />
          <CardTitle className="text-sm font-bold text-foreground">
            À améliorer en priorité
          </CardTitle>
        </div>
      </CardHeader>
      <CardContent className="pt-4">
        {hasStructured ? (
          <ul className="space-y-3">
            {structuredWeaknesses.slice(0, 3).map((item, idx) => {
              const skillKey = item.skill_id || item.skill_code
              const isUnavailable = unavailableSkillIds.has(skillKey) || item.exercise_id === null
              const isLoading = loadingSkillId === item.skill_id

              return (
                <li
                  key={item.skill_id || idx}
                  className="rounded-xl border border-warning/30 bg-warning/5 p-3.5 space-y-2.5"
                >
                  <div className="flex items-start justify-between gap-2.5">
                    <div className="flex items-start gap-2.5">
                      <span className="size-5 rounded-full bg-warning/15 text-warning font-bold font-mono text-[11px] flex items-center justify-center shrink-0 mt-0.5">
                        {idx + 1}
                      </span>
                      <div className="space-y-0.5">
                        <p className="text-xs text-foreground/90 leading-relaxed font-semibold">
                          {item.skill_name}
                        </p>
                        {item.subskill_name && (
                          <p className="text-[11px] text-muted-foreground">
                            Focus : {item.subskill_name}
                          </p>
                        )}
                      </div>
                    </div>

                    <Badge variant="outline" size="sm" className="font-mono text-[11px] shrink-0 text-warning border-warning/30">
                      {Math.round(item.score_percentage)}%
                    </Badge>
                  </div>

                  {/* Practice Action or Honest Empty State */}
                  <div className="pt-1 flex items-center justify-end">
                    {isUnavailable ? (
                      <span className="text-[11px] text-muted-foreground italic">
                        Entraînement ciblé bientôt disponible
                      </span>
                    ) : (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        disabled={isLoading}
                        onClick={() => handleActionClick(item)}
                        className="cursor-pointer text-[11px] font-semibold text-warning hover:text-warning/80 hover:bg-warning/10 h-7 px-2.5 gap-1.5"
                      >
                        {isLoading ? (
                          <>
                            <Loader2 className="size-3 animate-spin" />
                            <span>Recherche...</span>
                          </>
                        ) : (
                          <>
                            <span>S'entraîner sur ce point</span>
                            <ArrowRight className="size-3" />
                          </>
                        )}
                      </Button>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        ) : hasLegacy ? (
          <ul className="space-y-3">
            {weaknesses.slice(0, 3).map((weak, idx) => (
              <li
                key={idx}
                className="rounded-xl border border-warning/30 bg-warning/5 p-3.5 space-y-2"
              >
                <div className="flex items-start gap-2.5">
                  <span className="size-5 rounded-full bg-warning/15 text-warning font-bold font-mono text-[11px] flex items-center justify-center shrink-0 mt-0.5">
                    {idx + 1}
                  </span>
                  <p className="text-xs text-foreground/90 leading-relaxed font-medium">
                    {weak}
                  </p>
                </div>

                {onPracticeClick && (
                  <div className="pt-1 flex justify-end">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => onPracticeClick(weak)}
                      className="cursor-pointer text-[11px] font-semibold text-warning hover:text-warning/80 hover:bg-warning/10 h-7 px-2.5 gap-1"
                    >
                      <span>S'entraîner sur ce point</span>
                      <ArrowRight className="size-3" />
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-xs text-emerald-600 dark:text-emerald-400 font-medium leading-relaxed">
            Excellent niveau de maîtrise globale observé sur cette épreuve.
          </p>
        )}
      </CardContent>
    </Card>
  )
}
