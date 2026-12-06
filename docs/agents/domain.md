# Domain docs

How the engineering skills should read this repo's domain documentation.

## Before exploring, read these

- `docs/GLOSSARY.md`: project terms.
- `docs/adr/`: read the ADRs that touch the area you are about to work in.

If a file does not exist yet, carry on without flagging it. `domain-modeling` (via `grill-with-docs`) creates them when a term or decision is settled.

## Layout

Single context:

```
docs/
├── GLOSSARY.md
└── adr/
    ├── 0001-<slug>.md
    └── 0002-<slug>.md
```

## Use the glossary's words

When naming a domain concept (task title, test name, hypothesis, PR body), use the term from `docs/GLOSSARY.md`. Don't drift to synonyms it lists under _Avoid_.

## Flag ADR conflicts

If your output contradicts an ADR, say so explicitly instead of silently overriding it:

> _Contradicts ADR-0003 (cleaning-plan schema), but worth reopening because…_
