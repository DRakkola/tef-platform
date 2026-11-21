import type { Presentation, RichBlock, ResolvedAsset } from "./contracts";

export const record = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
export const records = (value: unknown) =>
  Array.isArray(value) ? value.map(record) : [];
const escape = (value: unknown) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/([\\`*_[\]{}|#~])/g, "\\$1");
export function compilePresentation(
  blocks: RichBlock[],
  original: Presentation,
  assets: ResolvedAsset[],
): Presentation {
  const gaps: Presentation["gap_tokens"] = [];
  const refs = original.asset_refs;
  const runs = (value: unknown): string =>
    records(value)
      .map((run) => {
        if (run.type === "gap") {
          const gap = original.gap_tokens.find((g) => g.gap_id === run.gap_id);
          const token = gap?.markdown_token || `⟦${String(run.gap_id)}⟧`;
          gaps.push({
            gap_id: String(run.gap_id),
            markdown_token: token,
            display_label: String(
              run.source_label || gap?.display_label || "___",
            ),
          });
          return token;
        }
        let text = escape(run.text);
        const marks = Array.isArray(run.marks) ? run.marks : [];
        if (marks.includes("STRONG")) text = `**${text}**`;
        if (marks.includes("EMPHASIS")) text = `*${text}*`;
        if (marks.includes("STRIKETHROUGH")) text = `~~${text}~~`;
        return text;
      })
      .join("");
  const source = blocks.filter((b) => b.audience === "CANDIDATE");
  const markdown = source
    .map((block) => {
      const b = record(block);
      if (b.type === "paragraph") return runs(b.runs);
      if (b.type === "heading")
        return `${"#".repeat(Number(b.level))} ${escape(b.text)}`;
      if (b.type === "field_group")
        return records(b.fields)
          .map((f) => `**${escape(f.label)}** : ${escape(f.value)}`)
          .join("  \n");
      if (b.type === "list")
        return records(b.items)
          .map(
            (item, i) => `${b.ordered ? `${i + 1}.` : "-"} ${runs(item.runs)}`,
          )
          .join("\n");
      if (b.type === "table") {
        const columns = records(b.columns);
        return [
          `| ${columns.map((c) => escape(c.label)).join(" | ")} |`,
          `| ${columns.map(() => "---").join(" | ")} |`,
          ...records(b.rows).map(
            (row) =>
              `| ${columns.map((c) => runs(records(row.cells).find((cell) => cell.column_id === c.column_id)?.runs)).join(" | ")} |`,
          ),
        ].join("\n");
      }
      if (b.type === "image") {
        const ref = record(b.asset);
        const index = refs.findIndex(
          (r) => r.id === ref.id && r.revision === ref.revision,
        );
        const asset = assets[index];
        if (!asset)
          throw new Error(
            "L’illustration attachée n’est pas disponible. Rechargez le document avant de régénérer son affichage.",
          );
        return `![${escape(b.alternative_text_policy === "REVIEW_ONLY" ? "Illustration" : b.alternative_text)}](${asset.path})${b.caption ? `\n\n${escape(b.caption)}` : ""}`;
      }
      if (b.type === "dialogue")
        return records(b.turns)
          .map((t) => `**${escape(t.speaker)}** : ${escape(t.text)}`)
          .join("\n\n");
      return ""; // Audio bytes/transcripts are never synthesized into the visible document.
    })
    .filter(Boolean)
    .join("\n\n");
  return {
    ...original,
    markdown,
    source_block_ids: source.map((b) => b.block_id),
    gap_tokens: gaps,
  };
}
