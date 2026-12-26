// Kiểm tra LaTeX bằng KaTeX. Đầu vào (stdin): {"tex": "..."}; exit 0 nếu hợp lệ.
// Cần: npm i -g katex, hoặc npm i katex trong thư mục PDF2MD_NODE_DIR (validate.py đặt NODE_PATH).
const katex = require("katex");
let data = "";
process.stdin.on("data", (c) => (data += c));
process.stdin.on("end", () => {
  try {
    const { tex } = JSON.parse(data);
    katex.renderToString(tex, { displayMode: true, throwOnError: true, strict: "ignore" });
    process.exit(0);
  } catch (e) {
    process.stdout.write(String(e.message || e));
    process.exit(1);
  }
});
