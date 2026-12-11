;; Verify loading Hetionet KB (§10.1) + mined §10.1 rules into PeTTa spaces
;; and inspect concrete Shape-A and Shape-C rules stored in &rules.

!(bind! &hetionet (new-space))
!(bind! &rules (new-space))

!(import! &hetionet ../data/hetionet/processed/clinical_bridge_semchem)
!(import! &rules ../data/hetionet/rules/hetionet_pln_minext5_L2_semchem_rules)

!(let* (($ra (collapse (match &rules (rule-shape $r shape-a) $r)))
        ($rc (collapse (match &rules (rule-shape $r shape-c) $r))))
   (println! (LOADED_RULE_COUNTS (shape-a (size-atom $ra)) (shape-c (size-atom $rc)))))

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

;; Inspect Shape-A rules concluding Treats(?x, migraine)
!(println! (SHAPE_A_MIGRAINE_TREATS_RULES
   (collapse
      (match &rules
         (, (rule-shape $r shape-a)
            (rule-lhs $r $lhs)
            (rule-rhs $r (sem-edge G_hetionet ?e2 Treats ?x N_Disease_DOID_6364))
            (rule-tv $r intensional-implication $si $ci))
         ($r $lhs $si $ci)))))
