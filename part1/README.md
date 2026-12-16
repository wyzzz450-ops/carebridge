# Part I — conceptual model

`part1_conceptual_model.json` records the Part I entities, attributes and relationships as data.
`python3 generate_baseline.py part1_conceptual_model.json > ../part2/01_baseline_generated.sql`
applies the standard mapping rules (entity -> table, M:N -> link table, ...) and writes the baseline schema used in Part II.
