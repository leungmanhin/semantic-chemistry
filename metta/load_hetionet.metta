;; Load Hetionet clinical-bridge (§10.1 atom schemas) into a dedicated PeTTa space
;; and run basic sanity queries verifying indexing, labels, TVs, and multi-hop joins.

!(bind! &hetionet (new-space))
!(import! &hetionet ../data/hetionet/processed/clinical_bridge_semchem)

;; 1. Verify graph metadata
!(println! (GRAPH_HEADER
   (collapse (match &hetionet (sem-graph $g) $g))
   (collapse (match &hetionet (sem-graph-kind $g $k) ($g $k)))))

;; 2. Verify counts on key node kinds and relations
!(let* (($diseases (collapse (match &hetionet (sem-node-kind $n Disease) $n)))
        ($compounds (collapse (match &hetionet (sem-node-kind $n Compound) $n)))
        ($genes (collapse (match &hetionet (sem-node-kind $n Gene) $n)))
        ($pathways (collapse (match &hetionet (sem-node-kind $n Pathway) $n)))
        ($treats (collapse (match &hetionet (sem-edge G_hetionet $e Treats $c $d) $e)))
        ($binds (collapse (match &hetionet (sem-edge G_hetionet $e CompoundBindsGene $c $g) $e))))
   (println! (COUNTS
      (diseases (size-atom $diseases))
      (compounds (size-atom $compounds))
      (bridge-genes (size-atom $genes))
      (pathways (size-atom $pathways))
      (treats-edges (size-atom $treats))
      (compound-binds-gene-edges (size-atom $binds)))))

;; 3. Inspect a concrete disease: migraine (N_Disease_DOID_6364) treatments + STVs
!(println! (MIGRAINE_TREATMENTS
   (collapse
      (match &hetionet
         (, (sem-edge G_hetionet $e Treats $c N_Disease_DOID_6364)
            (sem-edge-tv G_hetionet $e $tv_kind $s $c_val)
            (sem-node-label $c $cname))
         ($c $cname $tv_kind $s $c_val)))))

;; 4. Inspect a concrete cross-class mechanistic bridge:
;;    Propranolol (N_Compound_DB00571) <-> migraine (N_Disease_DOID_6364)
!(let $direct_shared_genes
      (collapse
         (match &hetionet
            (, (sem-edge G_hetionet $de1 CompoundBindsGene N_Compound_DB00571 $dg)
               (sem-edge G_hetionet $de2 DiseaseAssociatesGene N_Disease_DOID_6364 $dg)
               (sem-node-label $dg $dgname))
            ($dg $dgname)))
   (println! (PROPRANOLOL_MIGRAINE_DIRECT_GENES $direct_shared_genes)))

!(let* (($pathway_bridges
           (collapse
              (match &hetionet
                 (, (sem-edge G_hetionet $pe1 CompoundBindsGene N_Compound_DB00571 $pg1)
                    (sem-edge G_hetionet $pe2 GeneInPathway $pg1 $pw)
                    (sem-edge G_hetionet $pe3 GeneInPathway $pg2 $pw)
                    (sem-edge G_hetionet $pe4 DiseaseAssociatesGene N_Disease_DOID_6364 $pg2)
                    (sem-node-label $pg1 $pg1n)
                    (sem-node-label $pg2 $pg2n)
                    (sem-node-label $pw $pwn))
                 ($pg1n $pwn $pg2n))))
        ($unique_pathways
           (unique-atom
              (collapse
                 (match &hetionet
                    (, (sem-edge G_hetionet $ue1 CompoundBindsGene N_Compound_DB00571 $ug1)
                       (sem-edge G_hetionet $ue2 GeneInPathway $ug1 $upw)
                       (sem-edge G_hetionet $ue3 GeneInPathway $ug2 $upw)
                       (sem-edge G_hetionet $ue4 DiseaseAssociatesGene N_Disease_DOID_6364 $ug2)
                       (sem-node-label $upw $upwn))
                    $upwn)))))
   (println! (PROPRANOLOL_MIGRAINE_PATHWAY_BRIDGES
      (bridge-triples (size-atom $pathway_bridges))
      (unique-pathways (size-atom $unique_pathways))
      (first-bridge (car-atom $pathway_bridges))
      (pathways $unique_pathways))))
