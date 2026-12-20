# Production source

The source of the unvalidated prototype ported under #180
([porting record](../docs/prototype/PORTING.md)): its core
`core/CORE_BACVA.bas`, its facade `modules/CVA_Functions.bas`, its Excel
adapter `workbook/M_Main.bas` with `workbook/ThisWorkbook.cls`, and the
macro-free source template `workbook/CVA_Template.xlsx`. No calculation in it
is numerically or regulatorily validated. Follow
[architecture](../docs/REPOSITORY_STRUCTURE.md) and
[decisions](../docs/DECISIONS.md) before adding or changing components.

Core calculations belong in core; supported facade declarations in modules;
host-independent models in classes; Excel adapters in workbook and forms.
`classes/` and `forms/` are reserved until their first real component. Do not
place tests, generated workbooks or reference derivations in the production
import set. This source is authoritative: the workbook is built from it with
`tools\Build-CVA.cmd`, and changes made in a workbook come back only through
export and review ([building and synchronising the workbook](../INSTALLATION.md#building-and-synchronising-the-workbook)).
Every component here must be listed in `tools/vba-projects.json`
(gate `prototype-layout`). Python is not the workbook's runtime.
