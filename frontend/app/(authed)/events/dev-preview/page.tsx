// frontend/app/(authed)/events/dev-preview/page.tsx
//
// Dev-only visual QA page for the competition-surface primitives. Not linked
// from nav. Safe to delete once the real event pages are reviewed, or keep
// as a living style reference — reviewer's call.

import {
  Panel,
  PanelHeader,
  PanelBody,
  HexBadge,
  ActRail,
  StatusPill,
  SectionHead,
  DimensionStrip,
} from "@/components/competition";

const SAMPLE_TEAMS = [
  { id: "11111111-1111-1111-1111-111111111111", name: "Blue Team", color: null },
  { id: "22222222-2222-2222-2222-222222222222", name: "Red Squad", color: "#E85D5D" },
  { id: "33333333-3333-3333-3333-333333333333", name: "Nightfall", color: null },
  { id: "44444444-4444-4444-4444-444444444444", name: "Zephyr", color: null },
];

export default function CompetitionPrimitivesPreview() {
  return (
    <div className="mx-auto max-w-3xl space-y-8 p-8">
      <h1 className="font-comp-display text-2xl text-comp-text">
        Competition Surface — Primitives Preview
      </h1>

      <section className="space-y-3">
        <SectionHead label="Status Pills" />
        <div className="flex gap-3">
          <StatusPill variant="live" />
          <StatusPill variant="enrolling" />
        </div>
      </section>

      <section className="space-y-3">
        <SectionHead label="Act Rail" />
        <Panel>
          <PanelBody>
            <ActRail phase="Active" />
          </PanelBody>
        </Panel>
      </section>

      <section className="space-y-3">
        <SectionHead label="Enrolled Teams" count={SAMPLE_TEAMS.length} />
        <Panel>
          <PanelHeader>
            <span className="font-comp-mono text-sm text-comp-text">Roster</span>
            <StatusPill variant="enrolling" />
          </PanelHeader>
          <PanelBody className="flex gap-3">
            {SAMPLE_TEAMS.map((t) => (
              <HexBadge key={t.id} teamId={t.id} teamName={t.name} color={t.color} />
            ))}
          </PanelBody>
        </Panel>
      </section>

      <section className="space-y-3">
        <SectionHead label="Dimensions (Preview)" />
        <Panel alt>
          <PanelBody>
            <DimensionStrip />
          </PanelBody>
        </Panel>
      </section>
    </div>
  );
}
