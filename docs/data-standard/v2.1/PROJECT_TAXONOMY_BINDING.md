# Project taxonomy binding for this data export

Bank structure: `tef.bank.v2.0.0`. Companion catalog: `tef.canada.catalog.v2.0.0`.

This catalog replaces the earlier temporary uppercase educational skill dictionary with
the exact assessable leaves of the project's **TEF Canonical Taxonomy V1**. It is a new
catalog major version because existing skill codes were replaced. The bank's structural
fields remain unchanged. The companion JSON Schema binds that structure to this catalog
using a distinct schema `$id`; the earlier bank/catalog export remains preserved separately.
This binding takes precedence over the base specification's original catalog-version
constant and starter skill dictionary. Examination profiles, response types and format
codes from the base standard are unchanged.

Authoritative local source:
`apps/api/app/modules/admin/seed/taxonomy_v1.yaml`.

Taxonomy version ID: `00000000-0000-4000-a000-000000000001`.
Taxonomy code: `v1`. Name: `TEF Canonical Taxonomy V1`.

`taxonomy.snapshot.json` preserves the version, all 57 hierarchy nodes (43 assessable),
canonical task/skill associations and the original YAML checksum. `taxonomy_v1.yaml` is
the exact source snapshot. Labels, descriptions, dimensions and parent codes in the catalog
come from that source. Neither the older reading-specific prefixed taxonomy nor the
provisional broad tags from the first conversion are used as current assignments.

The portable `metadata.skill_tags` array remains the authoritative list of question tags:
`code` and `role`. Each question has one source-derived primary leaf. Supplementary
`metadata.additional_metadata` contains:

* `taxonomy_binding`: taxonomy identity/version and source checksum.
* `skill_weights`: weights keyed by the codes actually attached in `skill_tags`.
* `skill_annotation`: assignment basis, rationale, compatible canonical task codes and
  pending semantic-review status.

The catalog supplies skill dimension, domain and hierarchy; no database skill UUIDs were
invented. Weight 1.0 routes evidence to the sole attached skill. It is not an empirically
calibrated measurement. The API's per-dimension primary/weight constraints are satisfied;
the portable format's one-primary-per-question rule is also retained. No speculative
secondary skill has been added merely because reading a passage involves general language
knowledge.

The format family's `CE_ADMIN_PRO` maps to the two canonical activity codes
`administrative_document` and `professional_document` for skill compatibility. Other
families map explicitly to their corresponding canonical activity. These associations
do not rewrite the examination's input interaction: document/graph choice items remain
SINGLE_CHOICE regardless of older task-default response labels in the taxonomy source.

All 213 source-provided skill codes resolve exactly to assessable leaves. The first
restaurant question supplied skill wording without a code; its cancellation condition
is attached to `identify_specific_detail`. Exact code resolution does not establish that
the original source's semantic classification is correct; editorial review remains pending.

Question snapshots and their referencing group snapshots have revision 2. Source material
snapshots stay at revision 1. The previous revision-1 data export is retained under
`previous/`. Future imports must explicitly support this catalog version; nothing in this
package modifies the running API, its taxonomy seed, or its database.
