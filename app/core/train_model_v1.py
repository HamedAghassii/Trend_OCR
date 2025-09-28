# train_model_v1.py - اولین training
import cv2
import numpy as np
from pathlib import Path
import tensorflow as tf
from tensorflow import keras
from sklearn.model_selection import train_test_split
import json

print("=" * 60)
print("MODEL TRAINING V1 - Learning from Your Labels")
print("=" * 60)

# Load data
def load_data():
    print("\n[1] Loading images...")
   
    good_folder = Path("E:/Trend/OCR Test/Training source/good")
    bad_folder = Path("E:/Trend/OCR Test/Training source/bad")  # ← فاصله اضافی رو برداشتم
    
    images = []
    labels = []
   
    # Load good frames
    good_files = list(good_folder.glob("*.jpg"))
    print(f"   Found {len(good_files)} good frames")
    for img_path in good_files:
        img = cv2.imread(str(img_path))
        img = cv2.resize(img, (224, 224))
        images.append(img)
        labels.append(1)  # 1 = good
   
    # Load bad frames  
    bad_files = list(bad_folder.glob("*.jpg"))
    print(f"   Found {len(bad_files)} bad frames")
    for img_path in bad_files:
        img = cv2.imread(str(img_path))
        img = cv2.resize(img, (224, 224))
        images.append(img)
        labels.append(0)  # 0 = bad
   
    # Convert to arrays
    X = np.array(images) / 255.0
    y = np.array(labels)
   
    print(f"   Total samples: {len(X)}")
   
    # Split 80/20
    X_train, X_val, y_train, y_val = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
   
    print(f"   Training: {len(X_train)}")
    print(f"   Validation: {len(X_val)}")
   
    return X_train, X_val, y_train, y_val

# Create model
def create_model():
    print("\n[2] Creating model...")
   
    base = tf.keras.applications.MobileNetV2(
        input_shape=(224, 224, 3),
        include_top=False,
        weights='imagenet'
    )
    base.trainable = False
   
    model = keras.Sequential([
        base,
        keras.layers.GlobalAveragePooling2D(),
        keras.layers.Dense(32, activation='relu'),
        keras.layers.Dropout(0.2),
        keras.layers.Dense(1, activation='sigmoid')
    ])
   
    model.compile(
        optimizer='adam',
        loss='binary_crossentropy',
        metrics=['accuracy']
    )
   
    print("   Model ready!")
    return model

# Train
def train():
    # Load data
    X_train, X_val, y_train, y_val = load_data()
   
    # Check if enough data
    if len(X_train) < 10:
        print("\n⚠️  Very few samples! Results may not be good.")
   
    # Create model
    model = create_model()
   
    # Train
    print("\n[3] Training...")
    print("   This will take a few minutes...")
   
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=10,
        batch_size=4,
        verbose=1
    )
   
    # Evaluate
    print("\n[4] Results:")
    val_loss, val_acc = model.evaluate(X_val, y_val, verbose=0)
    print(f"   Validation Accuracy: {val_acc:.1%}")
   
    # Save
    print("\n[5] Saving model...")
    model.save("frame_classifier_v1.h5")
    print("   Saved as: frame_classifier_v1.h5")
   
    return model, val_acc

if __name__ == "__main__":  # ← اینجا رو هم اصلاح کردم
    model, accuracy = train()
   
    print("\n" + "=" * 60)
    print("TRAINING COMPLETE!")
    print("=" * 60)
    print(f"Model accuracy: {accuracy:.1%}")
   
    if accuracy < 0.6:
        print("\n⚠️  Low accuracy! Possible reasons:")
        print("   - Need more training data")
        print("   - Too many duplicate frames")
        print("   - Labels might be inconsistent")
    elif accuracy > 0.9:
        print("\n✅ Great accuracy!")
        print("   But watch out for overfitting on duplicates")
   
    input("\nPress Enter to exit...")