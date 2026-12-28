"""
TensorFlow & Google Colab Data Loader for Maize_Combined_Dataset.
Applies data augmentation ONLY to the training split; validation and test
splits remain unaugmented and preserve original image quality.
Model training is intentionally not executed here.
"""

from pathlib import Path
import tensorflow as tf



def load_maize_datasets(
    dataset_dir: str | Path = ".",
    image_size: tuple[int, int] = (224, 224),
    batch_size: int = 32,
    seed: int = 42,
):
    dataset_dir = Path(dataset_dir)

    train_raw = tf.keras.utils.image_dataset_from_directory(
        dataset_dir / "train",
        label_mode="categorical",
        image_size=image_size,
        batch_size=batch_size,
        shuffle=True,
        seed=seed,
    )
    val_raw = tf.keras.utils.image_dataset_from_directory(
        dataset_dir / "val",
        label_mode="categorical",
        image_size=image_size,
        batch_size=batch_size,
        shuffle=False,
    )
    test_raw = tf.keras.utils.image_dataset_from_directory(
        dataset_dir / "test",
        label_mode="categorical",
        image_size=image_size,
        batch_size=batch_size,
        shuffle=False,
    )

    class_names = train_raw.class_names

    # Train-only data augmentation pipeline
    train_augmentation = tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal_and_vertical"),
            tf.keras.layers.RandomRotation(0.15),
            tf.keras.layers.RandomZoom(0.15),
            tf.keras.layers.RandomContrast(0.15),
            tf.keras.layers.RandomBrightness(0.15),
        ],
        name="train_only_augmentation",
    )

    autotune = tf.data.AUTOTUNE
    train_ds = (
        train_raw.map(
            lambda x, y: (train_augmentation(x, training=True), y),
            num_parallel_calls=autotune,
        )
        .prefetch(autotune)
    )
    val_ds = val_raw.prefetch(autotune)
    test_ds = test_raw.prefetch(autotune)

    return train_ds, val_ds, test_ds, class_names


if __name__ == "__main__":
    train_ds, val_ds, test_ds, class_names = load_maize_datasets(".")
    print("Classes:", class_names)
    print("Train batches:", len(train_ds), "Val batches:", len(val_ds), "Test batches:", len(test_ds))
