import { Field } from "@decky/ui";

interface Props {
  label: string;
  value: string;
  focusable?: boolean;
}

// A read-only row: a name and its value. The name keeps its own width and the value gets all that is left after
// a small gap, ending in "..." when it is longer than that. Steam's own value column does not shrink, so both are
// laid out here, in the space of the label (which takes the whole row when there is no value beside it).
export function ValueRow({ label, value, focusable }: Props) {
  return (
    <Field
      focusable={focusable}
      childrenLayout="below"
      label={
        // Width 0 with a minimum of 100%: the row fills what it is given and a long value cannot widen it.
        <div style={{ display: "flex", width: 0, minWidth: "100%", whiteSpace: "nowrap" }}>
          <span style={{ flex: "none", marginRight: "12px" }}>{label}</span>
          <span style={{ flex: "1 1 0", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", textAlign: "right", opacity: 0.6 }}>{value}</span>
        </div>
      }
    />
  );
}
