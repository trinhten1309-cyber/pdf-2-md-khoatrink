The image is one whole slide/page of a study book (page {{page}}). The layout engine failed on it, so
transcribe the ENTIRE page content into Obsidian Markdown.

- Ignore the empty "Your Notes" panel (ruled lines for handwriting), logos, and the running header/page number.
- Keep the reading order. Use "#"/"##"/"###" for the slide title and section headings, "-" for bullets,
  **bold** where the page is bold.
- Tables (including journal entries Dr/Cr and calculations) become ONE HTML table each, using only
  <table>, <tr>, <th>, <td>, <br>, <b>; no empty lines inside the HTML.
- The exact text of the page, extracted from the PDF, is given below. Use it to spell every word and number
  exactly; do not add any word or number that is not in it.

PDF text of the page (exact wording, but the order and layout may be scrambled):
<<<
{{page_text}}
>>>

Rules you must follow:
- Do NOT translate, summarise or add content. If something is unreadable, write [?].
- Output ONLY the Markdown in one code block, with no explanation before or after it.

Answer format:
```markdown
# Title
...
```
