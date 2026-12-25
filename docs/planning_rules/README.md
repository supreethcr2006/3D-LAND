# Planning-rule verification status

The rule sets in `backend/planning_rules/registry.json` are placeholders for
jurisdiction-specific configuration. They are currently marked
`unverified_pending_source`, have no official source or rule version, and
contain no numerical rules. The backend does not apply them as mandatory
government requirements.

The linked Copilot reference PDF is a research aid, not an issuing authority's
publication and not sufficient evidence to mark a rule set verified.
`structural` checks and user-supplied planning constraints are engineering
checks; they are not legal requirements.

Before enabling any jurisdiction-specific rule, record and manually verify:

- The issuing government authority and official source URL.
- The exact regulation, section, and page containing each requirement.
- Jurisdiction, land-use applicability, and any relevant parcel conditions.
- Effective date, units, threshold, and the date the source was checked.
- A test for the verified threshold and scope behavior.

Until that review is complete, validation results with these rule sets must be
treated as unknown. They do not constitute planning approval, legal advice, or
a finding of regulatory compliance. Confirm requirements with the responsible
planning authority.