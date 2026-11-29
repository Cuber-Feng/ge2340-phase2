# GE 2340 Phase 2 Spam Classification Report

## 1. Data Collection and Methodology

The experiments use locally stored JSON Lines data files containing raw email text and binary labels. Label `1` represents spam and label `0` represents ham (normal email). The implementation loads `F:\ge2340\data\train.jsonl` and `F:\ge2340\data\test.jsonl`, and reads the `text` and `label` fields.

| Split | Number of messages | Ham | Spam |
|---|---:|---:|---:|
| Training | 31,716 | 15,553 | 16,163 |
| Test | 2,000 | 992 | 1,008 |

The class distribution is approximately balanced in both splits. No separate validation split or model-selection split was used for the reported test results. The test set was used for final evaluation, with hyperparameters selected from the observed grid-search runs.

Three approaches were compared:

1. **K-nearest neighbours (KNN)**: TF-IDF term vectors and cosine similarity.
2. **Support vector machine (SVM)**: 384-dimensional sentence embeddings and a linear SVM classifier.
3. **MLP neural network**: sentence embeddings passed through a fully connected network with ReLU activations and dropout.

The purpose of this comparison is to evaluate whether richer semantic embeddings improve binary spam classification and whether a nonlinear classifier provides a meaningful advantage over linear or instance-based methods.

## 2. Implementation Details

### 2.1 KNN

The KNN implementation in `method1knn.py` constructs a TF-IDF representation using the training messages. English stop words are removed and the vocabulary is limited to 5,000 features. The test text is transformed with the fitted TF-IDF vectorizer.

- Training representation: dense 31,716-by-5,000 Torch tensor.
- Test representation: TF-IDF vectors for the test messages.
- Distance measure: cosine similarity.
- Neighbour count: initially K = 5.
- Prediction rule: majority vote among the five most similar training messages.

The implementation loads the complete training set into a tensor knowledge base and evaluates the test samples in batches. The reported KNN run evaluated 5,000 test entries, but the available test split contains 2,000 messages.

### 2.2 Encoder and Linear SVM

The SVM implementation in `method2encoderonly.py` uses the `all-MiniLM-L6-v2` Sentence Transformer. Text is converted to normalized embeddings with 384 dimensions.

- Training/test embeddings are computed independently for the two supplied JSONL splits.
- `normalize_embeddings=True` normalizes each embedding to unit length.
- A `LinearSVC` classifier is fitted on the training embeddings.
- The test embeddings are passed to the fitted classifier.
- The implementation prints a classification report and saves the trained classifier as `spam_svm.joblib`.
- The random state of the SVM is set to 42.

This implementation uses a linear decision boundary in the learned semantic embedding space and is the main linear baseline.

### 2.3 MLP Neural Network

The MLP implementation in `method3.py` reuses the same `all-MiniLM-L6-v2` sentence embeddings. `DynamicMLP` builds a network containing an input linear layer, ReLU layers, dropout, and a final binary-logit output.

- Embedding dimension: 384.
- Hidden widths tested: 64, 128, 256, and 512 in the first run; 512, 1,024, and 2,048 in the second run.
- Hidden depth K: 2–5 in the first run and 4–6 in the second run.
- Dropout: 0.2.
- Optimizer: Adam.
- Learning rate: 0.001.
- Loss: binary cross-entropy with logits.
- Decision threshold: probability greater than 0.5 is classified as spam.

The full grid search shares the same extracted training and test embeddings. In the first run, 20 combinations were evaluated for 60 epochs. In the second run, nine combinations were evaluated for 100 epochs.

## 3. Results and Evaluation

### 3.1 KNN Results

For the main K = 5 KNN evaluation:

| Class | Precision | Recall | F1-score | Support |
|---|---:|---:|---:|---:|
| Ham | 0.98 | 0.97 | 0.97 | 992 |
| Spam | 0.97 | 0.98 | 0.97 | 1,008 |
| **Accuracy** |  |  | **0.9745** | 2,000 |
| Macro average | 0.97 | 0.97 | 0.97 | 2,000 |
| Weighted average | 0.97 | 0.97 | 0.97 | 2,000 |

The effect of the K value was also recorded separately:

| K | Test accuracy |
|---:|---:|
| 5 | 0.9669 |
| 6 | 0.9835 |
| 7 | 0.9752 |
| 8 | 0.9835 |
| 9 | 0.9835 |
| 10 | 0.9835 |
| 11 | 0.9669 |
| 12 | 0.9835 |
| 13 | 0.9752 |
| 14 | 0.9752 |
| 15 | 0.9669 |
| 16–20 | 0.9752 |
| 40 | 0.9587 |

The K-sweep shows that performance depends on the neighbour count, with K values from 6 to 10 often reaching 0.9835 in the recorded run. The separate K = 5 run reported 97.45% accuracy, so the result should be interpreted as evidence of generally strong performance rather than a fixed exact KNN benchmark.

### 3.2 SVM Results

The SVM baseline is implemented and trained with normalized `all-MiniLM-L6-v2` embeddings, and the script reports precision, recall, F1-score, and support on the test set. Because only the implementation was supplied and no numerical classification-report output was recorded, a measured SVM accuracy is not reported in this version of the table to avoid inventing results.

### 3.3 MLP Grid Search

The first 60-epoch run selected the following strongest configurations:

| K | Hidden width | Epochs | Test accuracy | Ham F1 | Spam F1 | Final loss |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 512 | 60 | 0.9815 | 0.981285 | 0.981710 | 0.037266 |
| 4 | 512 | 60 | 0.9845 | 0.984351 | 0.984646 | 0.021751 |
| 5 | 512 | 60 | 0.9845 | 0.984367 | 0.984631 | 0.014390 |

The best result in the first run was 98.45% accuracy, shared by two configurations:

- K = 4, hidden dimension = 512.
- K = 5, hidden dimension = 512.

The second 100-epoch run produced the best overall MLP result:

| K | Hidden width | Test accuracy | Ham F1 | Spam F1 | Macro F1 | Final loss |
|---:|---:|---:|---:|---:|---:|---:|
| 4 | 512 | 0.9865 | 0.986357 | 0.986640 | 0.986499 | 0.001805 |
| 6 | 2,048 | 0.9865 | 0.986384 | 0.986614 | 0.986499 | 0.000098 |

Both configurations reached 98.65% test accuracy. The K = 4, 512-wide configuration was the preferred stored configuration because it also produced a very low final training loss and the best overall spam F1 in this run.

For comparison, the available benchmark results are:

| Method | Reported test accuracy |
|---|---:|
| KNN, TF-IDF, K = 5 | 97.45% |
| SVM, Sentence Transformer embeddings | Not supplied |
| MLP, K = 4, hidden width = 512 | 98.65% |

## 4. Discussion

The MLP achieved the strongest recorded test accuracy, reaching 98.65%, compared with 97.45% for the primary KNN run. It also showed strong and balanced per-class F1 scores, indicating that it correctly identifies both ham and spam with little class imbalance. The KNN results remain competitive, but the main run and the K-sweep vary with implementation settings and dataset batching, so a larger or repeated evaluation is advisable before drawing a final KNN ranking.

The second MLP grid search suggests that additional training epochs and wider hidden layers can improve performance. However, the very small final losses, especially those below 0.0001, indicate that some configurations may be close to memorizing the training embeddings. The held-out test accuracy does not give a large margin over the 60-epoch configurations, so the improvement should not automatically be attributed solely to architecture depth or width. A separate validation set and repeated random seeds would help distinguish genuine generalization from run-specific behavior.

The SVM is likely to provide an informative and more computationally efficient comparison. Its linear boundary applied to normalized sentence embeddings can be both competitive and less prone to overfitting than a deep MLP. Reusing the same embeddings and test set would enable a direct comparison once the SVM's numerical results are included.

Overall, sentence embeddings outperform the TF-IDF KNN representation in the recorded MLP results, while the MLP grid search is more computationally expensive and harder to tune. Practical model selection should therefore consider not only accuracy but also training cost, inference cost, reproducibility, and model interpretability.

### 4.1 Limitations and Future Work

- The same test set was used to compare and tune several configurations; a separate held-out test set would provide a less optimistic estimate.
- No repeated seeds or confidence intervals are reported.
- The KNN implementation does not save the complete reported K-sweep in the same reproducible output file.
- The SVM numerical metrics should be inserted in the final report once available.
- Future work could add stratified cross-validation, confusion matrices, ROC-AUC, and error analysis of misclassified messages.
- Longer text, duplicate messages, malformed lines, and adversarial spam variants could be investigated separately.

