;; Verify loading Option-1 pilot-6d KB (§10.1) + 100% unfiltered mined §10.1 rules
;; into PeTTa spaces, and confirm Treats(?x, migraine) Shape-A rules are present
;; without any hidden --min-strength or --top-k-per-lhs cutoffs.

!(bind! &hetionet (new-space))
!(bind! &rules (new-space))

!(import! &hetionet ../data/hetionet/processed/pilot_6d_semchem)
!(import! &rules ../data/hetionet/rules/pilot_6d_pln_minext3_L2_semchem_rules)

!(let* (($nodes (collapse (match &hetionet (sem-node-kind $n $k) $n)))
        ($edges (collapse (match &hetionet (sem-edge G_hetionet $e $r $u $v) $e)))
        ($ra (collapse (match &rules (rule-shape $r shape-a) $r)))
        ($rc (collapse (match &rules (rule-shape $r shape-c) $r))))
   (println! (PILOT_6D_LOADED
                (nodes (size-atom $nodes))
                (edges (size-atom $edges))
                (shape-a (size-atom $ra))
                (shape-c (size-atom $rc)))))

;; Inspect all mined Shape-C rules whose RHS concludes Treats(?x, ?y)
!(println! (SHAPE_C_TREATS_RULES
   (collapse
      (match &rules
         (, (rule-shape $r shape-c)
            (rule-lhs $r $lhs)
            (rule-rhs $r (sem-edge G_hetionet ?e3 Treats ?x ?y))
            (rule-tv $r intensional-implication $si $ci)
            (rule-tv $r extensional-implication $se $ce))
         ($r $lhs $si $ci $se)))))

;; Count ALL Shape-A rules concluding Treats(?x, migraine) (DOID:6364)
!(let $mig (collapse
              (match &rules
                 (, (rule-shape $r shape-a)
                    (rule-rhs $r (sem-edge G_hetionet ?e2 Treats ?x N_Disease_DOID_6364)))
                 $r))
   (println! (SHAPE_A_MIGRAINE_TREATS_COUNT (size-atom $mig))))

;; Show pure-intensional (s_ext = 0.0, s_int > 0.11) Shape-A rules concluding Treats(?x, migraine)
!(println! (SHAPE_A_MIGRAINE_PURE_INTENSIONAL
   (collapse
      (match &rules
         (, (rule-shape $r shape-a)
            (rule-lhs $r $lhs)
            (rule-rhs $r (sem-edge G_hetionet ?e2 Treats ?x N_Disease_DOID_6364))
            (rule-tv $r intensional-implication $si $ci)
            (rule-tv $r extensional-implication 0.0 $ce))
         (if (> $si 0.11)
             ($r $lhs $si $ci)
             (empty))))))
