from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

from pypdf import PdfReader


BASE_DIR = Path("/Users/manish/Downloads/AWS SA")
PDF_PATH = BASE_DIR / "AWS Certified Solutions Architect Associate SAA-C03 (1).pdf"
ANSWERS_PATH = BASE_DIR / "AWS SAA-03 Solution (1).txt"
OUTPUT_PATH = BASE_DIR / "aws_saa_quiz.html"


def clean_spaces(text: str) -> str:
    text = text.replace("\x00", " ")
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def extract_pdf_questions() -> list[dict]:
    reader = PdfReader(str(PDF_PATH))
    text_parts = []
    for page in reader.pages:
        text_parts.append((page.extract_text() or "").replace("\x00", " "))
    full_text = "\n".join(text_parts)

    matches = list(re.finditer(r"Topic\s*\d+Question\s*#(\d+)", full_text))
    questions = []
    for idx, match in enumerate(matches):
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(full_text)
        block = full_text[start:end].strip()
        number = int(match.group(1))
        body = block[len(match.group(0)) :].strip()

        lines = [line.strip() for line in body.splitlines() if line.strip()]
        question_lines: list[str] = []
        options: dict[str, str] = {}
        current_letter: str | None = None

        for line in lines:
            option_match = re.match(r"^([A-D])\.\s*(.*)", line)
            if option_match:
                current_letter = option_match.group(1)
                options[current_letter] = option_match.group(2).strip()
                continue

            if current_letter:
                options[current_letter] = f"{options[current_letter]} {line}".strip()
            else:
                question_lines.append(line)

        if len(options) == 4 and question_lines:
            questions.append(
                {
                    "number": number,
                    "question": " ".join(question_lines).strip(),
                    "options": options,
                }
            )

    deduped: dict[int, dict] = {}
    for item in questions:
        deduped[item["number"]] = item

    return [deduped[n] for n in sorted(deduped)]


def extract_answer_blocks() -> dict[int, str]:
    text = ANSWERS_PATH.read_text(errors="ignore")
    text = text.replace("\r\n", "\n")
    matches = list(re.finditer(r"(?m)^\s*(\d+)\]", text))
    blocks: dict[int, str] = {}
    for idx, match in enumerate(matches):
        number = int(match.group(1))
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        block = clean_spaces(text[start:end])
        blocks[number] = block
    return blocks


def detect_correct_letters(answer_block: str, options: dict[str, str]) -> list[str]:
    letters: set[str] = set()
    lines = [line.strip() for line in answer_block.splitlines() if line.strip()]
    head = "\n".join(lines[:10])

    direct_answer_letters: set[str] = set()
    for pattern in [
        r"(?i)\bAnswer\s*[:\-]?\s*([A-D])(?:\)|\.|\b)",
        r"(?i)\bCorrect answer\s*[:\-]?\s*([A-D])\b",
    ]:
        for letter in re.findall(pattern, head):
            direct_answer_letters.add(letter.upper())

    if direct_answer_letters:
        return sorted(direct_answer_letters)

    line_start_letters = {letter.upper() for letter in re.findall(r"(?mi)^\s*([A-D])\.\s", head)}
    if line_start_letters:
        return sorted(line_start_letters)

    normalized_block = normalize(answer_block)
    for letter, option_text in options.items():
        option_norm = normalize(option_text)
        if not option_norm:
            continue
        prefix = option_norm[:70]
        if len(prefix) >= 25 and prefix in normalized_block:
            letters.add(letter)

    return sorted(letters)


def build_records() -> list[dict]:
    questions = extract_pdf_questions()
    answer_blocks = extract_answer_blocks()

    records = []
    for question in questions:
        number = question["number"]
        answer_block = answer_blocks.get(number, "")
        correct_letters = detect_correct_letters(answer_block, question["options"])
        prompt = question["question"]
        multi = bool(re.search(r"choose\s+(two|three)", prompt, re.I))

        records.append(
            {
                "number": number,
                "question": prompt,
                "options": question["options"],
                "correctLetters": correct_letters,
                "multi": multi,
                "explanation": answer_block,
            }
        )
    return records


def render_html(records: list[dict]) -> str:
    data_json = json.dumps(records, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AWS SAA-C03 Quiz</title>
  <style>
    :root {{
      --bg: #f4efe7;
      --panel: #fffdf8;
      --ink: #1f2937;
      --muted: #6b7280;
      --accent: #c2410c;
      --accent-soft: #ffedd5;
      --good: #166534;
      --good-bg: #dcfce7;
      --bad: #991b1b;
      --bad-bg: #fee2e2;
      --border: #e5d6c3;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Avenir Next", "Segoe UI", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at top right, #fde68a 0, transparent 24%),
        radial-gradient(circle at top left, #fed7aa 0, transparent 28%),
        linear-gradient(180deg, #f8f3ec, #f3ede3 55%, #efe6d9);
    }}
    .wrap {{
      width: min(1100px, calc(100vw - 32px));
      margin: 24px auto 48px;
    }}
    .hero, .card {{
      background: rgba(255, 253, 248, 0.92);
      border: 1px solid var(--border);
      border-radius: 22px;
      box-shadow: 0 18px 50px rgba(86, 47, 14, 0.08);
      backdrop-filter: blur(6px);
    }}
    .hero {{
      padding: 24px;
      margin-bottom: 18px;
    }}
    h1 {{
      margin: 0 0 8px;
      font-size: clamp(28px, 4vw, 42px);
      line-height: 1.05;
    }}
    .sub {{
      margin: 0;
      color: var(--muted);
      font-size: 15px;
    }}
    .toolbar {{
      display: grid;
      grid-template-columns: 1fr 220px 140px;
      gap: 12px;
      margin-top: 18px;
    }}
    input, select, button {{
      border-radius: 14px;
      border: 1px solid var(--border);
      padding: 12px 14px;
      font: inherit;
    }}
    input, select {{
      background: #fff;
    }}
    button {{
      cursor: pointer;
      background: linear-gradient(135deg, #ea580c, #c2410c);
      color: white;
      border: none;
      font-weight: 700;
    }}
    .stats {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      margin: 18px 0;
    }}
    .pill {{
      padding: 8px 12px;
      border-radius: 999px;
      background: var(--accent-soft);
      color: #9a3412;
      font-size: 13px;
      font-weight: 700;
    }}
    .list {{
      display: grid;
      gap: 16px;
    }}
    .card {{
      padding: 20px;
    }}
    .qnum {{
      color: var(--accent);
      font-weight: 800;
      margin-bottom: 10px;
      font-size: 14px;
      text-transform: uppercase;
      letter-spacing: .08em;
    }}
    .question {{
      margin: 0 0 16px;
      line-height: 1.55;
      font-size: 17px;
    }}
    .options {{
      display: grid;
      gap: 10px;
      margin-bottom: 14px;
    }}
    .option {{
      display: flex;
      gap: 12px;
      align-items: flex-start;
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 12px 14px;
      background: #fff;
    }}
    .option.correct {{
      border-color: #86efac;
      background: var(--good-bg);
    }}
    .option.wrong {{
      border-color: #fca5a5;
      background: var(--bad-bg);
    }}
    .letter {{
      min-width: 24px;
      height: 24px;
      display: inline-grid;
      place-items: center;
      border-radius: 999px;
      background: #f3f4f6;
      font-size: 13px;
      font-weight: 800;
      margin-top: 2px;
    }}
    .meta {{
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
      margin-bottom: 12px;
    }}
    .tag {{
      font-size: 12px;
      font-weight: 800;
      color: var(--muted);
      background: #f3efe8;
      border-radius: 999px;
      padding: 6px 10px;
    }}
    .result {{
      display: none;
      margin-top: 12px;
      padding: 14px;
      border-radius: 16px;
      background: #f8fafc;
      border: 1px solid #dbe3ea;
      white-space: pre-wrap;
      line-height: 1.55;
    }}
    .result.show {{
      display: block;
    }}
    .result.good {{
      background: var(--good-bg);
      border-color: #86efac;
    }}
    .result.bad {{
      background: #fff7ed;
      border-color: #fdba74;
    }}
    .empty {{
      text-align: center;
      color: var(--muted);
      padding: 40px 16px;
    }}
    @media (max-width: 760px) {{
      .toolbar {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <h1>AWS SAA-C03 Practice Quiz</h1>
      <p class="sub">Built locally from your PDF questions and answer/explanation notes. Pick an option, then reveal the correct answer and explanation.</p>
      <div class="toolbar">
        <input id="search" type="search" placeholder="Search question text, topic, service, keyword...">
        <select id="filter">
          <option value="all">All questions</option>
          <option value="single">Single-answer only</option>
          <option value="multi">Choose-two/three only</option>
          <option value="withAnswers">Questions with detected answers</option>
        </select>
        <button id="shuffleBtn" type="button">Shuffle</button>
      </div>
      <div class="stats">
        <span class="pill" id="countPill"></span>
        <span class="pill" id="answeredPill">Checked: 0</span>
      </div>
    </section>
    <main id="app" class="list"></main>
  </div>
  <script>
    const allQuestions = {data_json};
    let rendered = [...allQuestions];
    let checkedCount = 0;

    function escapeHtml(value) {{
      return value
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('\"', '&quot;')
        .replaceAll(\"'\", '&#39;');
    }}

    function updateStats() {{
      document.getElementById('countPill').textContent = `Showing ${{rendered.length}} of ${{allQuestions.length}} questions`;
      document.getElementById('answeredPill').textContent = `Checked: ${{checkedCount}}`;
    }}

    function renderQuestions() {{
      const app = document.getElementById('app');
      if (!rendered.length) {{
        app.innerHTML = '<div class=\"card empty\">No questions matched this filter.</div>';
        updateStats();
        return;
      }}

      app.innerHTML = rendered.map((item) => {{
        const inputType = item.multi ? 'checkbox' : 'radio';
        const hint = item.multi ? 'Choose multiple answers' : 'Choose one answer';
        const optionsHtml = Object.entries(item.options).map(([letter, text]) => `
          <label class="option" data-letter="${{letter}}">
            <input type="${{inputType}}" name="q-${{item.number}}" value="${{letter}}">
            <span class="letter">${{letter}}</span>
            <span>${{escapeHtml(text)}}</span>
          </label>
        `).join('');

        return `
          <section class="card" data-number="${{item.number}}">
            <div class="qnum">Question ${{item.number}}</div>
            <p class="question">${{escapeHtml(item.question)}}</p>
            <div class="meta">
              <span class="tag">${{hint}}</span>
              <span class="tag">${{item.correctLetters.length ? 'Answer detected' : 'Answer not confidently detected'}}</span>
            </div>
            <div class="options">${{optionsHtml}}</div>
            <button type="button" class="check-btn">Check answer</button>
            <div class="result" id="result-${{item.number}}"></div>
          </section>
        `;
      }}).join('');

      app.querySelectorAll('.check-btn').forEach((button) => {{
        button.addEventListener('click', () => checkAnswer(button.closest('.card')));
      }});

      updateStats();
    }}

    function checkAnswer(card) {{
      const number = Number(card.dataset.number);
      const item = allQuestions.find((q) => q.number === number);
      const selected = [...card.querySelectorAll('input:checked')].map((input) => input.value).sort();
      const result = card.querySelector('.result');
      const labels = [...card.querySelectorAll('.option')];

      labels.forEach((label) => label.classList.remove('correct', 'wrong'));

      item.correctLetters.forEach((letter) => {{
        const label = card.querySelector(`.option[data-letter="${{letter}}"]`);
        if (label) label.classList.add('correct');
      }});

      selected.forEach((letter) => {{
        if (!item.correctLetters.includes(letter)) {{
          const label = card.querySelector(`.option[data-letter="${{letter}}"]`);
          if (label) label.classList.add('wrong');
        }}
      }});

      const isCorrect =
        item.correctLetters.length &&
        selected.length === item.correctLetters.length &&
        selected.every((letter, index) => letter === item.correctLetters[index]);

      const explanation = item.explanation || 'No explanation found in the answer file for this question.';
      const answerText = item.correctLetters.length
        ? `Correct answer: ${{item.correctLetters.join(', ')}}`
        : 'Correct answer: not confidently detected from the answer file';

      result.className = `result show ${{isCorrect ? 'good' : 'bad'}}`;
      result.textContent = `${{selected.length ? `Your selection: ${{selected.join(', ')}}\\n` : 'No option selected.\\n'}}${{answerText}}\\n\\n${{explanation}}`;
      checkedCount += 1;
      updateStats();
    }}

    function applyFilters() {{
      const searchValue = document.getElementById('search').value.trim().toLowerCase();
      const filterValue = document.getElementById('filter').value;

      rendered = allQuestions.filter((item) => {{
        const haystack = `${{item.number}} ${{item.question}} ${{Object.values(item.options).join(' ')}} ${{item.explanation}}`.toLowerCase();
        const matchesSearch = !searchValue || haystack.includes(searchValue);
        const matchesFilter =
          filterValue === 'all' ||
          (filterValue === 'single' && !item.multi) ||
          (filterValue === 'multi' && item.multi) ||
          (filterValue === 'withAnswers' && item.correctLetters.length);
        return matchesSearch && matchesFilter;
      }});

      renderQuestions();
    }}

    document.getElementById('search').addEventListener('input', applyFilters);
    document.getElementById('filter').addEventListener('change', applyFilters);
    document.getElementById('shuffleBtn').addEventListener('click', () => {{
      rendered = [...rendered].sort(() => Math.random() - 0.5);
      renderQuestions();
    }});

    renderQuestions();
  </script>
</body>
</html>
"""


def main() -> None:
    records = build_records()
    html = render_html(records)
    OUTPUT_PATH.write_text(html)
    detected = sum(1 for record in records if record["correctLetters"])
    print(f"Generated {OUTPUT_PATH}")
    print(f"Questions: {len(records)}")
    print(f"Detected answers: {detected}")


if __name__ == "__main__":
    main()
