// Adapted from chatcn for Prep Your TEF. License: https://chatcn.dev/docs/license
"use client";

import * as React from "react";
import {
  Conversation,
  ConversationContent,
  useConversation,
} from "@/components/ui/chatcn/conversation";
import { ScrollToBottom } from "@/components/ui/chatcn/scroll-to-bottom";
import { AudioLines } from "lucide-react";
import { cn } from "@/lib/utils";

export interface TranscriptSegment {
  id: string;
  role: "user" | "assistant";
  text: string;
  live?: boolean;
  interrupted?: boolean;
}
interface TranscriptProps {
  segments: TranscriptSegment[];
  userLabel: string;
  assistantLabel: string;
  className?: string;
}
/** Announces finished assistant segments through the conversation's live region. */
function useAnnounce(
  segments: TranscriptSegment[],
  enabled: boolean,
  announce?: (t: string) => void,
) {
  const seen = React.useRef<Set<string> | null>(null);
  React.useEffect(() => {
    // History present on mount is not read out.
    if (seen.current === null) {
      seen.current = new Set(segments.filter((s) => !s.live).map((s) => s.id));
      return;
    }
    if (!enabled || !announce) return;
    for (const s of segments) {
      if (s.role !== "assistant" || s.live || seen.current.has(s.id)) continue;
      seen.current.add(s.id);
      const text = s.text.trim();
      if (text) announce(s.interrupted ? `${text} (interrompu)` : text);
    }
  }, [segments, enabled, announce]);
}

/* -------------------------------------------------------------------------------------------------
 * Body
 * -----------------------------------------------------------------------------------------------*/

function FollowingBody({
  segments,
  userLabel,
  assistantLabel,
}: TranscriptProps) {
  const ctx = useConversation();
  useAnnounce(segments, true, ctx?.announce);
  if (!segments.length)
    return (
      <div
        data-slot="transcript-empty"
        className="flex flex-1 flex-col items-center justify-center gap-2 text-center text-sm text-muted-foreground"
      >
        <AudioLines aria-hidden="true" className="size-5" />
        La transcription apparaîtra dès les premiers mots.
      </div>
    );
  return segments.map((segment) => {
    const speaker = segment.role === "user" ? userLabel : assistantLabel;
    return (
      <section
        key={segment.id}
        data-slot="transcript-group"
        data-role={segment.role}
        aria-label={speaker}
        className="space-y-1"
      >
        <h3
          className={cn(
            "text-xs font-semibold",
            segment.role === "user"
              ? "text-primary-text"
              : "text-muted-foreground",
          )}
        >
          {speaker}
        </h3>
        <p
          data-slot="transcript-segment"
          className="whitespace-pre-wrap text-sm leading-relaxed [overflow-wrap:anywhere]"
        >
          {segment.text}
          {segment.interrupted && (
            <span className="ml-2 text-xs text-muted-foreground">
              (interrompu)
            </span>
          )}
        </p>
      </section>
    );
  });
}

export const Transcript = React.memo(function Transcript({
  className,
  ...body
}: TranscriptProps) {
  return (
    <Conversation
      anchor={false}
      data-slot="transcript"
      data-layout="stacked"
      className={cn("min-h-0 flex-1", className)}
    >
      <ConversationContent
        label="Transcription indicative"
        className="min-h-full max-w-none gap-4 px-4 py-4 sm:px-6"
      >
        <FollowingBody {...body} />
      </ConversationContent>
      <ScrollToBottom />
    </Conversation>
  );
});
