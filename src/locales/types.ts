import type { Strings } from "./en";

// All texts of a language once English has filled the gaps.
export type ResolvedStrings = Strings;

// What a language file provides: anything left out is taken from English.
export type LocaleStrings = Partial<Omit<Strings, "errors" | "info">> & {
  errors?: Record<string, string>;
  info?: Partial<Strings["info"]>;
};
