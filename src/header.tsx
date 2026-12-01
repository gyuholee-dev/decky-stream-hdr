import { useStatus } from "./status";
import { strings } from "./strings";

// The panel's header: the plugin name and, while a stream is running, a badge on the right that says
// whether HDR is being requested ("HDR") or not ("SDR"). The demo state always shows the HDR badge.
// In safe mode it says "SAFE" in grey.
export function TitleView() {
  const { status } = useStatus();
  const demo = status?.demo ?? false;
  const safe = !demo && status?.plugin === "safe";
  const streaming = demo || status?.stream === "applied";
  const hdrActive = !safe && (demo || (status?.hdr_active ?? false));

  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%" }}>
      <span>{strings.pluginName}</span>
      {(safe || streaming) && (
        <span
          style={{
            // Steam's title row sets a tall line height and may stretch its children, so the badge fixes its own size.
            flex: "none",
            alignSelf: "center",
            height: "20px",
            lineHeight: "20px",
            padding: "0 8px",
            borderRadius: "4px",
            fontSize: "12px",
            fontWeight: 700,
            letterSpacing: "0.5px",
            background: hdrActive ? "#1a9fff" : "rgba(255, 255, 255, 0.15)",
            color: hdrActive ? "#ffffff" : "#dcdedf",
          }}
        >
          {safe ? "SAFE" : hdrActive ? "HDR" : "SDR"}
        </span>
      )}
    </div>
  );
}
