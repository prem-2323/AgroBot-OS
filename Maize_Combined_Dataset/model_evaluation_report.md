# Maize Combined Dataset — Model Benchmark Score (MobileNetV2)

- **GPU Used:** NVIDIA GeForce RTX 3050 Laptop GPU
- **Training Time:** 441.55 seconds
- **Test Loss:** 0.2129
- **Test Accuracy:** 93.03%
- **Test Macro F1:** 92.45%
- **Test Weighted F1:** 93.17%

## Classification Report (Held-Out Test Set, N=732)
```
                    precision    recall  f1-score   support

       Common_Rust     0.9945    0.9239    0.9579       197
     Fall_Armyworm     1.0000    0.8667    0.9286        15
       Grasshopper     0.8824    1.0000    0.9375        15
           Healthy     0.9947    0.9894    0.9920       189
       Leaf_Beetle     1.0000    0.9333    0.9655        15
       Leaf_Blight     0.9061    0.8817    0.8937       186
         Leaf_Spot     0.7778    0.9100    0.8387       100
Maize_Streak_Virus     0.7895    1.0000    0.8824        15

          accuracy                         0.9303       732
         macro avg     0.9181    0.9381    0.9245       732
      weighted avg     0.9362    0.9303    0.9317       732

```
