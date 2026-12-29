"""Two-page printable summary of the offline mock demonstration."""
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .data import fixtures, load_dataset, sampled, utc

INK = "#122D3A"
MUTED = "#496271"
SEA = "#086959"
MINT = "#DDF4EB"
SAND = "#FFF0DA"
RUST = "#94420D"
RULE = "#D4DFE0"
PAPER = "#F2F6F6"
WHITE = "#FFFFFF"
BLUE = "#386493"


def pct(value):
    return "n/a" if value is None else f"{value:.1%}"


def seconds(value):
    return "n/a" if value is None else f"{value:g} s"


class Page:
    """All page coordinates start at the upper-left corner."""

    def __init__(self, path):
        self.pdf = Canvas(str(path), pagesize=(612, 792), invariant=1, pageCompression=1)
        self.pdf.setTitle("Workstation occupancy | Mock evaluation")
        self.pdf.setAuthor("SAHABA / Task 05")

    def text(self, x, y, value, size=10, color=INK, bold=False, right=False):
        self.pdf.setFillColor(HexColor(color))
        self.pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        draw = self.pdf.drawRightString if right else self.pdf.drawString
        draw(x, 792-y, str(value))

    def box(self, x, y, w, h, color):
        self.pdf.setFillColor(HexColor(color))
        self.pdf.rect(x, 792-y-h, w, h, fill=1, stroke=0)

    def note(self, x, y, message, width=530, size=10):
        line = ""
        for word in message.split():
            candidate = (line + " " + word).strip()
            if stringWidth(candidate, "Helvetica", size) > width:
                self.text(x, y, line, size, MUTED)
                line, y = word, y+14
            else:
                line = candidate
        self.text(x, y, line, size, MUTED)

    def header(self, number, split, title, subtitle):
        self.box(38, 28, 6, 12, SEA)
        self.text(51, 38, "SAHABA    /    AI ENGINEERING    /    TASK 05", 9, SEA, True)
        self.text(574, 38, "MOCK    /    " + {"all":"ALL SOURCES", "dev":"DEVELOPMENT",
                                             "test":"TEST"}[split], 9, RUST, True, True)
        self.text(38, 82, title, 28, INK, True)
        self.text(38, 104, subtitle, 11, MUTED)
        self.box(38, 749, 536, 1, RULE)
        self.text(38, 768, "MOCK RESULTS     /     CONTRACT 3.0     /     OFFLINE", 8, MUTED, True)
        self.text(574, 768, f"0{number}    /    02", 9, INK, True, True)

    def row(self, y, columns, values, header=False, stripe=False):
        self.box(38, y, 536, 22, INK if header else PAPER if stripe else WHITE)
        for index, (x, value) in enumerate(zip(columns, values)):
            self.text(x, y+14.5, value, 8.4 if header else 9.4, WHITE if header else INK,
                      header or index == 0, index != 0)


def overview(p, report, split, scene):
    base = report["baseline"]
    frames, events = base["frames"], base["events"]
    p.header(1, split, "Workstation occupancy",
             "A five-minute empty-zone rule tested on staged scenes with scripted predictions.")
    p.text(38, 135, "REFERENCE RUN", 9, SEA, True)
    p.text(574, 135, f"{base['interval_seconds']} s sampling    /    {base['max_side']} px maximum side",
           9, MUTED, False, True)
    p.box(38, 146, 536, 65, PAPER)
    values = [(frames["sampled"], "Sampled frames"), (frames["unknown"], "Unknown replies"),
              (f"{events['tp']} of {events['tp']+events['fn']}", "Openings matched"),
              (pct(events["f1"]), "Event F1")]
    for i, (value, title) in enumerate(values):
        x = 52 + 134*i
        p.text(x, 175, value, 21, INK, True)
        p.text(x, 196, title, 9.5, MUTED)
    for i, name in enumerate(("empty", "occupied", "unclear")):
        x = 38 + i*182
        path = fixtures() / "media" / f"{scene}-{name}.jpg"
        p.pdf.drawImage(ImageReader(str(path)), x, 792-337, width=172, height=114, preserveAspectRatio=True)
        p.text(x, 353, name.capitalize(), 10, INK, True)
        p.text(x+172, 353, scene.upper(), 8, MUTED, False, True)

    p.text(38, 392, "Nine sampling and image settings", 15, INK, True)
    p.text(38, 411, "Matches show how many expected openings were found. Delay uses only matched openings.",
           9.7, MUTED)
    xs = (47, 136, 188, 249, 310, 375, 438, 496, 566)
    p.row(424, xs, ["Interval","Side","Frames","Matched","Event F1","Empty F1","Delay","p95","Budget"], True)
    for i, r in enumerate(report["experiments"]):
        e = r["events"]
        y = 446+22*i
        cells = [seconds(r["interval_seconds"]), f"{r['max_side']} px", r["frames"]["sampled"],
                 f"{e['tp']} / {e['tp']+e['fn']}", pct(e["f1"]), pct(r["frames"]["f1"]),
                 seconds(e["mean_delay_seconds"]), f"{r['performance']['p95_latency_ms']} ms",
                 f"${r['mock_budget_usd']:.5f}"]
        p.row(y, xs, cells, stripe=(i//3)%2==0)
        if e["tp"] + e["fn"]:
            p.box(196, y+2, 61, 18, SAND if e["fn"] else MINT)
            p.text(249, y+14.5, cells[3], 9.4, RUST if e["fn"] else SEA, True, True)
    p.text(38, 668, "How to read these mock results", 11, SEA, True)
    p.note(38, 686, "Latency and USD budgets are fixed examples. Logged mock calls cost $0. Each image size "
           "selects a different scripted error pattern, so these rows cannot establish model speed, accuracy or "
           "savings. An undefined metric is shown as n/a. The two clips replay generated still images.")
    p.pdf.showPage()


def timeline(p, scene):
    p.text(38, 141, f"{scene.capitalize()}  /  expected states by sample time", 14, INK, True)
    for i, (name, color) in enumerate((("Empty", SEA), ("Occupied", BLUE), ("Unclear", "#B87A27"))):
        x = 38 + i*85
        p.box(x, 159, 8, 8, color)
        p.text(x+13, 167, name, 9, MUTED)
    p.text(574, 167, "Expected opening", 9, MUTED, True, True)
    rows = []
    for i, interval in enumerate((15,30,60)):
        sequence = next(s for s in load_dataset(interval) if s["sequence_id"] == scene)
        start = utc(sequence["frames"][0]["meta"]["timestamp"])
        y = 194 + 33*i
        p.text(38, y+3, seconds(interval), 10, INK, True)
        length = int((utc(sequence["frames"][-1]["meta"]["timestamp"])-start).total_seconds())
        p.box(86, y-.5, 363, 1, RULE)
        times = []
        for f in sampled(sequence["frames"], interval):
            t = int((utc(f["meta"]["timestamp"])-start).total_seconds())
            occupied = f["expected_facts"].get("occupied")
            color = {False: SEA, True: BLUE, None: "#B87A27"}[occupied]
            if occupied is False:
                times.append(t)
            p.box(86+t*363/length-3.5, y-3.5, 7, 7, color)
        opening = next((e for e in sequence["expected_events"] if e["action"]=="opened"), None)
        opened = (utc(opening["observed_at"])-start).total_seconds() if opening else None
        p.text(574, y+3, seconds(opened) if opening else "No opening", 10,
               SEA if opening else RUST, True, True)
        rows.append((times, opened))
    for t in range(0,length+1,60):
        p.text(86+t*363/length-5, 281, seconds(t), 8, MUTED)
    times, last_opening = rows[-1]
    p.box(38, 299, 536, 65, MINT)
    p.text(50, 319, "What changes at 60 seconds?", 11, SEA, True)
    if times:
        result = (f"The opening is observed at {seconds(last_opening)}." if last_opening is not None
                  else "The sampled sequence does not establish five minutes of continuous emptiness.")
        message = (f"The first empty sample is at {times[0]} s and the last at {times[-1]} s, "
                   f"a span of {times[-1]-times[0]} s. " + result)
    else:
        message = "There are no empty samples on this time grid."
    p.note(50, 337, message, width=506)


def checks(p, report, split, scene):
    p.header(2, split, "Why the counts change",
             "The expected opening is recalculated from independent labels on each sampling grid.")
    timeline(p, scene)
    p.text(38, 396, "Failure cases at the reference setting", 15, INK, True)
    xs = (47, 188, 246, 301, 366, 426, 488, 566)
    p.row(413, xs, ["Mock case","Matched","Extra","Missed","Empty FN","Unknown","Errors","Cost absent"], True)
    for i, (case, r) in enumerate(report["scenarios"].items()):
        e, f = r["events"], r["frames"]
        p.row(435+22*i, xs, [case.replace("_", " ").capitalize(), e["tp"], e["fp"], e["fn"],
               f["fn"], f["unknown"], f["errors"], r["performance"]["missing_cost_count"]], stripe=i%2==0)
    p.text(38, 635, "Scoring rules", 11, SEA, True)
    p.note(38, 653, "Each expected opening can match one prediction for the same camera, zone and rule within "
           "60 seconds of its start. Empty FN counts truly empty frames missed by the prediction, including "
           "unknowns and errors. Unclear labels are excluded from binary scores. Cost absent counts missing values.")
    p.text(38, 717, "See diagnostics.csv for affected frame IDs, timestamps and event evidence.", 10, SEA, True)
    p.pdf.showPage()


def render_pdf(path, report):
    if report["mode"] != "mock":
        raise ValueError("The demo PDF describes mock fixtures only")
    split = report["experiments"][0]["split"]
    scene = "checkout" if split == "dev" else "reception"
    page = Page(path)
    overview(page, report, split, scene)
    checks(page, report, split, scene)
    page.pdf.save()
