Omics Design Audit for Galaxy
=============================

This wrapper checks contrast estimability from an exported design matrix.
It requires Galaxy 25.1 or newer and pins Omics Design Audit 0.1.0.

Select a CSV or tab-separated design matrix with ``sample_id`` first. The
contrast table starts with ``contrast`` and has the same coefficient names as
the design. Optionally add a feature table to check sample IDs from its header.
The tool returns a JSON receipt with the design rank and contrast certificates.

A blocked audit adds a job warning and keeps its JSON receipt available. An
invalid input or execution failure marks the job as failed.

Local validation
----------------

Run from the repository root with Planemo installed:

.. code-block:: sh

   planemo lint --fail_level warn integrations/galaxy/omics_design_audit.xml
   planemo shed_lint --fail_level warn integrations/galaxy
   staging="$(mktemp -d)"
   cp -R integrations/galaxy "$staging/omics_design_audit"
   planemo shed_build "$staging/omics_design_audit"

Run the full functional test in a Linux Galaxy environment after the exact
Bioconda dependency becomes available:

.. code-block:: sh

   planemo test --conda_dependency_resolution integrations/galaxy/omics_design_audit.xml

The fixtures come from the Omics Design Audit v0.1.0 release. They cover
a paired design with matching sample IDs, a confounded design, a sample-ID
mismatch, and an invalid pairing of design and contrast columns. The
confounded and sample-ID mismatch cases retain their receipts with a warning.
Standard ToolShed dependency resolution requires
``bioconda::omics-design-audit=0.1.0``. Track its publication in the
`Bioconda recipe pull request <https://github.com/bioconda/bioconda-recipes/pull/72425>`_.
