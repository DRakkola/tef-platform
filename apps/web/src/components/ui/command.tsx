import { Command as Primitive } from "cmdk";
import type { ComponentProps } from "react";
import { Search } from "lucide-react";
import { cn } from "@/lib/utils";

export const Command = Primitive;
export const CommandEmpty = Primitive.Empty;
export function CommandInput(props: ComponentProps<typeof Primitive.Input>) {
  return (
    <div className="flex items-center gap-2 border-b px-3">
      <Search aria-hidden="true" className="size-4 text-muted-foreground" />
      <Primitive.Input
        {...props}
        className={cn(
          "h-11 min-w-0 flex-1 bg-transparent focus-visible:outline-ring",
          props.className,
        )}
      />
    </div>
  );
}
export function CommandList(props: ComponentProps<typeof Primitive.List>) {
  return (
    <Primitive.List
      {...props}
      className={cn(
        "max-h-[min(40dvh,20rem)] overflow-y-auto overscroll-contain p-1",
        props.className,
      )}
    />
  );
}
export function CommandGroup(props: ComponentProps<typeof Primitive.Group>) {
  return (
    <Primitive.Group
      {...props}
      className={cn(
        "p-1 [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-2 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:font-semibold [&_[cmdk-group-heading]]:text-muted-foreground",
        props.className,
      )}
    />
  );
}
export function CommandItem(props: ComponentProps<typeof Primitive.Item>) {
  return (
    <Primitive.Item
      {...props}
      className={cn(
        "cursor-pointer rounded-lg px-3 py-2 data-[selected=true]:bg-accent data-[selected=true]:text-primary-text data-[disabled=true]:opacity-50",
        props.className,
      )}
    />
  );
}
