import cv2, requests, threading, webbrowser
from flask import Flask, Response, jsonify

app = Flask(__name__)
cap = cv2.VideoCapture(0)
latest_frame = None

def grab():
    global latest_frame
    while True:
        ret, frame = cap.read()
        if ret:
            latest_frame = frame

threading.Thread(target=grab, daemon=True).start()

def mjpeg():
    while True:
        if latest_frame is not None:
            _, buf = cv2.imencode(".jpg", latest_frame)
            yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")

@app.route("/")
def index():
    return """
    <body style="background:#111;color:#fff;font-family:sans-serif;text-align:center;padding:20px;">
      <h2>IUP Lab Check-In Kiosk</h2>
      <div id="banner" style="padding:15px;font-size:22px;background:#333;margin:10px auto;max-width:640px;border-radius:8px;">
        Press SPACE or Click Check In
      </div>
      <img src="/video" style="width:640px;border-radius:8px;border:2px solid #555;"/><br><br>
      <button onclick="checkin()" style="padding:14px 28px;font-size:18px;cursor:pointer;">Check In Now</button>
      <script>
        async function checkin() {
          const b = document.getElementById("banner");
          b.style.background = "#555"; b.innerText = "Verifying...";
          const res = await fetch("/snap", {method:"POST"});
          const d = await res.json();
          if (d.status === "APPROVED") {
            b.style.background = "#1b7a2e"; b.innerText = "APPROVED: Welcome, " + (d.name || "Allen Nepal") + "!";
          } else {
            b.style.background = "#b32424"; b.innerText = "DENIED (" + (d.reason || "Unauthorized") + ") - Logged";
          }
        }
        document.addEventListener("keydown", e => { if (e.code === "Space") checkin(); });
      </script>
    </body>
    """

@app.route("/video")
def video():
    return Response(mjpeg(), mimetype="multipart/x-mixed-replace; boundary=frame")

@app.route("/snap", methods=["POST"])
def snap():
    if latest_frame is None:
        return jsonify({"status": "DENIED", "reason": "No camera frame"})
    _, buf = cv2.imencode(".jpg", latest_frame)
    try:
        r = requests.post("http://127.0.0.1:5050/verify", files={"image": ("frame.jpg", buf.tobytes(), "image/jpeg")}, timeout=10)
        return jsonify(r.json())
    except Exception as e:
        return jsonify({"status": "DENIED", "reason": str(e)})

webbrowser.open("http://127.0.0.1:5051")
app.run(host="127.0.0.1", port=5051)
