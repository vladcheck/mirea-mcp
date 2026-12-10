# Only the current semester

The surfaces that reach the SDO operate on the active semester: courses, works, materials and submissions are all addressed within the semester that is current at request time. Parameters for choosing a semester are not provided, and access to past semesters is out of the product. This is a deliberate narrowing of scope; revisiting it is a separate decision through a reopened ADR.

## Considered Options
- Semester-aware parameters on every tool — rejected: doubles the surface for data the product does not serve, and past periods remain outside the owner's decision anyway (a one-way door).
- Leave the surface silent about semesters — accepted: queries for past semesters are treated as out of the product and closed as wontfix.

## Consequences
- Requests for past semesters are considered outside the product (wontfix).
- New tools are designed without semester parameters.

Status: accepted (2026-12-10)
