import type { ReactNode } from "react";

import { markWordBreaks } from "./word-breaks";

// Korean and similar languages are broken between words, not inside them (Steam's own style would
// split a word at the end of a line). Very long unbreakable text such as a path still wraps.
// This is the text that may take several lines: the rest of the panel is kept on one line.
export function KeepAll({ children }: { children: ReactNode }) {
  return <span style={{ whiteSpace: "normal", wordBreak: "keep-all", overflowWrap: "anywhere" }}>{typeof children === "string" ? markWordBreaks(children) : children}</span>;
}
