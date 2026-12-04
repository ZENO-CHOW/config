---
name: html-flowchart
description: Create or revise clear, self-contained HTML flowcharts for project and business processes. Use when the deliverable should be an attractive, readable HTML diagram that does not depend on Draw.io or other desktop diagramming software.
---

# HTML Flowcharts

Create standalone HTML flowcharts that help a reader understand the real sequence of work, responsible actors, decisions, and outcomes. Keep the page focused on the process; do not turn it into a general dashboard or product mockup.

## Workflow

1. **Establish the flow facts.** Prefer current code and active configuration for actual runtime paths. Use current architecture documentation to explain behavior. Treat planning documents, design proposals, and old diagrams as historical or target material unless their status is confirmed. Label actual, proposed, and unverified paths explicitly. Extract the entry, major stages, handoffs, parallel work, decisions, outputs, and meaningful failure or skip states before drawing.

2. **Choose a readable structure.** Put the end-to-end path first. Use a swimlane when actor or system responsibility changes are central to understanding the process. Show parallel work side by side. Put detailed branches in a separate view when adding them would crowd the overview. Use flowchart shapes consistently: start/end for entry and completion, process boxes for work, diamonds for decisions, and clearly labeled yes/no or outcome edges. Keep “not reviewed,” “incomplete,” and “passed” as distinct states.

3. **Build a self-contained page.** Use inline HTML, CSS, SVG, and only the small amount of JavaScript needed for meaningful navigation such as switching between main and detail views or choosing a real runtime entry. Do not require Draw.io, a rendering application, a server, a CDN, or network access. Avoid adding controls that do not change what the reader sees.

4. **Make the diagram easy to scan.** Keep node labels short and explain details beside the diagram. Use a restrained palette with a small legend; pair color with labels or shape so meaning does not depend on color alone. Align nodes to a clear grid, leave space around branches, route arrows orthogonally, and keep connectors away from unrelated nodes. Label decision outcomes and the point where parallel paths join. Prefer whitespace over decorative cards, gradients, icons, or dense prose.

5. **Support common viewing sizes.** Make the diagram legible on desktop and narrow screens. When the diagram cannot fit on a small screen without shrinking text, allow horizontal scrolling rather than compressing the labels. Make controls keyboard accessible, expose tab and selected states to assistive technology, include SVG titles/descriptions, and provide a useful print layout when the page has multiple views.

6. **Keep interactive state consistent.** The initial view must explain a useful path without interaction. When a control changes the entry, mode, or detail view, update all related labels and selected states together. Keep script logic small; add JSDoc types for nontrivial data objects and collections.

## Check before delivery

- Confirm every stage and branch is supported by the chosen sources; do not present a planning target as current behavior.
- Confirm SVG markup is well formed, element IDs are unique, the Markdown link (if present) resolves, and all interactive controls target existing elements.
- Check that each decision has labeled outcomes, parallel paths visibly split and rejoin, and skipped or incomplete work cannot be mistaken for success.
- Check that the file has no unnecessary external assets or network requests. If Node.js is available, run `node --check` against each inline script; otherwise review the script directly.
- Perform structural checks on the saved HTML and inspect a rendered preview only when a local renderer is available and the user has not asked to avoid computer or browser control. If no preview was rendered, say so; do not claim visual verification.
- Update the requested HTML in place unless the user asks for another copy or format. Do not create PNG, PDF, or editable diagram-source files unless requested.
