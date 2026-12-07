# Design contract

**User and job:** An Odia educator, cultural organization, author, or listener turns a long recording into an editable, source-linked manuscript without needing to understand audio tooling.

**Visual direction:** A working publisher's studio: pine-green navigation, editorial paper surfaces, muted leaf colors, and one printed-book cover motif. Odia display and manuscript text use a serif face; controls use a clear sans face. The memorable element is the small, crafted cover, while the rest of the interface stays quiet and workmanlike.

**Workflow shape:** Library → recording setup → audio preparation → transcript review → chapter writing → citation check → export. One page keeps the transcript/audio source next to the manuscript. No fabricated usage metrics or sample outcomes are shown.

**Required states:** Empty library, upload validation, working/ready/failed audio states, absent provider credentials, transcript empty/review, cited/uncited manuscript, API unavailable, and export-without-content errors.

**Responsive behavior:** Persistent narrow navigation on desktop; icon rail at tablet sizes; one-column source/editor stack on phones; horizontal scroll for process steps; dialog fields collapse without clipping.

**Acceptance observations:** Keyboard-visible focus, reduced-motion support, Odia content throughout the key workflow, original-audio playback from timestamped segments, source IDs on authored blocks, and no AI text or quality result presented without an actual configured process.
