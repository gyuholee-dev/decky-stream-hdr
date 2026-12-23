// Japanese and Chinese put no spaces between words, so "word-break: keep-all" alone can't tell where a
// line may end. This marks those places with a zero-width space, using the browser's word dictionary.
// Korean and English text is returned as it is.

const KANA = /[\u3040-\u30ff]/;
const HAN = /[\u3400-\u9fff]/;
const CJK = /[\u3040-\u30ff\u3400-\u9fff]/;
const OPENING = /[(\[{「『（【《“‘]$/;
// Particles and endings stay on the line of the word they belong to.
const JAPANESE_ENDING = /^(?:[\u3041-\u309f]{1,2}|ください|ません|ました)$/;
const CHINESE_ENDING = /^[的了吗嗎呢吧地得着著过過值]$/;
// Words of this plugin's texts that the dictionary cuts in two.
const WHOLE_WORDS = [
  "エンコード", "フレーム生成",
  "串流", "帧生成", "畫格生成", "伽马值", "客户端", "用戶端", "主机端", "主機端", "算繪", "滤波器", "內嵌", "设为", "設為",
].map((word) => ({ word, split: new RegExp(word.split("").join("\u200b?"), "g") }));

export function markWordBreaks(text: string): string {
  const Segmenter = (Intl as any).Segmenter;
  if (!Segmenter || !(KANA.test(text) || HAN.test(text))) return text;
  const japanese = KANA.test(text);
  const ending = japanese ? JAPANESE_ENDING : CHINESE_ENDING;

  let result = "";
  let previous = "";
  for (const { segment, isWordLike } of new Segmenter(japanese ? "ja" : "zh", { granularity: "word" }).segment(text)) {
    const startsWord = isWordLike || OPENING.test(segment);
    // Never before closing punctuation or after opening punctuation, and only where one side is CJK.
    if (previous && startsWord && !OPENING.test(previous) && !ending.test(segment) && (CJK.test(previous) || CJK.test(segment))) {
      result += "\u200b";
    }
    result += segment;
    previous = segment;
  }
  return WHOLE_WORDS.reduce((marked, { word, split }) => marked.replace(split, word), result);
}
