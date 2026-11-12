# Expected changes: acme_model_v1.xlsx -> acme_model_v2.xlsx

Generated with seed 42 by `scripts/make_realistic_models.py`. Random but repeatable.

## Layout changes (the header mapper's job)

- Revenue: a new **Owner** column inserted after Segment (every column to its right shifts)
- Revenue: one more title line above the table (the header moves down one row)
- Revenue: header `Total FY25` retyped as `total fy25` (case only)
- Costs: header `Cost Centre` retyped as `cost centre` (case only)
- Summary: two extra title lines above the table (the header moves down two rows)
- Sheet **Headcount** renamed **Staff**
- Sheet **Scenarios** added

## Data changes

- Revenue: **Mcclain, Miller and Henderson** Q2 FY25 changed 36,000 -> 69,000
- Revenue: **Adams, Zuniga and Wong** Q2 FY25 changed 275,000 -> 236,000
- Revenue: **Abbott-Munoz** Q2 FY25 changed 170,000 -> 218,000
- Revenue: customer **Gardner, Robinson and Lawrence** removed (a whole row deleted)
- Revenue: new customer **Mitchell and Sons** added at the bottom
- Revenue: new customer **Wood-Hale** added at the bottom
- Costs: Marketing Q1 FY25 raised by 25,000
- Staff sheet: **John Jones** (E1004) left (row deleted)
- Staff sheet: **James Martin** salary 170,000 -> 175,000
- Staff sheet: **Jocelyn Wright** salary 70,000 -> 75,000
- Staff sheet: new hire **Oscar Williams** (E2001) added
- Assumptions: Revenue growth 5% -> 6%; new row 'Bad debt' added

Note: formulas were written by openpyxl, so the files carry no saved values. The tool says so in its warnings; totals are compared as formulas.
