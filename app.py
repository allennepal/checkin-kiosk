import os
import sqlite3
from datetime import datetime
from flask import Flask, request, jsonify
import numpy as np
import cv2

app = Flask(__name__)

AUTH_DIR = "authorized_users"
FAILED_DIR = "failed_attempts"
DB_PATH = "kiosk.db"

face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

def train_recognizer():
    faces = []
    labels = []
    label_map = {}

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id, full_name, image_filename FROM authorized_users")
    rows = cursor.fetchall()
    conn.close()

    for user_id, full_name, filename in rows:
        path = os.path.join(AUTH_DIR, filename)
        if not os.path.exists(path):
            continue
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        detected = face_cascade.detectMultiScale(img, scaleFactor=1.1, minNeighbors=5)
        for (x, y, w, h) in detected:
            face_roi = cv2.resize(img[y:y+h, x:x+w], (200, 200))
            faces.append(face_roi)
            labels.append(user_id)
            label_map[user_id] = full_name

    if not faces:
        return None, {}

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.train(faces, np.array(labels))
    return recognizer, label_map

@app.route("/verify", methods=["POST"])
def verify_face():
    if "image" not in request.files:
        return jsonify({"status": "error", "message": "No image provided"}), 400

    file = request.files["image"]
    file_bytes = np.frombuffer(file.read(), np.uint8)
    frame = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")

    detected = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5)
    if len(detected) == 0:
        fail_path = os.path.join(FAILED_DIR, f"no_face_{timestamp_str}.jpg")
        cv2.imwrite(fail_path, frame)
        cursor.execute(
            "INSERT INTO access_logs (status, matched_user, saved_image_path) VALUES (?, ?, ?)",
            ("DENIED", "Unknown (No Face)", fail_path)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "DENIED", "user": "No Face Detected"})

    recognizer, label_map = train_recognizer()
    if recognizer is None:
        conn.close()
        return jsonify({"status": "error", "message": "No authorized faces trained"}), 500

    (x, y, w, h) = detected[0]
    face_roi = cv2.resize(gray[y:y+h, x:x+w], (200, 200))
    predicted_id, confidence = recognizer.predict(face_roi)

    if confidence < 85 and predicted_id in label_map:
        matched_name = label_map[predicted_id]
        cursor.execute(
            "INSERT INTO access_logs (status, matched_user, saved_image_path) VALUES (?, ?, ?)",
            ("APPROVED", matched_name, None)
        )
        conn.commit()
        conn.close()
        return jsonify({"status": "APPROVED", "user": matched_name, "confidence": round(confidence, 2)})

    fail_path = os.path.join(FAILED_DIR, f"failed_{timestamp_str}.jpg")
    cv2.imwrite(fail_path, frame)
    cursor.execute(
        "INSERT INTO access_logs (status, matched_user, saved_image_path) VALUES (?, ?, ?)",
        ("DENIED", "Unauthorized Person", fail_path)
    )
    conn.commit()
    conn.close()
    return jsonify({"status": "DENIED", "user": "Unauthorized", "confidence": round(confidence, 2)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050)
