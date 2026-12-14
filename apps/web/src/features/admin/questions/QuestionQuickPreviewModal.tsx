import { AudioPlayer } from "@/components/common/AudioPlayer";
import React from "react";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetDescription, SheetFooter, SheetClose } from "@/components/ui/sheet";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { QuestionBankPreview } from "./bank/QuestionBankPreview";
import { CheckCircle2, BookOpen, Music, Tag, HelpCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { QuestionItem } from "../types";
import { renderHighlightedGapText } from "./components/StimulusRenderer";

interface QuestionQuickPreviewModalProps {
  question: QuestionItem | null;
  isOpen: boolean;
  onClose: () => void;
  onEdit: (q: QuestionItem) => void;
}

const LegacyQuestionQuickPreviewModal: React.FC<QuestionQuickPreviewModalProps> = ({
  question,
  isOpen,
  onClose,
  onEdit,
}) => {
  const previewTrigger = React.useRef<HTMLElement | null>(null);
  const gapsData = React.useMemo(() => {
    if (Array.isArray(question?.scoring_payload?.gaps) && question.scoring_payload.gaps.length > 0) {
      return question.scoring_payload.gaps;
    }
    if (Array.isArray(question?.response_metadata?.gaps) && question.response_metadata.gaps.length > 0) {
      return question.response_metadata.gaps;
    }
    if (question?.options && question.options.length > 0) {
      const hasPrefix = question.options.some((o) => /^\[\d+\]\s*/.test(o.content));
      if (hasPrefix) {
        const grouped: Record<string, any[]> = {};
        question.options.forEach((opt) => {
          const match = opt.content.match(/^\[(\d+)\]\s*(.*)/);
          if (match) {
            const gapId = match[1];
            if (!grouped[gapId]) grouped[gapId] = [];
            grouped[gapId].push({
              ...opt,
              content: match[2],
            });
          }
        });
        return Object.entries(grouped).map(([gapId, opts], idx) => ({
          gap_id: gapId,
          order_index: idx,
          options: opts,
        }));
      }
    }
    return null;
  }, [question?.scoring_payload, question?.response_metadata, question?.options]);

  if (!isOpen || !question) return null;

  return (
    <Dialog open={isOpen} onOpenChange={(open) => { if (!open) onClose(); }}>
      <DialogContent
        hideClose
        className="flex max-h-[90dvh] w-[calc(100%-2rem)] max-w-3xl flex-col gap-0 overflow-hidden rounded-2xl p-0"
        onOpenAutoFocus={() => { previewTrigger.current = document.activeElement instanceof HTMLElement ? document.activeElement : null; }}
        onCloseAutoFocus={(event) => { event.preventDefault(); previewTrigger.current?.focus(); }}
      >
        {/* Header */}
        <DialogHeader className="border-b border-border bg-surface-muted p-4 text-left">
          <DialogTitle>Aperçu de la question</DialogTitle>
          <DialogDescription className="sr-only">Consultez le document, l’énoncé et la correction.</DialogDescription>
          <div className="flex items-center gap-2.5 flex-wrap">
            <span className="font-mono text-2xs px-2 py-0.5 rounded bg-muted font-bold text-foreground">
              v{question.version}
            </span>
            <span className="text-2xs font-bold uppercase px-2 py-0.5 rounded bg-primary/10 text-primary">
              {question.target_cefr || question.level}
            </span>
            <span className="text-2xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
              Diff: {question.difficulty}/5
            </span>
            <span className="text-2xs px-2 py-0.5 rounded bg-muted text-muted-foreground">
              {question.points} pt{question.points > 1 ? "s" : ""}
            </span>
            <span className="text-2xs font-mono text-muted-foreground">
              #{question.id.slice(0, 8)}
            </span>
            {gapsData && gapsData.length > 0 && (
              <span className="text-2xs px-2 py-0.5 rounded bg-primary/10 text-primary font-semibold">
                Texte à trous • {gapsData.length} lacunes
              </span>
            )}
          </div>

        </DialogHeader>

        {/* Modal Body */}
        <div className="min-h-0 flex-1 overflow-y-auto space-y-6 p-4 text-sm sm:p-6">
          {/* Linked Stimulus / Document */}
          {question.stimulus && (
            <div className="p-4 rounded-xl border border-border/80 bg-muted/10 space-y-2.5">
              <div className="flex items-center gap-2 text-primary font-semibold text-2xs uppercase tracking-wider">
                <BookOpen className="h-3.5 w-3.5" />
                Document support — {question.stimulus.title}
              </div>

              {question.stimulus.content && (
                <div className="text-foreground/90 leading-relaxed font-sans text-xs whitespace-pre-wrap bg-card p-3 rounded-lg border border-border/60">
                  {renderHighlightedGapText(question.stimulus.content)}
                </div>
              )}

              {question.stimulus.media_url && (
                <div className="pt-2">
                  <AudioPlayer variant="inline" title="Audio du document" src={question.stimulus.media_url} />
                </div>
              )}
            </div>
          )}

          {/* Question Media */}
          {question.media_url && !question.stimulus?.media_url && (
            <div className="p-3 rounded-xl border border-border bg-muted/10 space-y-2">
              <div className="flex items-center gap-1.5 text-2xs font-semibold text-primary">
                <Music className="h-3.5 w-3.5" /> Audio de la question
              </div>
              <AudioPlayer variant="inline" title="Audio de la question" src={question.media_url} />
            </div>
          )}

          {/* Question Prompt */}
          <div className="space-y-1.5">
            <div className="text-2xs font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
              <HelpCircle className="h-3.5 w-3.5" /> Énoncé
            </div>
            <div className="text-sm font-semibold text-foreground leading-snug">
              {question.prompt}
            </div>
          </div>

          {/* Options / Multi-gap rendering */}
          {gapsData && gapsData.length > 0 ? (
            <div className="space-y-4 pt-1">
              <div className="text-2xs font-bold uppercase tracking-wider text-muted-foreground flex items-center justify-between">
                <span>Options par trou ({gapsData.length} lacunes à compléter)</span>
                <span className="text-primary font-mono lowercase">Format Texte à trous</span>
              </div>
              <div className="space-y-3.5">
                {gapsData.map((gap: any, gapIdx: number) => {
                  const gapKey = String(gap.gap_id || gapIdx + 1);
                  const optionsList = gap.options || [];
                  return (
                    <div key={gapKey} className="p-3.5 rounded-xl border border-border bg-card space-y-2.5 shadow-xs">
                      <div className="flex items-center justify-between border-b border-border/70 pb-2">
                        <span className="font-mono text-xs font-bold text-primary px-2 py-0.5 rounded-md bg-primary/10 border border-primary/20">
                          Trou [{gapKey}]
                        </span>
                        {gap.cue_text && (
                          <span className="text-2xs text-muted-foreground italic">{gap.cue_text}</span>
                        )}
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {optionsList.map((opt: any, optIdx: number) => (
                          <div
                            key={opt.id || optIdx}
                            className={`p-2.5 rounded-lg border text-xs flex items-start justify-between gap-2.5 ${
                              opt.is_correct
                                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-950 dark:text-emerald-100 font-medium"
                                : "bg-background border-border text-foreground"
                            }`}
                          >
                            <div className="flex items-start gap-2">
                              <span className="font-mono text-2xs font-bold px-1.5 py-0.5 rounded bg-muted/80 text-muted-foreground">
                                {String.fromCharCode(65 + optIdx)}
                              </span>
                              <div>
                                <span>{opt.content}</span>
                                {opt.explanation && (
                                  <div className="text-2xs text-muted-foreground mt-0.5 italic">
                                    {opt.explanation}
                                  </div>
                                )}
                                {!opt.is_correct && opt.distractor_rationale && (
                                  <div className="text-2xs text-amber-600/90 dark:text-amber-400/90 mt-0.5 italic">
                                    Piège : {opt.distractor_rationale}
                                  </div>
                                )}
                              </div>
                            </div>
                            {opt.is_correct && (
                              <span className="flex items-center gap-1 text-2xs font-bold text-emerald-600 dark:text-emerald-400 shrink-0">
                                <CheckCircle2 className="h-3.5 w-3.5" /> Correcte
                              </span>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : question.options && question.options.length > 0 ? (
            <div className="space-y-2 pt-1">
              <div className="text-2xs font-bold uppercase tracking-wider text-muted-foreground">
                Options de réponse ({question.options.length})
              </div>
              <div className="grid grid-cols-1 gap-2">
                {question.options.map((opt, i) => (
                  <div
                    key={opt.id || i}
                    className={`p-3 rounded-xl border flex items-start justify-between gap-3 transition ${
                      opt.is_correct
                        ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-950 dark:text-emerald-100"
                        : "bg-card border-border text-foreground"
                    }`}
                  >
                    <div className="flex items-start gap-2.5">
                      <span className="font-mono text-2xs font-bold px-1.5 py-0.5 rounded bg-muted/80 text-muted-foreground">
                        {String.fromCharCode(65 + i)}
                      </span>
                      <div>
                        <div className="font-medium">{opt.content}</div>
                        {opt.explanation && (
                          <div className="text-2xs text-muted-foreground mt-1 italic">
                            {opt.explanation}
                          </div>
                        )}
                      </div>
                    </div>

                    {opt.is_correct && (
                      <span className="flex items-center gap-1 text-2xs font-bold text-emerald-600 dark:text-emerald-400 shrink-0">
                        <CheckCircle2 className="h-4 w-4" /> Correcte
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          ) : null}

          {/* Explanation */}
          {question.explanation && (
            <div className="p-3 rounded-xl border border-border bg-muted/15 space-y-1">
              <span className="font-semibold text-2xs text-foreground block">
                Explication pédagogique :
              </span>
              <p className="text-muted-foreground leading-relaxed">
                {question.explanation}
              </p>
            </div>
          )}

          {/* Skill Tags */}
          {question.skill_tags && question.skill_tags.length > 0 && (
            <div className="space-y-1.5 pt-1">
              <div className="text-2xs font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                <Tag className="h-3 w-3" /> Compétences associées
              </div>
              <div className="flex flex-wrap gap-1.5">
                {question.skill_tags.map((tag, i) => (
                  <span
                    key={tag.id || i}
                    className="px-2 py-1 rounded-md bg-muted text-muted-foreground text-2xs border border-border flex items-center gap-1.5"
                  >
                    <span className="font-mono font-bold text-foreground">
                      {tag.skill_code || tag.skill_id?.slice(0, 8) || "Skill"}
                    </span>
                    <span>({Math.round((tag.weight || 0) * 100)}%)</span>
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <DialogFooter className="border-t border-border bg-surface-muted p-3">
          <DialogClose asChild>
            <Button type="button" variant="outline" className="min-h-11">Fermer</Button>
          </DialogClose>
          <Button
            type="button"
            onClick={() => {
              onClose();
              onEdit(question);
            }}
            className="min-h-11 gap-1.5"
          >
            Ouvrir dans l'atelier complet
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};

export const QuestionQuickPreviewModal: React.FC<QuestionQuickPreviewModalProps> = (props) => {
  if (!props.question?.bank_payload) return <LegacyQuestionQuickPreviewModal {...props} />;
  return <Sheet open={props.isOpen} onOpenChange={open => { if (!open) props.onClose(); }}>
    <SheetContent side="bottom" className="mx-auto max-h-[92dvh] max-w-5xl rounded-t-2xl p-0">
      <SheetHeader className="px-6"><SheetTitle>Aperçu de la question</SheetTitle><SheetDescription>Affichage candidat et correction éditoriale dans le contexte du groupe.</SheetDescription></SheetHeader>
      <div className="min-h-0 overflow-y-auto px-6 pb-6"><QuestionBankPreview question={props.question} /></div>
      <SheetFooter className="flex-row justify-end px-6"><SheetClose asChild><Button variant="outline" className="min-h-11">Fermer</Button></SheetClose><Button className="min-h-11" onClick={() => { props.onEdit(props.question!); props.onClose(); }}>Modifier la question</Button></SheetFooter>
    </SheetContent>
  </Sheet>;
};
