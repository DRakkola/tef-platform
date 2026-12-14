import React, { useRef } from "react"
import { AnswerOption } from "./AnswerOption"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import type { QuestionOptionStudent } from "../types"
import { useOptionImages } from "../useOptionImages"

export interface AnswerGroupProps {
  questionId: string
  prompt: string
  options: QuestionOptionStudent[]
  selectedOptionId?: string | null
  onSelect: (optionId: string) => void
  disabled?: boolean
  className?: string
  compact?: boolean
  assetEndpoint?: string
  multiple?: boolean
  selectedOptionIds?: string[]
}

export const AnswerGroup: React.FC<AnswerGroupProps> = ({
  questionId,
  prompt,
  options,
  selectedOptionId,
  onSelect,
  disabled = false,
  className,
  compact = false,
  assetEndpoint,
  multiple = false,
  selectedOptionIds = [],
}) => {
  const containerRef = useRef<HTMLDivElement>(null)
  const media = useOptionImages(options, assetEndpoint)
  const choicesDisabled = disabled || media.pending

  // Keyboard navigation for radio group
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (choicesDisabled || multiple || options.length === 0) return

    const currentIndex = options.findIndex((o) => o.id === selectedOptionId)

    if (e.key === "ArrowDown" || e.key === "ArrowRight") {
      e.preventDefault()
      const nextIndex = currentIndex < options.length - 1 ? currentIndex + 1 : 0
      onSelect(options[nextIndex].id)
      const nextBtn = containerRef.current?.querySelector<HTMLButtonElement>(
        `#option-${options[nextIndex].id}`
      )
      nextBtn?.focus()
    } else if (e.key === "ArrowUp" || e.key === "ArrowLeft") {
      e.preventDefault()
      const prevIndex = currentIndex > 0 ? currentIndex - 1 : options.length - 1
      onSelect(options[prevIndex].id)
      const prevBtn = containerRef.current?.querySelector<HTMLButtonElement>(
        `#option-${options[prevIndex].id}`
      )
      prevBtn?.focus()
    }
  }

  return (
    <>
      {media.unavailable && (
        <Alert className="mb-3" variant="destructive">
          <AlertTitle>Images des choix indisponibles</AlertTitle>
          <AlertDescription>
            Réessayez pour charger toutes les images avant de répondre.
            {assetEndpoint && (
              <Button type="button" variant="outline" className="mt-2 flex min-h-11" onClick={media.retry}>
                Réessayer
              </Button>
            )}
          </AlertDescription>
        </Alert>
      )}
      <div
        id={`question-options-${questionId}`}
        ref={containerRef}
        role={multiple ? "group" : "radiogroup"}
        aria-label={prompt}
        onKeyDown={handleKeyDown}
        className={cn(
          media.images.size ? "grid gap-3 sm:grid-cols-2" :
            compact ? "grid gap-2 @min-[18rem]:grid-cols-2" : "space-y-3",
          className,
        )}
      >
        {options.map((option, idx) => {
          const letter = String.fromCharCode(65 + idx)
          const isSelected = multiple ? selectedOptionIds.includes(option.id) : selectedOptionId === option.id

          return (
            <AnswerOption
              key={option.id}
              id={option.id}
              label={letter}
              content={option.content}
              isSelected={isSelected}
              onSelect={() => onSelect(option.id)}
              disabled={choicesDisabled}
              type={multiple ? "checkbox" : "radio"}
              image={media.images.get(option.id)}
              className={compact ? "gap-2 px-2.5 py-2 [&>span]:text-sm" : undefined}
            />
          )
        })}
      </div>
    </>
  )
}
