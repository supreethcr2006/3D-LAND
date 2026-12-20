# LandGen layout recommendation

## Architecture

The backend generates normal and 90-degree-rotated layout candidates. Before
ranking, it independently validates each candidate's plot geometry and applies
any verified, in-scope government rules through the backend planning-rule
engine. Invalid candidates are excluded from recommendation. The ranker cannot
waive geometric or mandatory planning constraints.

The current recommender is a deterministic, interpretable multi-objective
utility ranker, not a trained ML model. It calculates bounded 0-to-1 scores for
each candidate and combines them with these explicit weights:

| Candidate feature | Weight | Interpretation |
| --- | ---: | --- |
| Plot utilization | 0.20 | Plot area divided by available plot area. |
| Road-area efficiency | 0.10 | Plot area divided by plot plus road area. |
| Open-space fit | 0.10 | Closeness of achieved to requested open-space percentage. |
| Requested plot-count achievement | 0.15 | Requested maximum count achieved, or neutral when no count is requested. |
| Plot-dimension suitability | 0.15 | Match between actual and requested dimensions, allowing rotation. |
| Boundary fit | 0.15 | Share of unoccupied area in its largest connected component. |
| Layout compactness | 0.15 | Occupied plot area relative to its convex hull. |

These are product preference heuristics, not legal standards. The previous
lexicographic rule-based candidate ranking is retained as a tie-breaker and
evaluation comparator. `ml_recommendation` remains in the backend response for
compatibility; `model_status` is `utility_ranker`, `training_status` is
`not_trained_no_reviewed_labels`, and `rotated_probability` is `null` because
the current ranker does not produce probabilities.

## Existing model and labels

The legacy model in `models/layout_orientation_model.json` is a NumPy logistic
regression classifier trained to predict normal versus rotated orientation.
Its eight inputs are land area, land width and length, requested plot width and
length, road width, setback distance, and requested open-space percentage.

The 5,000-row `datasets/layout_orientation_training_data.csv` was generated
synthetically. Each label is calculated from normal and rotated plot counts
using the same deterministic geometry formula implemented by the legacy
baseline. Thus the labels describe the baseline's choice, not independently
reviewed layout quality or user preference. The baseline's 100% label agreement
is true by construction; the logistic model's historical 65% holdout accuracy
is lower because its linear decision boundary cannot reliably represent the
discrete floor-division/count comparisons. The features do not directly include
the label, but reproducing this target is not a useful supervised-learning
objective.

The legacy model file and dataset are retained for comparison, but are not
loaded by current recommendation inference.

## Training readiness

No reliable, planner-reviewed preference labels are currently available.
Therefore supervised training is intentionally withheld; running the
readiness check does not overwrite the legacy model or synthetic dataset:

```sh
python ml/training/train_layout_model.py
```

Before fitting a learned ranking model, collect reviewed pairwise or graded
candidate preferences with parcel context, user requirements, and verified
applicable constraints. Keep parcels or jurisdictions separated between
training and evaluation to prevent related candidate layouts from leaking
across splits.

## Evaluation

Run the independent synthetic candidate-pair comparison:

```sh
python ml/evaluation/evaluate_model.py
```

It generates a fixed-seed scenario set separate from the training CSV and
reports legacy-baseline agreement, mean utility for the ranker's selections
and baseline selections, their mean utility difference, skipped pairs, and
invalid-candidate selections. It reports no accuracy because there are no
independently established preference labels. These metrics measure behavior
under the ranker's own specified synthetic features; they do not prove
real-world preference quality or government compliance.

Run focused tests with:

```sh
python -m pytest -q ml/tests
```

The synthetic comparison is a regression/sanity check, not an external
benchmark. A zero invalid-candidate selection count verifies the hard
validation gate in the evaluation scenarios. Real-world evaluation remains
blocked on independent expert/user judgments.

## Limitations

- The current scoring weights are explicit heuristics and require product and
  planner review; no learning is performed.
- Rectangular-grid alternatives are limited to normal and 90-degree rotations.
- The candidate geometry and planning-rule validators remain authoritative.
- An unverified or inapplicable government rule set remains unknown; the
  ranker never treats it as compliant.
- Synthetic data and scores do not establish legal compliance, approval, or
  production readiness.
