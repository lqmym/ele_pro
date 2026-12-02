# IROS LaTeX template package

Downloaded and checked on 2026-09-17.

## Which folder to use

Use `overleaf_ready/` for an IROS paper submitted through IEEE RAS PaperPlaza. It contains the current PaperPlaza LaTeX author kit:

- `root.tex`: clean PaperPlaza-compatible main document;
- Introduction, Related Work, Method, Experimental Setup, Results, Discussion,
  and Conclusion are written directly in `root.tex`, without section includes;
- `references.bib`: BibTeX records cited by the Related Work section;
- `official_root.tex`: untouched official example source;
- `ieeeconf.cls`: PaperPlaza conference class;
- `IEEEtran.bst`: IEEE bibliography style;
- `IEEEexample.bib`: bibliography example;
- `official_example.pdf`: PDF distributed with the official kit.

Upload the updated `IROS_PaperPlaza_Overleaf_M3.zip` with
**Overleaf → New Project → Upload Project**. The main document is `root.tex`
and the compiler should be pdfLaTeX. The original archive and old figures are
retained. The current lobby results use the 3.0226 m manufacturer-derived
source, with a fixed independent test set and frozen spacing-transfer tests;
see `overleaf_ready/README.md` for the exploratory-source qualification.

## Official sources

- IEEE RAS PaperPlaza LaTeX support: <https://ras.papercept.net/conferences/support/tex.php>
- PaperPlaza class archive: <https://ras.papercept.net/conferences/support/files/ieeeconf.zip>
- PaperPlaza bibliography archive: <https://ras.papercept.net/conferences/support/files/IEEEtranBST.zip>
- IEEE conference authoring guidance: <https://conferences.ieeeauthorcenter.ieee.org/write-your-paper/authoring-tools-and-templates/>

The untouched downloads and extracted contents are retained under `official_paperplaza/`.

## Important distinction

IROS submissions use IEEE's two-column appearance, but PaperPlaza provides `ieeeconf.cls` and its own required margins. Therefore `overleaf_ready/` uses:

```latex
\documentclass[letterpaper,10pt,conference]{ieeeconf}
\overrideIEEEmargins
```

The separately retained `generic_ieee_reference/` and `official_ieee/` folders contain the generic `IEEEtran` material for reference only. Do not replace the PaperPlaza class with the generic class without checking the target year's IROS instructions.

Conference-specific rules such as anonymity, page limits, supplementary video constraints, and camera-ready notices can change each year. Check the target IROS year's official author instructions immediately before submission.
