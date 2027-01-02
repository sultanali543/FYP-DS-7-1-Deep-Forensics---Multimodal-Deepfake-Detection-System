"""Build the downloadable PDF report from one saved or in-memory result.

Uses Matplotlib, which the ML environment already installs. Text stays real,
selectable text. The report is unsigned and says so on every page.
"""
import base64
from datetime import datetime
import io
import math
import threading

WIDTH, HEIGHT, MARGIN, BOTTOM = 595, 842, 46, 60  # A4 in points
INNER = WIDTH - 2 * MARGIN
INK, MUTED, LINE, BRAND = "#14251f", "#5b6b64", "#d5dfd9", "#12584a"
VERDICT_COLORS = {"FAKE": "#b3261e", "SUSPICIOUS": "#8a5a00", "REAL": "#1d6b3c"}
BANDS = {"fake": "High fake signal", "real": "Low fake signal", "borderline": "Borderline", "unavailable": "Not available", "not_checked": "Not checked"}
LOCK = threading.Lock()  # Matplotlib is not thread-safe.


def _percent(value, digits=1):
    valid = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return f"{value * 100:.{digits}f}%" if valid else "Not available"


def _time(value):
    try:
        moment = datetime.fromisoformat(value) if isinstance(value, str) else value
        return moment.astimezone().strftime("%d %b %Y, %H:%M (UTC%z)")
    except (TypeError, ValueError):
        return "Not recorded"


class _Document:
    """A small top-to-bottom page writer; coordinates are points from the top left."""

    def __init__(self, footer):
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        self.Figure, self.footer = Figure, footer
        probe = Figure(figsize=(WIDTH / 72, HEIGHT / 72), dpi=72)
        self.probe, self.renderer = probe, FigureCanvasAgg(probe).get_renderer()
        self.widths = {}
        self.pages = []
        self.new_page()

    def new_page(self):
        self.page = self.Figure(figsize=(WIDTH / 72, HEIGHT / 72), dpi=72)
        self.pages.append(self.page)
        self.y = MARGIN

    def need(self, height):
        if self.y + height > HEIGHT - BOTTOM:
            self.new_page()

    def text(self, value, x, y, size=9.5, color=INK, bold=False, align="left"):
        # parse_math=False: a "$" in a file name must stay a plain character.
        self.page.text(x / WIDTH, 1 - y / HEIGHT, value, fontsize=size, color=color, ha=align, va="baseline",
                       fontweight="bold" if bold else "normal", parse_math=False)

    def width(self, value, size, bold):
        key = value, size, bold
        if key not in self.widths:
            item = self.probe.text(0, 0, value, fontsize=size, fontweight="bold" if bold else "normal", parse_math=False)
            self.widths[key] = item.get_window_extent(self.renderer).width
            item.remove()
        return self.widths[key]

    def wrap(self, value, limit, size=9.5, bold=False):
        lines, line = [], ""
        for word in str(value).split():
            if self.width(f"{line} {word}".strip(), size, bold) <= limit:
                line = f"{line} {word}".strip()
                continue
            if line:
                lines.append(line)
            while self.width(word, size, bold) > limit:  # hashes and long file names
                cut = next(n for n in range(len(word) - 1, 0, -1) if n == 1 or self.width(word[:n], size, bold) <= limit)
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        return lines + [line] if line or not lines else lines

    def box(self, x, y, width, height, color):
        from matplotlib.patches import Rectangle
        self.page.add_artist(Rectangle((x / WIDTH, 1 - (y + height) / HEIGHT), width / WIDTH, height / HEIGHT,
                                       transform=self.page.transFigure, facecolor=color, edgecolor="none"))

    def rule(self):
        self.box(MARGIN, self.y, INNER, 0.6, LINE)

    def paragraph(self, value, size=9.5, color=INK, gap=8):
        for line in self.wrap(value, INNER, size):
            self.need(size * 1.5)
            self.y += size * 1.5
            self.text(line, MARGIN, self.y, size, color)
        self.y += gap

    def heading(self, value, following=60):
        self.need(30 + following)  # keep a heading with what it introduces
        self.y += 24
        self.text(value, MARGIN, self.y, 12, BRAND, True)
        self.y += 8

    def rows(self, items, label_width=150):
        for label, value in items:
            size = 8.4 if len(value) == 64 else 9.5  # a SHA-256 value stays on one line
            lines = self.wrap(value, INNER - label_width, size)
            self.need(len(lines) * 13 + 7)
            self.rule()
            self.text(label, MARGIN, self.y + 14, color=MUTED)
            for number, line in enumerate(lines):
                self.text(line, MARGIN + label_width, self.y + 14 + number * 13, size)
            self.y += len(lines) * 13 + 7

    def image(self, data, x, y, width, height):
        axes = self.page.add_axes((x / WIDTH, 1 - (y + height) / HEIGHT, width / WIDTH, height / HEIGHT))
        axes.imshow(data, interpolation="none", aspect="auto")
        axes.set_axis_off()

    def save(self, target, metadata):
        from matplotlib.backends.backend_pdf import PdfPages
        with PdfPages(target, metadata=metadata) as pdf:
            for number, page in enumerate(self.pages, 1):
                self.page, self.y = page, HEIGHT - 44
                self.rule()
                self.text(self.footer, MARGIN, HEIGHT - 28, 7.5, MUTED)
                self.text(f"Page {number} of {len(self.pages)}", WIDTH - MARGIN, HEIGHT - 28, 7.5, MUTED, align="right")
                pdf.savefig(page)


def _image(url):
    """Decode an image that our own worker produced, or return None."""
    import numpy as np
    from PIL import Image
    if not isinstance(url, str) or not url.startswith("data:image/jpeg;base64,"):
        return None
    try:
        with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1], validate=True))) as image:
            return np.asarray(image.convert("RGB"))
    except (OSError, ValueError):
        return None


def _model_rows(result):
    final = result.get("final") or {}
    models = result.get("visual_models") or {}
    audio = result.get("audio") or {}

    def main(name, channel, scored):
        channel = final.get(channel) or {}
        band = channel.get("band", "unavailable")
        if band == "not_checked":
            return name, "Not checked", "No score", "The voice is not checked in video calls", "No"
        if band == "unavailable":
            return name, scored, "Not available", "Not available", "Yes"
        limits = f"{BANDS[band]} (low below {channel['real_below'] * 100:.3g}%, high from {channel['fake_from'] * 100:.3g}%)"
        return name, scored, _percent(channel["score"]), limits, "Yes"

    ffpp = models.get("ffpp") or {}
    scored = f"{ffpp.get('frames_scored', 'Unknown')} face crops" if ffpp.get("method") == "face_crop" else "8 full frames"
    voice = (final.get("audio") or {}).get("model") or "Voice model"
    rows = [main("EfficientNet-B4", "visual", scored), main(voice[0].upper() + voice[1:], "audio", "Audio track")]
    baseline = models.get("baseline") or result.get("visual") or {}
    if baseline.get("status") == "complete":
        rows.append(("ResNet18 baseline", f"{result.get('usable_frames', 'Unknown')} face crops", _percent(baseline.get("score")),
                     f"{baseline.get('verdict')} (threshold {_percent(baseline.get('threshold'))})", "No"))
    if audio.get("status") == "complete" and (final.get("audio") or {}).get("band", "unavailable") == "unavailable":
        rows.append(("Audio baseline", "Audio track", _percent(audio.get("score")),
                     f"{audio.get('verdict')} (threshold {_percent(audio.get('threshold'))})", "No"))
    return rows


def build_report(result, generated=None):
    """Return the PDF bytes for a completed live result."""
    if result.get("status") != "complete" or not result.get("final"):
        raise ValueError("Only a completed analysis with a final result has a report.")
    import matplotlib
    settings = {"pdf.fonttype": 42, "font.family": ["DejaVu Sans"], "pdf.compression": 6}
    with LOCK, matplotlib.rc_context(settings):
        return _build(result, generated or datetime.now().astimezone())


def _build(result, generated):
    source, final = result.get("source") or {}, result["final"]
    models, audio = result.get("visual_models") or {}, result.get("audio") or {}
    voice_skipped = (final.get("audio") or {}).get("band") == "not_checked"
    page = _Document(f"Deep Forensics · Unsigned research report · {result['id']}")
    page.y += 14
    page.text("Deep Forensics", MARGIN, page.y, 17, BRAND, True)
    page.text("Video analysis report", WIDTH - MARGIN, page.y, 11, MUTED, align="right")
    page.y += 16

    color = VERDICT_COLORS.get(final["verdict"], INK)
    reason = page.wrap(final.get("reason", ""), INNER - 40, 10)
    height = 52 + 15 * len(reason)
    page.box(MARGIN, page.y, INNER, height, "#f3f7f5")
    page.box(MARGIN, page.y, 5, height, color)
    page.text("FINAL RESULT", MARGIN + 20, page.y + 18, 7.5, MUTED, True)
    page.text(final["verdict"], MARGIN + 20, page.y + 40, 19, color, True)
    if voice_skipped:
        page.text("Video check only, voice not checked", WIDTH - MARGIN - 20, page.y + 40, 10, INK, True, align="right")
    for number, line in enumerate(reason):
        page.text(line, MARGIN + 20, page.y + 57 + number * 15, 10)
    page.y += height + 6
    page.paragraph("This is an experimental model result, not proof. A person should review the video before any decision.", 8.5, MUTED, 0)

    page.heading("Model scores")
    columns = [(0, 112, "Model"), (112, 88, "Checked"), (200, 52, "Score"), (252, 178, "Reading"), (430, 73, "Used in result")]
    for left, _, title in columns:
        page.text(title, MARGIN + left, page.y + 11, 8, MUTED, True)
    page.y += 17
    for row in _model_rows(result):
        cells = [page.wrap(value, width - 8, 9) for value, (_, width, _) in zip(row, columns)]
        size = max(map(len, cells)) * 12 + 8
        page.need(size)
        page.rule()
        for (left, _, _), lines in zip(columns, cells):
            for number, line in enumerate(lines):
                page.text(line, MARGIN + left, page.y + 14 + number * 12, 9)
        page.y += size
    page.y += 4
    page.paragraph("Scores run from 0% (low fake signal) to 100% (high). They are not probabilities of fraud.", 8.5, MUTED, 0)

    seconds, size = source.get("duration"), source.get("size")
    page.heading("Video file")
    page.rows([
        ("File name", source.get("name") or "Not recorded"),
        ("Size", f"{size / 1048576:.2f} MB ({size:,} bytes)" if isinstance(size, int) else "Not recorded"),
        ("Duration and resolution", ", ".join(filter(None, (
            f"{seconds:.1f} seconds" if isinstance(seconds, (int, float)) else None,
            f"{source['width']} x {source['height']}" if source.get("width") and source.get("height") else None))) or "Not recorded"),
        ("SHA-256 fingerprint", result.get("sha256") or "Not recorded"),
        ("Uploaded copy", "Deleted after analysis" if result.get("upload_deleted") else "Could not be deleted automatically"),
    ])

    page.heading("Analysis record")
    versions = [("Analysis ID", result["id"]), ("Analyzed", _time(result.get("created_at"))), ("Report created", _time(generated)),
                ("Usable face frames", f"{result.get('usable_frames', 'Unknown')} of {result.get('sampled_frames', 'Unknown')} (baseline)"),
                ("Decision rules", f"{final.get('rule_version', 'Not recorded')}, provisional")]
    for label, model in (("EfficientNet-B4 version", models.get("ffpp") or {}), ("Audio model version", audio),
                         ("ResNet18 version", models.get("baseline") or result.get("visual") or {})):
        if model.get("model_version"):
            versions.append((label, model["model_version"]))
    page.rows(versions)

    if (models.get("ffpp") or {}).get("method") == "face_crop":
        trained_on = "face crops from four FaceForensics++ forgery types"
    else:
        trained_on = "FaceForensics++ Deepfakes, one type of forgery"
    voice_training = {"Wav2Vec2": " Wav2Vec2 is the AntiDeepfake voice model published by NII. Room echo can hide a fake voice.",
                      "RawNet2": " RawNet2 was trained on ASVspoof 2019 LA speech."}.get((final.get("audio") or {}).get("model"), "")
    page.heading("Limits of this report", 105)
    for line in (
        "The models can miss fakes and can flag real videos. They have not been validated on bank KYC videos.",
        *(("This is a video call, so only the picture was checked. A fake voice would not be found.",
           f"EfficientNet-B4 was trained on {trained_on}. Its limits are provisional.") if voice_skipped else
          (f"EfficientNet-B4 was trained on {trained_on}.{voice_training}",
           "The limits used for the final result are provisional. The audio limits have not been calibrated.")),
        "The SHA-256 fingerprint shows whether a file is the same one that was analyzed. It does not show that the video is genuine.",
        "This report has no digital signature, so changes made to it later cannot be detected.",
    ):
        page.paragraph(f"•  {line}", 9, INK, 2)

    heatmaps = [(item, _image(item.get("image_url"))) for item in result.get("evidence") or [] if item.get("kind") == "grad_cam"]
    heatmaps = [(item, picture) for item, picture in heatmaps if picture is not None][:4]
    spectrogram = _image(audio.get("spectrogram_url"))
    if heatmaps:
        width = (INNER - 14) / 2
        sizes = [min(190, width * picture.shape[0] / picture.shape[1]) for _, picture in heatmaps]
        page.heading("Grad-CAM heatmaps (EfficientNet-B4)", max(sizes) + 24)
        page.y += 4
        for start in range(0, len(heatmaps), 2):
            height = max(sizes[start:start + 2])
            page.need(height + 24)
            for column, (item, picture) in enumerate(heatmaps[start:start + 2]):
                left = MARGIN + column * (width + 14)
                shown = min(width, height * picture.shape[1] / picture.shape[0])
                page.image(picture, left + (width - shown) / 2, page.y, shown, shown * picture.shape[0] / picture.shape[1])
                page.text(f"{item['timestamp']:.1f} s · {item['caption']}", left, page.y + height + 12, 8.5, MUTED)
            page.y += height + 22
        page.paragraph("Red areas pushed that frame's score toward fake most. Colors are scaled within each frame, so red can "
                       "appear even when the score is low. They do not prove where a video was edited.", 8.5, MUTED, 0)
    if spectrogram is not None:
        width = 400
        height = width * spectrogram.shape[0] / spectrogram.shape[1]
        page.heading("Audio spectrogram", height + 40)
        page.y += 4
        page.image(spectrogram, MARGIN + (INNER - width) / 2, page.y, width, height)
        page.y += height + 4
        page.paragraph("Brighter means louder. This is a picture of the sound the audio model scored. It does not show why "
                       "the score was given.", 8.5, MUTED, 0)
    no_spectrogram = spectrogram is None and not voice_skipped
    if not heatmaps or no_spectrogram:
        missing = " and ".join(name for name, absent in (("Grad-CAM heatmaps", not heatmaps), ("an audio spectrogram", no_spectrogram)) if absent)
        page.heading("Images not included")
        page.paragraph(f"This report has no {missing.replace(' and an', ' or')}. These images show the person's face and speech, so they are kept only "
                       "while the app is open. Analyze the video again to include any that the models can produce.", 9, INK, 0)

    target = io.BytesIO()
    page.save(target, {"Title": f"Deep Forensics report {result['id']}", "Creator": "Deep Forensics",
                       "CreationDate": generated})
    return target.getvalue()
