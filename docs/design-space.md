# What can change in an A:B::C:D task?

**Core test.** Keep the hidden receiver population fixed. Change one property of the evidence. Measure whether a model's generated distribution improves, stays stable or deteriorates.

A domain has a species, donor, tissue or region, measurement modality, platform and biological context. A and C share the giver domain. B and the hidden reference share the receiver domain. A and B contain the same three anchor identities. C and D share a fourth identity. A domain shift can affect one coordinate or several. Record which coordinates actually differ, including unwanted differences between studies.

## Variables worth varying

| Variable | Controlled comparison | What to measure |
|---|---|---|
| Direction | Chimpanzee → human and human → chimpanzee, same types and output budget | Asymmetry after normalizing for each receiver's measurement noise |
| Giver distance | Switch among chimpanzee, gorilla, rhesus macaque and marmoset with the same human B and D | Which source best predicts each target? Does that depend on the tissue or cell family? |
| Receiver identity | Two donors of one species. Keep A and C fixed and exchange B | Does each prediction match its own donor better than the other donor? |
| Giver replication | One donor versus a balanced mix of three donors at fixed total cell count | Whether wider source coverage helps generalization |
| Anchor proximity | Three close relatives of the target, three distant types, or one close plus two distant | How much transfer is possible without near-neighbor anchors? |
| Anchor diversity | Hold mean distance to the target fixed and change distance among the anchors | Does breadth help more than three redundant examples? |
| Anchor number | One, two, three or six types with 32 total cells. Separately fix cells per type | Separate diversity from the number of observations |
| Anchor balance | 11/11/10 versus 24/4/4, rotating the dominant anchor | Whether one common population overwhelms the others |
| Correspondence | Correct pairings, unordered unpaired sets, or a controlled permutation of the A–B correspondence | Whether the model uses the mapping or just the marginal distributions |
| Target granularity | Broad class versus a finer consensus subtype | Whether a model recovers differences within an apparently correct cell class |
| Target heterogeneity | Stable versus heterogeneous populations chosen from development data | Whether variance or rare modes collapse even when the mean looks good |
| Tissue | Same cell label across organs in one donor versus a second donor, holding assay fixed | Tissue-specific effects versus donor effects |
| Modality | RNA → protein, protein → RNA, RNA → accessibility and reverse, in paired data | Direction-specific information loss |
| Technology | Same modality across platforms or labs | Generalization to a measurement process. Check that site and species are separable |
| Information budget | Give 1, 4, 8, 16 or 32 C cells and hold A and B fixed | Sample efficiency and the point at which more examples stop helping |
| Feature visibility | Named features versus consistent anonymous feature IDs. Randomize column order jointly | How much performance depends on biological naming or canonical ordering |
| Metadata visibility | Reveal or mask species, tissue and cell labels in stages | Value of supplied context and susceptibility to memorization |
| Distractors | Add unrelated groups without changing useful examples. Separately replace relevant cells at fixed total budget | Distraction versus loss of relevant evidence |
| Shift composition | Species only, modality only, then both with the same receiver and comparable data | Whether two familiar shifts become disproportionately difficult together |

**Admission rules.** Treat these as experiments to screen. The [cross-species](../cross_species/README.md) and [modality](../cross_modality/README.md) audits cover the standard quotas. Recheck eligibility after each new stratum, condition or quota. Every type, including distractors when used, needs three distinct donors in each tested domain. For a matched comparison require the same eligible donor cohort across conditions. If a site or age band defines a domain it must qualify separately. Count an individual once across libraries, sites and visits. Exclude unresolvable pools.

## Three experiments to prioritize

### 1. Does distant context help?

Use the [33-type primate panel](../cross_species/five_primate_core.csv). Pick targets and define near and far anchors from a fixed, independently curated cell hierarchy. Exclude duplicate aliases and ancestor–descendant overlap. Build paired tasks with the same C, receiver, real D and sample sizes. Replace the anchors systematically. Pair B and C alone against A+B+C to test the incremental value of the giver anchors. A related prompt-based cell generation setup appears in [Stack](https://pmc.ncbi.nlm.nih.gov/articles/PMC12803207/).

### 2. Can the model recognize an individual through unrelated cells?

For each receiver pair i and j, fix giver A and C. Generate with B from i, then with B from j. Evaluate both outputs against both hidden groups. Report the mean of the two mismatched distances minus the mean of the two matched distances. Positive differences favor donor matching. Match site and depth where possible, and use the same number of anchor cells. A technical batch signature can masquerade as personalization.

### 3. Can a model compose two shifts?

Use the [motor cortex multiome study](https://www.nature.com/articles/s41586-023-06819-6) after verifying RNA and accessibility pairing and feature compatibility. For a fixed human RNA output, compare human RNA input, macaque RNA input, human accessibility input and macaque accessibility input. Use independent source and receiver cells. If the same source donor cannot be used across the relevant arms or the study cannot supply sufficient donors after splitting, withhold that comparison. A three-donor inventory alone does not guarantee a three-donor test partition.

## Evaluation safeguards

- Split by biological donor before sampling. Keep a test donor's target out of other accessible prompts, retrieval and preprocessing. An anchor in one episode can be the hidden target in another. Use isolated episodes without cross-episode memory.
- Freeze feature and ortholog mapping independently of test outcomes. Use measured values for scoring. Avoid integrated embeddings trained on hidden cells as the only judge. Review disputed cell-type correspondences manually.
- Start with simple baselines. Compare copying C in aligned features, a mean shift estimated from A and B, a training-only receiver reference, and a donor swap. Keep all feature and compute budgets comparable.
- Report a distributional distance, agreement of average profiles, within-population variation, and donor match separately. Normalize within each modality against repeated equal-sized real-versus-real draws. Eight cells are a stress test for scoring. Prefer at least 64 real cells where supported and show sensitivity to the reference size.
- Report unique donors, target groups, templates and repeated draws separately. Weight donors and target groups explicitly. Where donors are few, show individual results and avoid broad statistical claims.

## Other sources to screen

The [17-species retina study](https://www.nature.com/articles/s41586-023-06638-9) offers greater evolutionary range. Audit donor support, retinal region, enrichment and whole-cell versus nucleus measurements. The [Human Lung Cell Atlas](https://data.humancellatlas.org/hca-bio-networks/lung/atlases/lung-v1-0) can expand the human receiver pool after deduplication. The [developmental multiome atlas](https://www.nature.com/articles/s41586-026-10326-9) is a candidate for stage-specific shifts. None of these is admitted in the current inventory.

The [four-species lung study](https://pmc.ncbi.nlm.nih.gov/articles/PMC6892628/) has only two donors per animal species. The [pig islet study](https://pmc.ncbi.nlm.nih.gov/articles/PMC9526148/) includes one pig and pooled mouse material. Exclude those animal arms under the current rule regardless of the total cell count.
