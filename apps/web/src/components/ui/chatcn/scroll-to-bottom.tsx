// Adapted from chatcn for Prep Your TEF. License: https://chatcn.dev/docs/license
"use client";

import * as React from "react";
import { useConversation } from "@/components/ui/chatcn/conversation";
import { ArrowDownIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

function ScrollToBottom({
  className,
  onClick,
  ...props
}: React.ComponentProps<typeof Button>) {
  const ctx = useConversation();
  if (!ctx) throw new Error("ScrollToBottom must be used inside Conversation.");
  if (ctx.isAtBottom) return null;
  return (
    <Button
      type="button"
      size="icon"
      variant="outline"
      aria-label="Aller au dernier message"
      data-slot="scroll-to-bottom"
      className={cn(
        "absolute inset-x-0 bottom-2 mx-auto size-11 bg-card shadow-sm",
        className,
      )}
      onClick={(event) => {
        onClick?.(event);
        if (!event.defaultPrevented) ctx.scrollToBottom({ behavior: "smooth" });
      }}
      {...props}
    >
      <ArrowDownIcon aria-hidden="true" />
    </Button>
  );
}
export { ScrollToBottom };
