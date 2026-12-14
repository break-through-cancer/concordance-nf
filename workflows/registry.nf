/*
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    REGISTRY - merge sketches from identity QC runs into one registry
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
*/

include { MERGE_SKETCHES } from '../modules/local/merge_sketches/main'

workflow REGISTRY {

    main:

    if ( !params.sketch_dirs ) {
        error "--sketch_dirs is required: a comma-separated list of identity QC result directories."
    }
    if ( !(params.on_conflict in ['error', 'replace']) ) {
        error "--on_conflict must be 'error' or 'replace', not '${params.on_conflict}'."
    }

    def dirs = params.sketch_dirs.toString().tokenize(',')
        .collect { dir -> dir.trim().replaceFirst(/\/+$/, '') }
        .findAll { dir -> dir }

    ch_fresh = Channel.fromList( dirs )
        .map { dir ->
            def found = files("${dir}/**.somalier")
            if ( !found ) error "No *.somalier sketches found under ${dir}"
            found
        }
        .flatMap { found -> found }
        .collect()

    ch_prior = params.previous_registry
        ? Channel.fromPath("${params.previous_registry.toString().replaceFirst(/\/+$/, '')}/**.somalier", checkIfExists: true).collect()
        : Channel.value( [] )

    // the subject of each sample lives beside the sketches: each identity QC
    // result holds concordance/concordance.samples.tsv, and a registry holds
    // registry_manifest.tsv. Both are optional; a sketch with no subject on
    // record is kept with a blank one.
    ch_fresh_meta = Channel.fromList( dirs )
        .flatMap { dir -> files("${dir}/**concordance.samples.tsv") }

    ch_prior_meta = params.previous_registry
        ? Channel.of( "${params.previous_registry.toString().replaceFirst(/\/+$/, '')}/registry_manifest.tsv" )
            .map { manifest -> file(manifest) }
            .filter { manifest -> manifest.exists() }
        : Channel.empty()

    ch_meta = ch_fresh_meta.mix( ch_prior_meta ).collect().ifEmpty( [] )

    MERGE_SKETCHES ( ch_prior, ch_fresh, ch_meta, file("${projectDir}/bin/merge_sketches.py", checkIfExists: true) )

    emit:
    registry = MERGE_SKETCHES.out.registry
}
