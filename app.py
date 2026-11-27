import streamlit as st
import streamlit.components.v1 as components
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import io
import base64
import os

_CAMERA_HTML = r"""<!DOCTYPE html>
<html lang="zh-TW">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; font-family: system-ui, -apple-system, sans-serif; }
  body { background: transparent; color: #fafafa; }
  .cam-box { display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 8px 4px; }
  .video-wrap { position: relative; width: 100%; max-width: 520px; background: #111; border-radius: 12px; overflow: hidden; border: 1px solid rgba(255,255,255,0.15); }
  video { width: 100%; display: block; max-height: 420px; object-fit: cover; background: #111; }
  video.mirror { transform: scaleX(-1); }
  .controls { display: flex; gap: 10px; width: 100%; max-width: 520px; }
  button { flex: 1; padding: 12px 16px; border: none; border-radius: 10px; font-size: 15px; font-weight: 600; cursor: pointer; transition: opacity 0.15s; }
  button:active { opacity: 0.75; }
  .btn-capture { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: #fff; }
  .btn-switch { background: #2b2d3a; color: #fff; border: 1px solid rgba(255,255,255,0.2); }
  .status { font-size: 13px; color: #ccc; text-align: center; min-height: 18px; }
  .error { color: #ff6b6b; font-size: 13px; text-align: center; padding: 8px; }
</style>
</head>
<body>
<div class="cam-box">
  <div class="video-wrap"><video id="video" autoplay playsinline muted></video></div>
  <div class="controls">
    <button class="btn-switch" id="switchBtn" type="button">🔄 切換鏡頭</button>
    <button class="btn-capture" id="captureBtn" type="button">📷 拍照辨識</button>
  </div>
  <div class="status" id="status">正在啟動相機...</div>
</div>
<canvas id="canvas" style="display:none;"></canvas>
<script>
  const video = document.getElementById("video");
  const canvas = document.getElementById("canvas");
  const captureBtn = document.getElementById("captureBtn");
  const switchBtn = document.getElementById("switchBtn");
  const statusEl = document.getElementById("status");
  let currentStream = null;
  let facingMode = "environment";
  let initialized = false;
  function sendToStreamlit(type, data) {
    window.parent.postMessage(Object.assign({ isStreamlitMessage: true, type: type }, data), "*");
  }
  function updateHeight() {
    const h = document.body.scrollHeight + 12;
    sendToStreamlit("streamlit:setFrameHeight", { height: Math.max(h, 360) });
  }
  async function startCamera(mode) {
    if (currentStream) { currentStream.getTracks().forEach(t => t.stop()); currentStream = null; }
    facingMode = mode;
    const label = facingMode === "environment" ? "後置鏡頭" : "前置鏡頭";
    statusEl.className = "status";
    statusEl.textContent = `正在啟動${label}...`;
    if (facingMode === "user") { video.classList.add("mirror"); } else { video.classList.remove("mirror"); }
    try {
      currentStream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: facingMode }, width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false
      });
      video.srcObject = currentStream;
      video.onloadedmetadata = () => { statusEl.textContent = `目前使用：${label}`; updateHeight(); };
    } catch (err) {
      statusEl.className = "error";
      statusEl.textContent = `無法開啟${label}（${err.name}: ${err.message}），請確認瀏覽器已允許相機權限。`;
      updateHeight();
    }
  }
  switchBtn.addEventListener("click", () => { startCamera(facingMode === "environment" ? "user" : "environment"); });
  captureBtn.addEventListener("click", () => {
    if (!currentStream || video.videoWidth === 0) {
      statusEl.className = "error"; statusEl.textContent = "相機尚未就緒，請稍候再試。"; return;
    }
    canvas.width = video.videoWidth; canvas.height = video.videoHeight;
    const ctx = canvas.getContext("2d");
    if (facingMode === "user") { ctx.translate(canvas.width, 0); ctx.scale(-1, 1); }
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.92);
    statusEl.className = "status"; statusEl.textContent = "✅ 已拍照！正在辨識硬幣...";
    sendToStreamlit("streamlit:setComponentValue", { value: { image: dataUrl, ts: Date.now() }, dataType: "json" });
  });
  window.addEventListener("message", (event) => {
    if (event.data && event.data.type === "streamlit:render") {
      const args = event.data.args || {};
      if (!initialized) { initialized = true; startCamera(args.facing_mode || "environment"); }
      updateHeight();
    }
  });
  sendToStreamlit("streamlit:componentReady", { apiVersion: 1 });
  setTimeout(updateHeight, 300);
</script>
</body>
</html>"""

_CAMERA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camera_component")
_CAMERA_INDEX = os.path.join(_CAMERA_DIR, "index.html")
if not os.path.exists(_CAMERA_INDEX):
    os.makedirs(_CAMERA_DIR, exist_ok=True)
    with open(_CAMERA_INDEX, "w", encoding="utf-8") as _f:
        _f.write(_CAMERA_HTML)
_camera_component = components.declare_component("camera_switch", path=_CAMERA_DIR)

# ─── 頁面設定 ───────────────────────────────────────────────────
st.set_page_config(
    page_title="新台幣硬幣辨識計算器",
    page_icon="🪙",
    layout="centered",
)

st.title("🪙 新台幣硬幣辨識計算器")

# ─── 硬幣面額資訊 ────────────────────────────────────────────────
# 新台幣硬幣直徑 (mm)：1元=20, 5元=22, 10元=26.5, 20元=26, 50元=28
COIN_INFO = {
    50: {"label": "50元", "emoji": "⚪", "color": (200, 200, 200)},
    20: {"label": "20元", "emoji": "🟢", "color": (100, 180, 100)},
    10: {"label": "10元", "emoji": "🔵", "color": (100, 150, 220)},
    5:  {"label": "5元",  "emoji": "🟠", "color": (220, 140, 50)},
    1:  {"label": "1元",  "emoji": "🟡", "color": (200, 180, 50)},
}

# ─── 硬幣辨識核心函式 ─────────────────────────────────────────────
def resize_for_detection(img_rgb, max_side=1000):
    """將圖片縮放至固定最大邊長，確保偵測穩定且快速。"""
    h, w = img_rgb.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1.0:
        new_w, new_h = int(w * scale), int(h * scale)
        return cv2.resize(img_rgb, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return img_rgb.copy()


def analyze_coin_features(img_rgb, img_hsv, img_lab, cx, cy, radius, bg_lab):
    """
    分析單枚硬幣的色彩特徵（結合 HSV 與 LAB 色彩空間，並扣除背景色偏）：
    - 50元：全金黃色（b* 較高）
    - 20元：外圈金黃、內圈銀白（雙色差異大）
    - 10元 / 5元：銀白色（飽和度低、a*/b* 接近中性）
    - 1元：紅銅色（a* 偏紅且 b* 偏黃）
    """
    h, w = img_rgb.shape[:2]
    r = int(radius)
    cx, cy = int(cx), int(cy)

    # 縮小一點半徑避開邊緣陰影（取 0.85r 以內）
    mask_coin = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask_coin, (cx, cy), max(2, int(r * 0.85)), 255, -1)

    mask_inner = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask_inner, (cx, cy), max(1, int(r * 0.50)), 255, -1)

    mask_outer_ring = cv2.subtract(mask_coin, mask_inner)

    def region_stats(mask):
        hsv_px = img_hsv[mask > 0]
        lab_px = img_lab[mask > 0]
        if len(hsv_px) == 0:
            return 0.0, 0.0, 0.0, 0.0, 0.0
        hue = float(np.median(hsv_px[:, 0]))
        sat = float(np.median(hsv_px[:, 1]))
        val = float(np.median(hsv_px[:, 2]))
        # LAB: a* (紅-綠, 128為中性), b* (黃-藍, 128為中性)
        a_val = float(np.median(lab_px[:, 1])) - bg_lab[1] + 128.0
        b_val = float(np.median(lab_px[:, 2])) - bg_lab[2] + 128.0
        return hue, sat, val, a_val, b_val

    full_h, full_s, full_v, full_a, full_b = region_stats(mask_coin)
    in_h, in_s, in_v, in_a, in_b = region_stats(mask_inner)
    out_h, out_s, out_v, out_a, out_b = region_stats(mask_outer_ring)

    # 雙色判斷（20元外圈金黃、內圈銀白）：外圈 b* 明顯高於內圈 b*
    is_bimetal = (out_b - in_b > 8.0) and (out_s - in_s > 15.0)

    # 銀色判斷：飽和度較低，且黃度 b* 與紅度 a* 接近中性（放寬門檻以適應室內黃光）
    is_silver = (full_s < 52.0) and (abs(full_b - 128.0) < 16.0) and ((full_a - 128.0) < 8.0)

    # 紅銅色（1元）vs 金黃色（50元）
    # 1元偏紅（a* 較高），50元偏黃（b* 明顯高於 a* 且飽和度夠高）
    is_copper_red = (not is_silver) and ((full_a - 128.0) > 5.0) and ((full_b - full_a) < 12.0)
    is_gold = (not is_silver) and (not is_copper_red) and (full_b > 142.0) and (full_s > 45.0)

    return {
        "is_bimetal": is_bimetal,
        "is_silver": is_silver,
        "is_copper_red": is_copper_red,
        "is_gold": is_gold,
        "sat": full_s,
        "a_val": full_a,
        "b_val": full_b,
    }


def classify_coins_group(circles, img_rgb, max_coin_hint="自動判斷"):
    """
    結合「實際直徑比例（非名次）」與「顏色特徵」一次分類所有硬幣。
    新台幣真實直徑：50元=28.0mm, 20元=26.85mm, 10元=26.0mm, 5元=22.0mm, 1元=20.0mm
    """
    if not circles:
        return []

    h, w = img_rgb.shape[:2]
    img_hsv = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2HSV)
    img_lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB)

    # 計算背景色偏（排除所有硬幣區域後的影像中位數 LAB）
    bg_mask = np.ones((h, w), dtype=np.uint8) * 255
    for cx, cy, r in circles:
        cv2.circle(bg_mask, (int(cx), int(cy)), int(r * 1.15), 0, -1)
    bg_pixels = img_lab[bg_mask > 0]
    if len(bg_pixels) > 100:
        bg_lab = np.median(bg_pixels, axis=0)
    else:
        bg_lab = np.array([128.0, 128.0, 128.0])

    # 若背景偏黃/偏暗，溫和校正（只取一半偏移量避免過度補償）
    neutral_bg = np.array([bg_lab[0], 128.0 + (bg_lab[1] - 128.0) * 0.5, 128.0 + (bg_lab[2] - 128.0) * 0.5])

    max_r = max(c[2] for c in circles)
    features_list = [
        analyze_coin_features(img_rgb, img_hsv, img_lab, cx, cy, r, neutral_bg)
        for (cx, cy, r) in circles
    ]

    # 用最大硬幣群組的中位數半徑作為基準，避免單枚硬幣陰影偏大而壓低其他硬幣的推算直徑
    largest_radii = [r for (_, _, r) in circles if r >= max_r * 0.94]
    ref_r = float(np.median(largest_radii)) if largest_radii else float(max_r)

    # 決定最大那枚硬幣的基準直徑（mm）：先看大小分佈，再看顏色特徵
    if max_coin_hint != "自動判斷":
        hint_mm = {50: 28.0, 20: 26.85, 10: 26.0, 5: 22.0, 1: 20.0}[int(max_coin_hint.replace("元", ""))]
        ref_mm = hint_mm
    else:
        largest_feats = [f for (_, _, r), f in zip(circles, features_list) if r >= max_r * 0.94]
        if any(f["is_bimetal"] for f in largest_feats):
            ref_mm = 26.85
        elif any(f["is_gold"] for f in largest_feats):
            ref_mm = 28.0
        elif any(f["is_silver"] for f in largest_feats):
            # 最大枚是銀色：可能是 10元(26mm) 或 5元(22mm)
            # 若存在更小的紅銅色(1元)且直徑比在 0.87~0.94 之間 (20/22 ≈ 0.909)，最大為 5元(22mm)
            smaller_ratios = [
                (r / ref_r, f) for (_, _, r), f in zip(circles, features_list)
                if r < max_r * 0.94
            ]
            if smaller_ratios and all(0.87 <= ratio <= 0.94 and not f["is_silver"] for ratio, f in smaller_ratios):
                ref_mm = 22.0
            else:
                ref_mm = 26.0
        else:
            # 最大枚是紅銅色，通常是只有 1元(20mm)
            ref_mm = 20.0

    results = []
    for (cx, cy, r), feat in zip(circles, features_list):
        est_mm = (r / ref_r) * ref_mm

        # 第一層：先看硬幣大小（區分「大硬幣區 50/20/10」與「中小硬幣區 5/1」）
        # 10元(26mm) 與 5元(22mm) 分界設在 23.0mm，保留邊緣陰影誤差空間
        if est_mm >= 23.0:
            # 大硬幣區：50元(28.0mm 金色)、20元(26.85mm 雙色)、10元(26.0mm 銀色)
            if feat["is_bimetal"]:
                denom = 20
            elif feat["is_gold"] and est_mm >= 26.2:
                denom = 50
            elif feat["is_silver"]:
                denom = 10
            elif est_mm >= 27.2:
                denom = 50
            else:
                denom = 10
        else:
            # 中小硬幣區：5元(22.0mm 銀色)、1元(20.0mm 紅銅色)
            if feat["is_silver"] and est_mm >= 19.2:
                denom = 5
            elif feat["is_copper_red"] and est_mm <= 21.8:
                denom = 1
            elif est_mm >= 20.6:
                denom = 5
            else:
                denom = 1

        results.append((cx, cy, r, denom))

    return results


def is_valid_coin_candidate(gray_blur, img_lab, edges, cx, cy, r):
    """
    雙重驗證候選圓形是否為真實硬幣，消除背景紋理或陰影造成的誤判：
    1. 圓周邊緣完整度：真實硬幣在圓周上應有連續的邊緣訊號
    2. 內外色彩/亮度差異：硬幣本體與周圍背景應有明顯區隔
    """
    h, w = gray_blur.shape
    cx, cy, r = int(cx), int(cy), int(r)

    # 1. 檢查圓周 36 個角度上的邊緣支持度
    angles = np.linspace(0, 2 * np.pi, 36, endpoint=False)
    hit = 0
    tol = max(3, int(r * 0.08))
    for ang in angles:
        px = int(round(cx + r * np.cos(ang)))
        py = int(round(cy + r * np.sin(ang)))
        x1, x2 = max(0, px - tol), min(w, px + tol + 1)
        y1, y2 = max(0, py - tol), min(h, py + tol + 1)
        if x1 < x2 and y1 < y2 and np.any(edges[y1:y2, x1:x2] > 0):
            hit += 1
    edge_ratio = hit / 36.0

    if edge_ratio < 0.42:
        return False

    # 2. 檢查硬幣內部 (<0.82r) 與周圍背景環 (1.15r ~ 1.45r) 的 LAB 色彩差異
    mask_in = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask_in, (cx, cy), max(2, int(r * 0.82)), 255, -1)

    mask_bg_outer = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask_bg_outer, (cx, cy), min(max(h, w), int(r * 1.45)), 255, -1)
    mask_bg_inner = np.zeros((h, w), dtype=np.uint8)
    cv2.circle(mask_bg_inner, (cx, cy), int(r * 1.15), 255, -1)
    mask_bg = cv2.subtract(mask_bg_outer, mask_bg_inner)

    in_px = img_lab[mask_in > 0]
    bg_px = img_lab[mask_bg > 0]
    if len(in_px) == 0 or len(bg_px) == 0:
        return False

    in_med = np.median(in_px, axis=0)
    bg_med = np.median(bg_px, axis=0)
    delta_e = float(np.linalg.norm(in_med - bg_med))

    # 內部紋理標準差（硬幣表面有圖案與字樣，純白紙/桌面極平滑）
    in_gray_std = float(np.std(gray_blur[mask_in > 0]))

    # 若色彩跟背景幾乎一樣且表面極平滑，就是誤判
    if delta_e < 8.5 and in_gray_std < 8.0:
        return False
    if delta_e < 5.0 and edge_ratio < 0.65:
        return False

    return True


def detect_and_classify(img_rgb, sensitivity=32, max_coin_hint="自動判斷"):
    """
    主辨識流程：縮放影像 → 平滑降噪 → 偵測圓形並去重 → 雙重過濾誤判 → 尺寸比例+色彩分類
    回傳：(annotated_image, coin_counts, detected)
    """
    img_proc = resize_for_detection(img_rgb, max_side=1000)
    gray = cv2.cvtColor(img_proc, cv2.COLOR_RGB2GRAY)
    img_lab = cv2.cvtColor(img_proc, cv2.COLOR_RGB2LAB)

    # 使用雙邊濾波保留硬幣邊緣同時撫平桌面紋理雜訊
    gray_smooth = cv2.bilateralFilter(gray, 9, 50, 50)
    blur = cv2.GaussianBlur(gray_smooth, (7, 7), 1.5)
    edges = cv2.Canny(blur, 25, 80)

    h, w = gray.shape
    min_r = max(22, int(min(h, w) * 0.045))
    max_r = int(min(h, w) * 0.28)

    circles = cv2.HoughCircles(
        blur,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=int(min_r * 2.1),
        param1=80,
        param2=sensitivity,
        minRadius=min_r,
        maxRadius=max_r,
    )

    coin_counts = {50: 0, 20: 0, 10: 0, 5: 0, 1: 0}
    annotated = img_proc.copy()

    if circles is None:
        return annotated, coin_counts, []

    raw_circles = np.round(circles[0]).astype(int)
    # 依半徑由大到小排序並去除重疊圓形
    raw_circles = sorted(raw_circles, key=lambda c: c[2], reverse=True)
    filtered_circles = []
    for cx, cy, r in raw_circles:
        if cx - r < 0 or cy - r < 0 or cx + r >= w or cy + r >= h:
            continue
        if not is_valid_coin_candidate(blur, img_lab, edges, cx, cy, r):
            continue
        overlap = False
        for fx, fy, fr in filtered_circles:
            dist = np.hypot(cx - fx, cy - fy)
            if dist < (r + fr) * 0.80:
                overlap = True
                break
        if not overlap:
            filtered_circles.append((cx, cy, r))

    if not filtered_circles:
        return annotated, coin_counts, []

    # 過濾極端異常尺寸（新台幣 20mm~28mm，同平面最大不會超過最小兩倍）
    if len(filtered_circles) >= 2:
        med_r = float(np.median([c[2] for c in filtered_circles]))
        filtered_circles = [
            c for c in filtered_circles
            if 0.55 * med_r <= c[2] <= 1.65 * med_r
        ]

    if not filtered_circles:
        return annotated, coin_counts, []

    detected = classify_coins_group(filtered_circles, img_proc, max_coin_hint=max_coin_hint)
    for _, _, _, denom in detected:
        coin_counts[denom] += 1

    # ── 在圖片上標注 ──────────────────────────────────────────
    pil_img = Image.fromarray(annotated)
    draw = ImageDraw.Draw(pil_img)

    for (cx, cy, r, denom) in detected:
        color = COIN_INFO[denom]["color"]
        label = f"${denom}"

        # 外圈
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            outline=color,
            width=max(3, r // 10),
        )
        # 文字背景與標籤（使用 ASCII $面額 避免預設字體中文亂碼）
        text_y = max(2, cy - r - 18)
        bbox = draw.textbbox((cx - 12, text_y), label)
        draw.rectangle(
            [bbox[0] - 4, bbox[1] - 2, bbox[2] + 4, bbox[3] + 2],
            fill=(0, 0, 0),
        )
        draw.text(
            (cx - 12, text_y),
            label,
            fill=(255, 255, 255),
        )

    return np.array(pil_img), coin_counts, detected


# ═══════════════════════════════════════════════════════════════
# UI 主體
# ═══════════════════════════════════════════════════════════════
tab_cam, tab_manual = st.tabs(["📷 相機辨識", "✏️ 手動輸入"])

# ─── Tab 1：相機辨識 ──────────────────────────────────────────────
with tab_cam:
    st.markdown("### 使用說明")
    st.info(
        "1. 把硬幣放在**純白或純黑**背景上，硬幣間隔開不要重疊\n"
        "2. 光線均勻，避免強烈陰影\n"
        "3. 相機對準硬幣正面拍攝\n"
        "4. 按下「拍照」或上傳圖片"
    )

    input_method = st.radio(
        "輸入方式",
        ["📷 即時拍照（手機相機）", "🖼️ 上傳圖片（從相簿選取）"],
        horizontal=True,
    )

    img_data = None

    if input_method == "📷 即時拍照（手機相機）":
        cam_result = _camera_component(facing_mode="environment", key="cam_switch")
        if isinstance(cam_result, dict) and cam_result.get("image"):
            header, b64_data = cam_result["image"].split(",", 1)
            img_data = io.BytesIO(base64.b64decode(b64_data))
    else:
        img_data = st.file_uploader(
            "選擇硬幣圖片",
            type=["jpg", "jpeg", "png", "webp"],
        )

    with st.expander("⚙️ 進階偵測微調（選填，辨識不準時可調整）"):
        sensitivity = st.slider(
            "圓形偵測門檻（數字越大越嚴格、越不易誤判）",
            min_value=22,
            max_value=55,
            value=32,
            step=1,
        )
        max_coin_hint = st.selectbox(
            "畫面中最大枚硬幣的面額（指定後尺寸比例會更準確）",
            ["自動判斷", "50元", "20元", "10元", "5元", "1元"],
            index=0,
        )

    if img_data is not None:
        # 讀取圖片
        pil_image = Image.open(img_data).convert("RGB")
        img_rgb = np.array(pil_image)

        with st.spinner("🔍 辨識中，請稍候..."):
            result_img, coin_counts, detected = detect_and_classify(
                img_rgb,
                sensitivity=sensitivity,
                max_coin_hint=max_coin_hint,
            )

        total_detected = sum(coin_counts.values())

        if total_detected == 0:
            st.warning("⚠️ 未偵測到硬幣。請確認：硬幣放在純色背景上、光線充足、硬幣不重疊。")
            st.image(pil_image, caption="原始圖片", use_container_width=True)
        else:
            st.success(f"✅ 共偵測到 **{total_detected}** 枚硬幣")

            col_orig, col_result = st.columns(2)
            with col_orig:
                st.image(pil_image, caption="原始圖片", use_container_width=True)
            with col_result:
                st.image(result_img, caption="辨識結果", use_container_width=True)

            st.divider()
            st.subheader("📋 辨識明細")

            detail_rows = []
            coin_total = 0
            for denom in [50, 20, 10, 5, 1]:
                count = coin_counts[denom]
                if count > 0:
                    subtotal = denom * count
                    coin_total += subtotal
                    info = COIN_INFO[denom]
                    detail_rows.append({
                        "種類": f"{info['emoji']} {info['label']}",
                        "數量（枚）": count,
                        "小計（元）": f"NT$ {subtotal:,}",
                    })

            st.table(detail_rows)

            st.divider()
            st.markdown(
                f"""
                <div style="
                    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    border-radius: 12px;
                    padding: 20px 28px;
                    text-align: center;
                ">
                    <p style="color:rgba(255,255,255,0.8); margin:0 0 4px 0; font-size:14px;">💰 辨識總金額</p>
                    <p style="color:white; font-size:44px; font-weight:bold; margin:0;">NT$ {coin_total:,}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.divider()
            st.subheader("✏️ 手動修正辨識結果")
            st.caption("若辨識有誤，可在下方直接修改各面額數量：")

            corrected = {}
            cols2 = st.columns(2)
            denoms = [50, 20, 10, 5, 1]
            for i, denom in enumerate(denoms):
                with cols2[i % 2]:
                    info = COIN_INFO[denom]
                    corrected[denom] = st.number_input(
                        f"{info['emoji']} {info['label']}",
                        min_value=0,
                        value=coin_counts[denom],
                        step=1,
                        key=f"cam_correct_{denom}",
                    )

            corrected_total = sum(d * c for d, c in corrected.items())
            if corrected_total != coin_total:
                st.markdown(
                    f"""
                    <div style="
                        background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
                        border-radius: 12px;
                        padding: 16px 28px;
                        text-align: center;
                        margin-top: 8px;
                    ">
                        <p style="color:rgba(255,255,255,0.9); margin:0 0 4px 0; font-size:13px;">✏️ 修正後總金額</p>
                        <p style="color:white; font-size:40px; font-weight:bold; margin:0;">NT$ {corrected_total:,}</p>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

# ─── Tab 2：手動輸入 ──────────────────────────────────────────────
with tab_manual:
    st.subheader("硬幣數量輸入")

    COINS = [
        {"label": "1 元硬幣",  "emoji": "🟡", "value": 1},
        {"label": "5 元硬幣",  "emoji": "🟠", "value": 5},
        {"label": "10 元硬幣", "emoji": "🔵", "value": 10},
        {"label": "20 元硬幣", "emoji": "🟢", "value": 20},
        {"label": "50 元硬幣", "emoji": "⚪", "value": 50},
    ]

    coin_counts_manual = {}
    for i in range(0, len(COINS), 2):
        row = COINS[i:i+2]
        cols = st.columns(2)
        for col, coin in zip(cols, row):
            with col:
                st.markdown(f"**{coin['emoji']} {coin['label']}**")
                count = st.number_input(
                    label=f"{coin['value']}元數量",
                    min_value=0,
                    value=0,
                    step=1,
                    key=f"manual_coin_{coin['value']}",
                    label_visibility="collapsed",
                )
                coin_counts_manual[coin["value"]] = count
                st.caption(f"小計：NT$ {coin['value'] * count:,}")

    st.divider()
    st.subheader("手動輸入額外金額（元）")
    manual_amount = st.number_input(
        "額外金額（例如紙鈔）",
        min_value=0.0,
        value=0.0,
        step=1.0,
        format="%.2f",
    )

    coin_total_m = sum(v * c for v, c in coin_counts_manual.items())
    grand_total_m = coin_total_m + manual_amount

    has_any = any(c > 0 for c in coin_counts_manual.values()) or manual_amount > 0
    if has_any:
        st.divider()
        st.subheader("📋 計算明細")
        rows = []
        for coin in COINS:
            cnt = coin_counts_manual[coin["value"]]
            if cnt > 0:
                rows.append({
                    "種類": f"{coin['emoji']} {coin['label']}",
                    "數量（枚）": cnt,
                    "小計（元）": f"NT$ {coin['value'] * cnt:,}",
                })
        if manual_amount > 0:
            rows.append({"種類": "✏️ 手動金額", "數量（枚）": "—", "小計（元）": f"NT$ {manual_amount:,.2f}"})
        st.table(rows)

    st.divider()
    st.markdown(
        f"""
        <div style="
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 12px;
            padding: 20px 28px;
            text-align: center;
        ">
            <p style="color:rgba(255,255,255,0.8); margin:0 0 4px 0; font-size:14px;">💰 合計總金額</p>
            <p style="color:white; font-size:44px; font-weight:bold; margin:0;">NT$ {grand_total_m:,.2f}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.divider()
    if st.button("🔄 重設全部", use_container_width=True):
        for coin in COINS:
            st.session_state[f"manual_coin_{coin['value']}"] = 0
        st.rerun()

st.markdown(
    "<p style='text-align:center; color:grey; font-size:12px; margin-top:20px;'>新台幣硬幣辨識計算器 © 2024</p>",
    unsafe_allow_html=True,
)
