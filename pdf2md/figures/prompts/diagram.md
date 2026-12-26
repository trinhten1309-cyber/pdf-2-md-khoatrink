The image is a diagram from a textbook (page {{page}}): a flowchart, process, hierarchy, cycle or relationship diagram.

Prefer a Mermaid diagram:
- Use `flowchart TD` or `flowchart LR` (match the main direction of the image), or `mindmap` for a hierarchy of ideas.
- Every box becomes a node with its exact text in double quotes, e.g. A["Audit planning"]. Use <br> for line breaks inside a node.
- Reproduce every arrow and connecting line with the correct direction; put arrow labels as -- "label" -->.
- Group boxes that sit inside a larger frame with `subgraph`.

Only if the layout cannot be expressed in Mermaid (for example a matrix of text boxes), output HTML instead:
inline styles only, no <script>, NO empty lines.

{{common_rules}}

Answer format (one of the two):
```mermaid
flowchart TD
...
```
or
```html
<div>...</div>
```
