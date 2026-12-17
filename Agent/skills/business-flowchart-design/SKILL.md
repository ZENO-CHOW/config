---
name: business-flowchart-design
description: Create or reorganize layered business process flowcharts from workflow analyses, architecture documents, and current project behavior. Use when a user asks to draw, simplify, split, or maintain business flow diagrams; distinguish implemented paths from proposed designs.
---

# Business Flowchart Design

Turn business workflow material into diagrams that are easy to scan at each level and can be followed to relevant detail without loading every branch into one chart.

## Workflow

1. Read the requested workflow analysis and the existing diagrams. Identify the analysis's decomposition pattern, the paths/routes in scope, and which diagrams or documents the user wants changed.
2. Establish what the diagrams represent. For a current-state diagram, verify important stages and route status against the current code and configuration. For a target-state diagram, use the named plan as the target source. Keep implemented behavior and proposed behavior visibly distinct; do not imply a disabled or stubbed route is active.
3. Organize the material progressively:
   - **Overview:** show the end-to-end route and major handoffs. Keep it to a small set of stages; show parallel inputs or convergence only when supported.
   - **Stage view:** show each stage's responsibility, key inputs/outputs, and major dependencies. Split separate routes or responsibilities into separate charts when that makes their purpose clearer.
   - **Local view:** expand only the decisions, status outcomes, retries, fallbacks, or validation branches that need detail. Keep failure handling next to the stage it affects rather than crowding the overview.

   Use only the levels that add clarity; do not force three levels onto a small workflow.
4. Keep each chart focused on one question. Prefer about 4–8 meaningful nodes per chart; split a chart when its branches or labels become hard to scan. Use concise action labels, consistent terms, and a clear reading direction (top-to-bottom by default). Put implementation identifiers, field lists, budgets, and caveats in nearby prose or tables unless they are essential to follow the path.
5. When routes need separate documents, keep one route per document and retain an overview/index with clear links. Add local navigation from overview and stage charts to deeper sections; use stable anchors and avoid duplicating long detail in multiple files.
6. Explain non-obvious outcomes beside the diagrams, especially distinctions such as skipped versus passed, partial versus complete, or business uncertainty versus technical failure. Include only outcomes supported by the chosen source of truth.
7. Validate the documentation: check Mermaid code fences, local Markdown links, explicit anchors, and Mermaid click targets. Review the diagrams at each level for overloaded nodes, unexplained branches, broken links, or current/target-state ambiguity. Do not run application tests for documentation-only changes unless requested.

## Source and scope rules

- A supplied analysis can define the decomposition style without defining the current implementation. Use it as a structural reference and check project code/configuration when describing current behavior.
- Preserve the user's requested scope and existing useful detail. Reorganize or split before deleting material; remove detail only when it is duplicate, obsolete, or contradicted by the verified source.
- Keep each diagram's audience clear: project overview, route overview, stage responsibility, or local decision flow.
- If one source file currently combines several routes, split only as requested and update references to the new documents.
- Report the files changed and any material mismatch between the diagrammed design path and the current runtime.
