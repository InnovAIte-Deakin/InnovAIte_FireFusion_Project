# Misinformation Detection: Checkpoint Evaluation and Dataset Quality

## Research task

**[Misinformation] – Research: Evaluate DeBERTa Checkpoints and Define Dataset Quality Criteria**

## Purpose

This research defines a consistent way to evaluate the misinformation model checkpoints and assess whether candidate datasets are suitable for training and testing the FireFusion models.

The comparison covers:

- **Single-task DeBERTa:** one misinformation classification output.
- **Multi-task DeBERTa:** a shared DeBERTa encoder with separate outputs, such as misinformation, urgency, and humanitarian relevance.

The recommended metrics apply to the classification task and its label distribution, not to the DeBERTa architecture itself. Each output of a multi-task model must be evaluated separately.

## Research questions

1. Which metrics provide a fair assessment of misinformation detection, particularly if the classes are imbalanced?
2. How should checkpoints be selected without using the test set for model tuning?
3. What data quality and split criteria make a dataset suitable for both single-task and multi-task training?
4. How should the team handle claims that are mixed, unverified, ambiguous, or missing a task label?

## Recommended evaluation metrics

| Evaluation need | Recommended metric | Use |
|---|---|---|
| Main checkpoint-selection metric for a fixed-label classification task | **Macro-F1** | Gives each class equal weight, so performance on a smaller class is not hidden by the majority class. |
| Ranking misinformation examples when the positive class is uncommon | **Average Precision (AP)** | Calculated using `sklearn.metrics.average_precision_score` with the misinformation-class probability scores before thresholding. Precision–recall analysis is particularly informative for imbalanced binary classification [2, 4]. |
| Understanding operational errors | **Precision and recall for the misinformation class** | Precision reflects how often misinformation alerts are correct; recall reflects how much labelled misinformation is found. |
| Additional context | **Accuracy, ROC-AUC, per-class F1, and confusion matrix** | Report as supporting results. Accuracy should not be the only headline metric, especially when class counts differ. |

### Average Precision calculation

Average Precision (AP) will be calculated using `sklearn.metrics.average_precision_score`, with misinformation treated as the positive class. Use the predicted misinformation-class probability before applying any classification threshold, rather than the predicted label or the confidence of the winning class.

```python
from sklearn.metrics import average_precision_score

ap = average_precision_score(y_true, y_score)
```

- `y_true` contains valid ground-truth labels mapped to a common evaluation encoding: misinformation = 1, non-misinformation = 0.
- `y_score` contains the corresponding pre-threshold misinformation-class probabilities.
- Verify each checkpoint's label mapping before extracting scores. For example, a checkpoint using FALSE for misinformation must use the FALSE probability, regardless of its native numeric ID.

Average Precision and trapezoidal PR-AUC use different calculations and may produce different values for the same predictions. Use AP consistently for both checkpoints [4].

### Multi-task reporting

Report metrics **separately for each output/head**. For example:

- **Misinformation:** Macro-F1, Average Precision (AP), positive-class precision and recall, and confusion matrix.
- **Urgency:** Macro-F1, per-class precision/recall/F1, class support, and confusion matrix.
- **Humanitarian relevance:** Macro-F1, per-class precision/recall/F1, class support, and confusion matrix.

Do not rely on one combined accuracy value. A combined summary can be added, but it should not replace per-task results. Each task must be evaluated independently using only records with valid ground-truth labels for that specific task. Exclude missing, invalid, ambiguous (under the agreed label definitions), or unmapped labels from that task without affecting eligibility for other tasks.

For each supported task, report:

- Total number of records in the evaluation split.
- Number of eligible records with valid ground-truth labels.
- Number of excluded records and reasons for exclusion.
- Class distribution and support among eligible records.

Mark unsupported task heads as not applicable rather than assigning them a score.

Both checkpoints must be evaluated on exactly the same eligible misinformation records, with identical record IDs, harmonised ground-truth labels, label meanings, and preprocessing for the shared misinformation task. Determine eligibility before evaluating either checkpoint. Do not exclude records based on model predictions or checkpoint-specific performance. Report inference failures explicitly; do not silently remove records or present scores on different subsets as directly comparable.

## Checkpoint evaluation protocol

1. Freeze the label definitions, label-to-ID mapping, preprocessing, and evaluation split before comparing checkpoints.
2. Use the **training set** to fit model weights and the **validation set** to select the checkpoint and tune any decision threshold.
3. Select the checkpoint using the agreed primary metric (recommended: Macro-F1; also track Average Precision (AP) for misinformation using pre-threshold misinformation-class probabilities).
4. Evaluate the selected checkpoint once on a held-out **test set**. Do not use test results to choose a checkpoint or tune its threshold.
5. Determine eligibility independently for each task using valid ground-truth labels. Use exactly the same eligible held-out misinformation records, record IDs, harmonised ground-truth labels, preprocessing, and evaluation code for both checkpoints.
6. Record each supported task's total record count, eligible record count, excluded record count, reasons for exclusion, class support, and confusion matrix. Manually inspect representative correct and incorrect predictions.
7. If the test set is small, report uncertainty (for example, bootstrap confidence intervals) and avoid presenting small score differences as conclusive.

## Dataset quality criteria

A dataset is a stronger candidate when it meets the following criteria:

### 1. Clear and compatible labels

- Define misinformation, urgency, and humanitarian relevance independently; one label must not be inferred from another.
- Document the meaning of every label and its numeric ID. Keep the mapping consistent across files, training code, API, and evaluation.
- Preserve the distinction between false, true, mixed, and unknown/unverified where the source dataset supports it.
- If the model only supports two veracity classes, do not silently force ambiguous or unverified records into TRUE or FALSE. Exclude them from that binary task or agree on a schema change before including them.
- Record missing labels per task. A record may be usable for one task and lack a label for another.

### 2. Verifiability and evidence

- Prefer records with a traceable claim, fact-check or authoritative evidence, source, and relevant date/context.
- Check whether the text contains enough information to determine its veracity. A short, ambiguous post may require a linked article, image, location, or time context.
- Do not treat a publisher or keyword alone as proof that an item is true or false.

### 3. Relevance and coverage

- Match the FireFusion use case: include bushfire, disaster, or emergency-related content where available.
- Record source/platform, time period, geography, language, and event/domain.
- Check coverage across sources and events, not just total row count.
- Ensure each class has enough examples for training and meaningful evaluation, and report the support for every class and task.

### 4. Annotation quality

- Provide written labelling instructions and examples for difficult cases.
- Keep source labels and any FireFusion relabelling traceable.
- Use independent review on a sample of records, resolve disagreements, and report an inter-annotator agreement measure when multiple annotators are available.
- Keep evidence and annotation rationale where possible, especially for ambiguous or disputed claims.

### 5. Leakage and split quality

- Remove exact and near-duplicate records, and keep versions of the same claim/event together in one split.
- Check whether keywords, publisher names, IDs, or dates alone predict the label. Misinformation benchmarks have been found to contain keyword shortcuts, temporal leakage, and claims that are difficult or impossible to verify [1].
- Use a random split as a baseline, but also consider a held-out event, source, or later time period to test generalisation to unseen conditions.
- Fit all preprocessing that learns from data using training data only.

### 6. Provenance and reproducibility

For every dataset, document its name/version, URL or origin, licence/usage terms, collection date, language, fields, label definitions, task-label mapping, filtering, duplicate handling, and split method. Keep a data card or equivalent record so future model results can be reproduced.


## References

1. Thibault, C., Peloquin-Skulski, G., Tian, J.-J., Laflamme, F., Guan, Y., Rabbany, R., Godbout, J.-F., & Pelrine, K. (2025). **A Guide to Misinformation Detection Data and Evaluation.** *Proceedings of the ACM SIGKDD Conference on Knowledge Discovery and Data Mining (KDD ’25).* https://doi.org/10.1145/3711896.3737437. Preprint: https://arxiv.org/abs/2411.05060
2. Saito, T., & Rehmsmeier, M. (2015). **The Precision-Recall Plot Is More Informative than the ROC Plot When Evaluating Binary Classifiers on Imbalanced Datasets.** *PLOS ONE, 10*(3), e0118432. https://doi.org/10.1371/journal.pone.0118432
3. Davis, J., & Goadrich, M. (2006). **The Relationship Between Precision-Recall and ROC Curves.** In *Proceedings of the 23rd International Conference on Machine Learning (ICML ’06)* (pp. 233–240). https://doi.org/10.1145/1143844.1143874
4. Scikit-learn Developers. **average_precision_score — Scikit-learn API Reference.** https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html
