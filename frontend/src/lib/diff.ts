export interface DiffLine {
  type: "context" | "added" | "removed" | "hunk";
  text: string;
  oldNumber: number | null;
  newNumber: number | null;
}

const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/;

/** Turn a unified diff into numbered lines, leaving out the two file header lines. */
export function parseUnifiedDiff(diff: string): DiffLine[] {
  const lines: DiffLine[] = [];
  let oldNumber = 0;
  let newNumber = 0;
  let insideHunk = false;
  for (const raw of diff === "" ? [] : diff.split("\n")) {
    const hunk = HUNK.exec(raw);
    if (hunk !== null) {
      insideHunk = true;
      oldNumber = Number(hunk[1]);
      newNumber = Number(hunk[2]);
      lines.push({ type: "hunk", text: raw, oldNumber: null, newNumber: null });
    } else if (insideHunk) {
      const text = raw.slice(1);
      if (raw.startsWith("+")) {
        lines.push({ type: "added", text, oldNumber: null, newNumber: newNumber++ });
      } else if (raw.startsWith("-")) {
        lines.push({ type: "removed", text, oldNumber: oldNumber++, newNumber: null });
      } else {
        lines.push({
          type: "context",
          text,
          oldNumber: oldNumber++,
          newNumber: newNumber++,
        });
      }
    }
  }
  return lines;
}
