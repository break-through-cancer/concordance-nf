# Changelog

## Unreleased

- iGenomes support: `--genome GATK.GRCh38` supplies the reference FASTA, so
  `--fasta` is optional for it. `--igenomes_base` sets the root of the layout. An
  explicit `--fasta` still wins, and other genome keys still need one. Each
  iGenomes entry names its sites build, so the sites file follows from the genome
  and the URL is held once. Trailing slashes on `--igenomes_base` are ignored.
- The Cirro identity QC form chooses between iGenomes (GATK.GRCh38) and a custom
  genome dataset. `preprocess.py` translates the choice into the genome, fasta,
  and fai parameters.
- Cirro configuration in `.cirro/`: a Sample Identity QC process whose
  samplesheet is a structured input, and a Sketch Registry process that merges
  the sketches of identity QC runs into one registry dataset. Each ships with an
  offline preprocess test.
- `main_registry.nf` and `MERGE_SKETCHES` build a registry from result
  directories, optionally extending an earlier one. Identical sketches merge
  silently; a sample id with differing content stops the merge unless
  `--on_conflict replace` is given.
- The registry manifest records the subject of every sample, read from the
  `concordance.samples.tsv` of each identity QC result, so a match against
  history is a verdict. An identical or related registry sample under the same
  subject is `CONFIRMED_MATCH`; under a different subject it is
  `UNEXPECTED_DUPLICATE` (identical, FAIL) or `UNEXPECTED_RELATEDNESS` (WARN);
  a same-subject registry sample that disagrees is `SAMPLE_SWAP`. Plainly
  unrelated registry pairs stay out of the table. A registry with no subjects,
  built before this change, keeps the old `REGISTRY_MATCH` warning. Merging the
  same sketches again, with the old registry as `--previous_registry`, fills the
  subjects in. The same sample under two subjects stops the merge unless
  `--on_conflict replace` is given.
- Registry samples no longer count toward the run's pass, warn, and fail totals
  or the `--fail_on_discordance` exit code. They remain in the sample table.
- A registry sketch for a sample in the current run is skipped, so a registry
  built from earlier runs no longer aborts the pipeline on an input file name
  collision.
- Development moves to `btc-main`. `main` mirrors upstream, and CI runs on
  pushes to `btc-main`.
- Repository paths, badges, run commands and manifest `name` and `homePage` now
  point at `break-through-cancer/concordance-nf`. The manifest `author` still
  credits the upstream authors.
- Minimum Nextflow version raised to 26.10.5, the version the fork is tested on.
- `main.nf` no longer uses `return` in the workflow body, which the Nextflow
  26.x parser rejects.
- Boolean parameters given on the command line as `--flag=false` arrive as the
  string `"false"`, which is truthy. `run_contamination`, `run_ancestry`,
  `skip_multiqc`, `fail_on_discordance` and `publish_sketches` are now coerced
  explicitly, so `--run_contamination=false` skips contamination as intended.
- Sketch names for BAM and CRAM input are now set from the samplesheet `sample`
  column through `SOMALIER_SAMPLE_NAME`. Previously the name came from the read
  group `SM` tag, so a mismatch turned declared pairs into registry pairs and
  shared `SM` values collided. The patched process lives in
  `modules/local/somalier_extract`; the vendored nf-core module is unchanged.
- Sample ids are restricted to letters, digits, `.`, `_` and `-`.
- `BAM_CRAM_EXTRACT_SOMALIER` fails when a sketch name differs from the
  samplesheet `sample` value.
- Pairs in which neither sample is declared in the samplesheet are skipped, so
  duplicates already archived in the registry no longer warn on every run. The
  count is reported as `n_pairs_registry_only_skipped` in the summary JSON.

## 0.1.0 - 2026-09-29

Initial release.

- somalier-based SNP concordance / sample-identity QC for BAM, CRAM, VCF, BCF
  and GVCF input.
- Samplesheet carries the expected identity structure (`subject`, `family`), so
  the report produces verdicts rather than raw relatedness numbers.
- `BAM_CRAM_EXTRACT_SOMALIER`: the alignment-input subworkflow nf-core does not
  ship, including on-the-fly indexing.
- Persistent sketch registry via `--registry`, so new samples are compared
  against project history rather than only their own batch.
- Pinned to somalier 0.3.5 rather than the 0.2.19 the nf-core modules carry.
  0.3.x brings CHARR contamination, the pairwise `contamination` subcommand, a
  long-read allele-counting fix (0.3.4) and a hom-ref/hom-alt counting fix
  (0.3.5), and renames `homozygous_concordance` to `concordance`.
- `SOMALIER_CONTAMINATION` local module: no nf-core module exists for the
  subcommand.
- Self-contained HTML report, per-pair and per-sample TSVs, machine-readable
  JSON summary, and MultiQC custom-content sections.
