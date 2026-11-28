// "Styling only through tokens" (CLAUDE.md): no literal colours, px sizes or fonts outside tokens.css.
// Allowed: tokens.css itself; 0/1px hairline math is expressed through tokens too.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const root = new URL("../src", import.meta.url).pathname;
const rules = [
  [/#[0-9a-fA-F]{3,8}\b/, "hex colour"],
  [/\brgba?\(/, "rgb() colour"],
  [/\b\d+(\.\d+)?px\b/, "px value"],
  [/font-family\s*:(?!\s*var\()/, "font-family"],
  [/\bsize=\{\d+\}/, "numeric icon size prop"],
];
const allowLine = /style-lint-allow/;
let problems = 0;
function walk(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(css|tsx|ts)$/.test(name) && !p.endsWith("tokens.css") && !p.endsWith("schema.d.ts")) check(p);
  }
}
// Breakpoints can't use custom properties; they are listed in tokens.css (--bp-*) and allowed in @media.
function stripComments(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " ")).replace(/^\s*\/\/.*$/gm, "");
}
function check(file) {
  const raw = readFileSync(file, "utf8").split("\n");
  stripComments(raw.join("\n")).split("\n").forEach((line, i) => {
    if (allowLine.test(raw[i]) || /^\s*@media/.test(line)) return;
    for (const [re, what] of rules) {
      if (re.test(line)) {
        problems++;
        console.log(`${relative(process.cwd(), file)}:${i + 1}: ${what}: ${line.trim().slice(0, 110)}`);
      }
    }
  });
}
walk(root);
if (problems) { console.log(`\n${problems} styling problem(s). Use tokens from src/styles/tokens.css.`); process.exit(1); }
console.log("styles: OK (tokens only)");
