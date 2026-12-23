import { PanelSectionRow, ToggleField } from "@decky/ui";

import { setGameProfile } from "./api";
import type { FieldContext } from "./option-fields";
import { strings } from "./strings";
import { ValueRow } from "./value-row";

// The game's name as Steam's library has it (games installed only on the host PC are in it too).
function gameName(appid: string, fallback?: string): string {
  const overview = (window as any).appStore?.GetAppOverviewByAppID(Number(appid));
  return overview?.display_name ?? fallback ?? appid;
}

// The first rows of Color Adjustment while a game is streamed: whose settings are shown (the global ones or the game's own),
// and the one switch that gives the game settings of its own or takes them away again.
export function GameProfile({ status, change }: FieldContext) {
  if (!status.game) return null;
  return (
    <>
      <PanelSectionRow>
        <ValueRow label={strings.profileLabel} value={status.game_profile ? gameName(status.game.appid, status.game.name) : strings.profileGlobal} />
      </PanelSectionRow>
      <PanelSectionRow>
        <ToggleField
          label={strings.profileToggleLabel}
          checked={status.game_profile === true}
          onChange={(enabled: boolean) => change({ game_profile: enabled }, setGameProfile(enabled))}
        />
      </PanelSectionRow>
    </>
  );
}
