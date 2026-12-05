import React from "react"
import { Check } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

export interface AnswerOptionProps {
  id: string
  label: string
  content: string
  isSelected: boolean
  onSelect: () => void
  disabled?: boolean
  type?: "radio" | "checkbox"
  className?: string
  image?: {
    src?: string
    alt: string
    caption?: string | null
    retryCount: number
    onLoad: () => void
    onError: () => void
  }
}

export const AnswerOption: React.FC<AnswerOptionProps> = ({
  id,
  label,
  content,
  isSelected,
  onSelect,
  disabled = false,
  type = "radio",
  className,
  image,
}) => {
  const text = content.trim()
  const showText = !image || (
    text && text !== "[Image]" && text !== image.caption && text !== `Image ${label}`
  )

  return (
    <Button
      variant="outline"
      id={`option-${id}`}
      type="button"
      role={type}
      aria-checked={isSelected}
      disabled={disabled}
      onClick={onSelect}
      className={cn(
        "h-auto min-h-11 w-full justify-start whitespace-normal text-left p-4 rounded-xl border transition-all flex items-center gap-3.5 focus:outline-hidden focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-background cursor-pointer",
        isSelected
          ? "border-primary bg-primary/10 text-foreground font-medium shadow-2xs ring-1 ring-primary/30"
          : "border-border/80 bg-card text-foreground/90 hover:border-border hover:bg-muted/40",
        disabled && "opacity-60 cursor-not-allowed pointer-events-none",
        image && "items-start disabled:opacity-100",
        className
      )}
    >
      {/* Option Identifier Badge */}
      <div
        className={cn(
          "size-7 rounded-lg border text-xs font-bold flex items-center justify-center shrink-0 transition-colors",
          isSelected
            ? "border-primary bg-primary text-primary-foreground shadow-2xs"
            : "border-border/80 bg-muted/60 text-muted-foreground"
        )}
      >
        {isSelected && type === "checkbox" ? <Check className="size-3.5 stroke-[3]" /> : label}
      </div>

      <span className="min-w-0 flex-1 space-y-2 text-sm font-normal leading-relaxed sm:text-base">
        {image?.src ? (
          <img
            key={image.retryCount}
            src={image.src}
            alt={image.alt}
            onLoad={image.onLoad}
            onError={image.onError}
            referrerPolicy="no-referrer"
            className="aspect-[4/3] w-full rounded-lg bg-surface-muted object-contain"
          />
        ) : image ? (
          <Skeleton className="aspect-[4/3] w-full rounded-lg" aria-label="Image du choix" />
        ) : null}
        {image?.caption && <span className="block">{image.caption}</span>}
        {showText && <span className="block">{content}</span>}
      </span>
    </Button>
  )
}
