"""Render the portfolio report with deterministic vector drawing and standard PDF fonts."""

from textwrap import wrap
from zlib import compress


def pdf_string(value: str) -> bytes:
    encoded = value.encode("cp1252")
    return b"(" + encoded.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


class ReportPage:
    width, height = 595, 842
    left, right = 54, 541
    ink, muted, accent = "0.10 0.19 0.25", "0.28 0.36 0.41", "0.01 0.37 0.38"

    def __init__(self, number: int, total: int):
        self.commands = []
        self.links = []
        self.y = 97
        self.text(self.left, 47, "ALMATY  /  AIR QUALITY FORECASTING", 9, "F2", self.accent)
        self.rule(58)
        self.rule(798)
        self.text(self.left, 815, "ALMATY PM2.5  /  RETROSPECTIVE STUDY", 8, color=self.muted)
        self.text(self.right - 38, 815, f"{number} / {total}", 9, color=self.muted)

    def text(self, x: float, y: float, value: str, size: int, font: str = "F1", color: str = ink):
        start = f"BT {color} rg /{font} {size} Tf {x:.2f} {self.height - y:.2f} Td ".encode()
        self.commands.append(start + pdf_string(value) + b" Tj ET")

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str = "0.80 0.86 0.87"):
        self.commands.append(
            f"{color} RG 0.75 w {x1:.2f} {self.height-y1:.2f} m {x2:.2f} {self.height-y2:.2f} l S".encode()
        )

    def rule(self, y: float):
        self.line(self.left, y, self.right, y)

    def rect(self, x: float, y: float, width: float, height: float, color: str):
        self.commands.append(
            f"{color} rg {x:.2f} {self.height-y-height:.2f} {width:.2f} {height:.2f} re f".encode()
        )

    def paragraph(self, value: str):
        for line in wrap(value, width=88, break_long_words=False, break_on_hyphens=False):
            self.text(self.left, self.y, line, 11)
            self.y += 15
        self.y += 9

    def table(self, headers: tuple, rows: list[tuple], widths: tuple[int, ...]):
        y = self.y
        for index, row in enumerate([headers, *rows]):
            if index == 0 or index % 2 == 0:
                self.rect(self.left, y - 11, self.right - self.left, 17, "0.92 0.96 0.96")
            x = self.left + 6
            for label, width in zip(row, widths, strict=True):
                self.text(x, y, str(label), 9, "F2" if index == 0 else "F1")
                x += width
            y += 17
        self.y = y + 8

    def station_chart(self, counts: dict):
        maximum = max(row["max"] for row in counts.values())
        start, span = self.left + 44, self.right - self.left - 72
        y = self.y
        self.text(start, y, "Number of reporting stations", 9, color=self.muted)
        self.text(start + 225, y, "Line = min to max   /   dot = median", 9, color=self.muted)
        y += 19
        for year, row in counts.items():
            y += 17
            x1, x2, mid = (start + span * row[key] / maximum for key in ("min", "max", "median"))
            self.text(self.left, y + 3, year, 9)
            self.line(x1, y, x2, y, self.accent)
            self.rect(mid - 2, y - 2, 4, 4, self.accent)
        y += 19
        self.line(start, y, start + span, y)
        for tick in sorted({0, maximum // 2, maximum}):
            x = start + span * tick / maximum
            self.line(x, y, x, y + 4)
            self.text(x - 3, y + 14, str(tick), 8, color=self.muted)
        self.y = y + 34

    def timeline(self, development: str, holdout: str):
        y = self.y
        self.rect(self.left, y - 11, 322, 45, "0.91 0.96 0.96")
        self.rect(self.left + 327, y - 11, 160, 45, "0.83 0.91 0.91")
        self.text(self.left + 10, y + 4, "DEVELOPMENT / ANNUAL EXPANDING FOLDS", 9, "F2", self.accent)
        self.text(self.left + 10, y + 21, development, 10)
        self.text(self.left + 337, y + 4, "FROZEN HOLDOUT", 9, "F2", self.accent)
        self.text(self.left + 337, y + 21, holdout, 10)
        self.y += 58

    def link(self, label: str, url: str):
        self.text(self.left, self.y, label, 9, color=self.accent)
        lower = self.height - self.y - 3
        rectangle = f"{self.left} {lower} {self.right} {lower + 13}"
        self.links.append(
            f"<< /Type /Annot /Subtype /Link /Rect [{rectangle}] /Border [0 0 0] /A << /S /URI /URI ".encode()
            + pdf_string(url) + b" >> >>"
        )
        self.y += 16


def render_pdf(narrative: str, draw_figure) -> bytes:
    pages = narrative.strip().split("\n===\n")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
        b"<< /Title (Next-day PM2.5 in Almaty) /Author (Almaty PM2.5 portfolio project) >>",
    ]
    children = []
    for number, section in enumerate(pages, 1):
        title, subtitle, *lines = section.splitlines()
        page = ReportPage(number, len(pages))
        page.text(page.left, page.y, title, 26, "F2")
        page.y += 24
        page.text(page.left, page.y, subtitle, 12, color=page.muted)
        page.y += 33
        for line in lines:
            if line.startswith("@source "):
                page.text(page.left, page.y, "Source artifact  /  " + line.removeprefix("@source "), 8, color=page.muted)
                page.y += 13
            elif line.startswith("@link "):
                label, url = line.removeprefix("@link ").split("|", 1)
                page.link(label, url)
            elif line.startswith("@ "):
                page.text(page.left, page.y, line.removeprefix("@ "), 12, "F2", page.accent)
                page.y += 21
            elif line.startswith("!"):
                draw_figure(page, line[1:])
            elif line:
                page.paragraph(line)
        if page.y > 785:
            raise ValueError(f"report content overflows page {number}")

        annotations = []
        for link in page.links:
            objects.append(link)
            annotations.append(f"{len(objects)} 0 R")
        stream = compress(b"\n".join(page.commands) + b"\n")
        objects.append(
            f"<< /Length {len(stream)} /Filter /FlateDecode >>\nstream\n".encode() + stream + b"\nendstream"
        )
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page.width} {page.height}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {len(objects)} 0 R "
            f"/Annots [{' '.join(annotations)}] >>".encode()
        )
        children.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Count {len(children)} /Kids [{' '.join(children)}] >>".encode()

    result = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(result)
    result.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        result.extend(f"{offset:010} 00000 n \n".encode())
    result.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(result)
