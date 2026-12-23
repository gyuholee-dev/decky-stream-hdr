import { DialogButton, Navigation } from "@decky/ui";

import { RemotePlayIcon } from "./icon";
import { useStatus } from "./status";
import { strings } from "./strings";

// Steam's own Remote Play settings page (Home > Settings > Remote Play); the panel closes so the page is seen.
const remotePlayRoute = "/settings/remoteplay";

function openRemotePlaySettings() {
  Navigation.CloseSideMenus();
  Navigation.Navigate(remotePlayRoute);
}

// The panel's header: the plugin name and, while a stream is running, a badge on the right that says
// whether HDR is being requested ("HDR") or not ("SDR"). The demo state always shows the HDR badge.
// In safe mode it says "SAFE" in grey. At the far right is an icon button that opens Steam's Remote Play settings.
export function TitleView() {
  const { status } = useStatus();
  const demo = status?.demo ?? false;
  const safe = !demo && status?.plugin === "safe";
  const streaming = demo || status?.stream === "applied";
  const hdrActive = !safe && (demo || (status?.hdr_active ?? false));

  return (
    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", width: "100%", whiteSpace: "nowrap" }}>
      <span>{strings.pluginName}</span>
      <span style={{ display: "flex", alignItems: "center", flex: "none" }}>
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
        <DialogButton
          aria-label={strings.remotePlayButton}
          onClick={openRemotePlaySettings}
          style={{
            width: "28px",
            minWidth: "28px",
            height: "28px",
            padding: "0",
            marginLeft: "8px",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: "16px",
            flex: "none",
          }}
        >
          <RemotePlayIcon />
        </DialogButton>
      </span>
    </div>
  );
}
