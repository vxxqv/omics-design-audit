params {
    model: Path
    contrasts: Path
    features: Path
}

process CHECK_CONTRASTS {
    input:
    path model, stageAs: 'design.csv'
    path contrasts, stageAs: 'contrasts.csv'
    path features, stageAs: 'features.tsv'

    output:
    tuple path('receipt.json'), path('audit.status')

    script:
    """
    status=0
    omics-design-audit audit --model '${model}' --contrasts '${contrasts}' \
        --feature-table '${features}' --output receipt.json || status=\$?
    case "\$status" in
        0|1) ;;
        *) exit "\$status" ;;
    esac
    test -s receipt.json
    omics-design-audit verify receipt.json --model '${model}' --contrasts '${contrasts}' \
        --feature-table '${features}'
    printf '%s\n' "\$status" > audit.status
    """
}

workflow {
    main:
    reports = CHECK_CONTRASTS(params.model, params.contrasts, params.features)

    publish:
    contrast_preflight = reports
}

output {
    contrast_preflight {
        path '.'
        mode 'copy'
    }
}
