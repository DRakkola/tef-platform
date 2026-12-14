import * as React from "react";
import { Slider as SliderPrimitive } from "radix-ui";
import { cn } from "@/lib/utils";

function Slider({
  className,
  track,
  thumbClassName,
  thumbLabel,
  thumbValueText,
  ...props
}: React.ComponentProps<typeof SliderPrimitive.Root> & {
  thumbLabel: string;
  thumbValueText?: string;
  track?: React.ReactNode;
  thumbClassName?: string;
}) {
  return (
    <SliderPrimitive.Root
      data-slot="slider"
      className={cn(
        "relative flex h-8 w-full cursor-pointer touch-none select-none items-center px-2 data-disabled:cursor-default",
        className,
      )}
      {...props}
    >
      <SliderPrimitive.Track
        className={cn(
          "relative grow overflow-hidden",
          !track && "h-1.5 rounded-full border border-input bg-muted",
        )}
      >
        {track ?? (
          <SliderPrimitive.Range className="absolute h-full rounded-full bg-primary-text" />
        )}
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb
        aria-label={thumbLabel}
        aria-valuetext={thumbValueText}
        className={cn(
          "block size-3.5 rounded-full border-2 border-card bg-primary-text ring-1 ring-primary-text outline-none focus-visible:ring-2 focus-visible:ring-focus focus-visible:ring-offset-2 focus-visible:ring-offset-card",
          thumbClassName,
        )}
      />
    </SliderPrimitive.Root>
  );
}

export { Slider };
