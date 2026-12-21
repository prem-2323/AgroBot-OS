# Maize Combined Dataset Summary Report

## 1. Overview
- **GPU Used:** NVIDIA GeForce RTX 3050 Laptop GPU (2D-DCT perceptual hashing & all-pairs Hamming distance matrix)
- **Processing Time:** 64.70 seconds
- **Raw Images Collected:** 4888
  - Kaggle (`smaranjitghose/corn-or-maize-leaf-disease-dataset`): 4188
  - Hugging Face (`yourspace/CCMTDataset/Maize`): 700
- **Corrupted Images Removed:** 4
- **Exact SHA256 Duplicates Removed:** 0
- **Exact Duplicates with Conflicting Labels Excluded:** 4
- **Final Clean Dataset Size:** 4880 images across 8 classes
- **Near-Duplicate Pairs Identified (pHash Hamming <= 6):** 18
- **Conflicting Label Entries Flagged for Manual Review:** 6 (see `conflicting_labels_review.csv`)

## 2. Split Summary (Stratified Group Split, Zero Leakage)
- **Train:** 3415 (69.98%)
- **Validation:** 733 (15.02%)
- **Test:** 732 (15.00%)
- **Group Leakage Check:** Passed (0 groups span multiple splits)

## 3. Class-Wise Statistics
| class_name         |   raw_count |   clean_count |   kaggle_count |   ccmt_count |   train_count |   val_count |   test_count |   train_pct |   val_pct |   test_pct |   avg_width |   avg_height |   total_size_mb |
|:-------------------|------------:|--------------:|---------------:|-------------:|--------------:|------------:|-------------:|------------:|----------:|-----------:|------------:|-------------:|----------------:|
| Common_Rust        |        1306 |          1306 |           1306 |            0 |           914 |         195 |          197 |       69.98 |     14.93 |      15.08 |       318.5 |        304.7 |           60.18 |
| Leaf_Blight        |        1246 |          1244 |           1144 |          100 |           871 |         187 |          186 |       70.02 |     15.03 |      14.95 |       346.5 |        340.4 |           76.52 |
| Leaf_Spot          |         674 |           672 |            572 |          100 |           470 |         102 |          100 |       69.94 |     15.18 |      14.88 |       318.1 |        303.6 |           26.88 |
| Maize_Streak_Virus |         100 |            98 |              0 |           98 |            68 |          15 |           15 |       69.39 |     15.31 |      15.31 |       400   |        400   |            5.73 |
| Fall_Armyworm      |         100 |           100 |              0 |          100 |            70 |          15 |           15 |       70    |     15    |      15    |       400   |        400   |            4.93 |
| Grasshopper        |         100 |           100 |              0 |          100 |            70 |          15 |           15 |       70    |     15    |      15    |       400   |        400   |            4.68 |
| Leaf_Beetle        |         100 |           100 |              0 |          100 |            70 |          15 |           15 |       70    |     15    |      15    |       400   |        400   |            3.27 |
| Healthy            |        1262 |          1260 |           1162 |           98 |           882 |         189 |          189 |       70    |     15    |      15    |       267.2 |        267.2 |           17.76 |

## 4. TensorFlow & Google Colab Compatibility
- Directory structure: `train/<class_name>/`, `val/<class_name>/`, `test/<class_name>/`
- Original image quality preserved (byte-for-byte copy, no re-compression).
- Augmentation is **not** pre-applied to disk; `colab_tensorflow_pipeline.py` applies `tf.keras.Sequential` augmentation **only** to `train_ds`.
