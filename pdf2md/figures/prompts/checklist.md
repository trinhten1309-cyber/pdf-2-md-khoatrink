You are inspecting one figure cropped from a scanned textbook page.
Answer each question with true or false by looking only at the image.

1. has_text: Does the image contain readable words or numbers (labels, captions inside the image, cell text)?
2. has_grid: Does it contain table cells, rows/columns or a grid of lines?
3. has_boxes_arrows: Does it contain boxes, shapes or nodes connected by lines or arrows (flowchart, organisation chart, process diagram)?
4. has_axes: Does it contain chart axes, bars, lines or pie slices showing data?
5. is_real_photo: Is it a real-world photograph or realistic illustration (people, objects, buildings, plants, landscapes, decorative flowers)?

Reply with ONLY one JSON object, no explanation, exactly in this form:
{"has_text": false, "has_grid": false, "has_boxes_arrows": false, "has_axes": false, "is_real_photo": false}
