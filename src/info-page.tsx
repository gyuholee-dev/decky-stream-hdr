import { DialogBody, DialogButton, Focusable, Navigation } from "@decky/ui";

import { useRef } from "react";
import type { ReactNode } from "react";

import { RepositoryIcon } from "./icon";
import { pluginInfo } from "./info";
import { ScrollWindow } from "./scroll-window";
import { strings } from "./strings";

// Route of the info page. It is registered in index.tsx and opened by the "Plugin Info" button.
export const infoRoute = "/streamhdr-info";

// The page is laid out like GitHub renders a README: a heading with a thin line under it, text with a comfortable
// line height, and real lists whose wrapped lines align under the first word.
const LINE_COLOR = "rgba(255, 255, 255, 0.3)";

function SectionHeader({ children, title }: { children: ReactNode; title?: boolean }) {
  return (
    <div
      style={{
        fontSize: title ? "1.75rem" : "1.5rem",
        fontWeight: 600,
        lineHeight: 1.25,
        paddingBottom: "8px",
        marginTop: "24px",
        marginBottom: "16px",
        borderBottom: `1px solid ${LINE_COLOR}`,
      }}
    >
      {children}
    </div>
  );
}

// A smaller heading inside a section, like the ### headings under the title of a README.
function SubHeader({ children }: { children: ReactNode }) {
  return <div style={{ fontSize: "1.25rem", fontWeight: 600, lineHeight: 1.25, marginTop: "24px", marginBottom: "16px" }}>{children}</div>;
}

function Section({ heading, title, children }: { heading: string; title?: boolean; children: ReactNode }) {
  return (
    <div>
      <SectionHeader title={title}>{heading}</SectionHeader>
      {children}
    </div>
  );
}

function Paragraph({ children }: { children: ReactNode }) {
  return <div style={{ lineHeight: 1.5, marginBottom: "16px" }}>{children}</div>;
}

// A bulleted or numbered list; `ordered` numbers the items.
function Items({ items, ordered }: { items: string[]; ordered?: boolean }) {
  const List = ordered ? "ol" : "ul";
  return (
    <List style={{ listStyleType: ordered ? "decimal" : "disc", paddingLeft: "2em", margin: "0 0 16px 0", lineHeight: 1.5 }}>
      {items.map((text, index) => (
        <li key={text} style={{ marginTop: index === 0 ? 0 : "4px" }}>
          {text}
        </li>
      ))}
    </List>
  );
}

export function InfoPage() {
  const info = strings.info;
  const buttonBox = useRef<HTMLDivElement>(null);
  return (
    // The back button returns to the previous screen. The window scrolls with the stick or d-pad; reaching the end focuses the GitHub button, and going back up gives the focus back to the window.
    <ScrollWindow onCancel={() => Navigation.NavigateBack()} endRef={buttonBox}>
      <div
        style={{
          padding: "0 30px 24px",
          // Break between words, not inside them; only text that cannot break otherwise wraps anywhere.
          wordBreak: "keep-all",
          overflowWrap: "anywhere",
        }}
      >
        <DialogBody>
          <Section heading={strings.pluginName} title>
            <SubHeader>{info.aboutHeading}</SubHeader>
            <Paragraph>{info.about}</Paragraph>
            <SubHeader>{info.featuresHeading}</SubHeader>
            <Paragraph>{info.featuresIntro}</Paragraph>
            <Items items={info.features} />
          </Section>
          <Section heading={info.usageHeading}>
            <Items items={info.usage} ordered />
            <SubHeader>{info.fourKHeading}</SubHeader>
            <Items items={info.fourK} />
            <SubHeader>{info.frameHeading}</SubHeader>
            <Items items={info.frame} />
            <SubHeader>{info.colorHeading}</SubHeader>
            <Items items={info.color} />
            <SubHeader>{info.analysisHeading}</SubHeader>
            <Items items={info.analysis} />
          </Section>
          <Section heading={info.requirementsHeading}>
            <Items items={info.requirements} />
          </Section>
          <Section heading={info.hostHeading}>
            <Items items={info.host} />
          </Section>
          <Section heading={info.clientHeading}>
            <Items items={info.client} />
          </Section>
          <Section heading={info.knownIssuesHeading}>
            <Items items={info.knownIssues} />
          </Section>
          <Section heading={info.detailsHeading}>
            <Items items={[`${info.version}: ${pluginInfo.version}`, `${info.author}: ${pluginInfo.author}`, `${info.license}: ${pluginInfo.license}`]} />
            {/* A button at the right edge: as tall as Steam's own buttons (like Reset All Settings), but only as wide as its content. */}
            <div ref={buttonBox}>
              <Focusable style={{ display: "flex", justifyContent: "flex-end" }}>
                <DialogButton
                  onClick={() => Navigation.NavigateToExternalWeb(pluginInfo.repositoryUrl)}
                  style={{ width: "auto", minWidth: "auto", paddingLeft: "28px", paddingRight: "28px", display: "inline-flex", alignItems: "center" }}
                >
                  <span style={{ display: "inline-flex", marginRight: "10px" }}>
                    <RepositoryIcon />
                  </span>
                  {strings.githubButton}
                </DialogButton>
              </Focusable>
            </div>
          </Section>
        </DialogBody>
      </div>
    </ScrollWindow>
  );
}
