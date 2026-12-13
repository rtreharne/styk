// A scientific calculator for calculation questions. Nothing is sent anywhere: it never leaves the page,
// and it evaluates with its own small parser, never eval or Function.
(() => {
  "use strict";

  const FUNCTIONS = {
    sin: "sin", cos: "cos", tan: "tan", asin: "asin", acos: "acos", atan: "atan",
    ln: "ln", log: "log", sqrt: "sqrt", exp: "exp", abs: "abs",
  };
  const CONSTANTS = { pi: Math.PI, e: Math.E };

  class Problem extends Error {}

  // "×", "÷", "−", "π", "√" and "sin⁻¹" are what the keys write; the parser reads plain words.
  const normalise = (text) => text
    .replace(/sin⁻¹/g, "asin").replace(/cos⁻¹/g, "acos").replace(/tan⁻¹/g, "atan")
    .replace(/×/g, "*").replace(/÷/g, "/").replace(/[−–]/g, "-").replace(/π/g, "pi").replace(/√/g, "sqrt")
    .replace(/²/g, "^2");

  const tokenise = (text) => {
    const tokens = [];
    const pattern = /\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|([A-Za-z]+)|(.))/gy;
    let match;
    while (pattern.lastIndex < text.length && (match = pattern.exec(text))) {
      if (match[1] !== undefined) tokens.push({ type: "number", value: Number(match[1]) });
      else if (match[2] !== undefined) tokens.push({ type: "word", value: match[2].toLowerCase() });
      else if ("+-*/^()".includes(match[3])) tokens.push({ type: "symbol", value: match[3] });
      else throw new Problem("Cannot read “" + match[3] + "”");
    }
    return tokens;
  };

  // Angles: exact answers at the quarter turns, so sin 180° is 0 and not 1.2×10⁻¹⁶.
  const trig = (name, x, degrees) => {
    if (degrees) {
      const turn = ((x % 360) + 360) % 360;
      if (turn % 90 === 0) {
        const quarter = turn / 90;
        if (name === "sin") return [0, 1, 0, -1][quarter];
        if (name === "cos") return [1, 0, -1, 0][quarter];
        if (quarter % 2 === 1) throw new Problem("tan is undefined here");
        return 0;
      }
      x = (x * Math.PI) / 180;
    }
    return Math[name](x);
  };

  const apply = (name, x, degrees, previous) => {
    switch (FUNCTIONS[name]) {
      case "sin": case "cos": case "tan": return trig(name, x, degrees);
      case "asin": case "acos": case "atan": {
        if (name !== "atan" && Math.abs(x) > 1) throw new Problem("Not a real number");
        const result = Math[name](x);
        return degrees ? (result * 180) / Math.PI : result;
      }
      case "ln": if (x <= 0) throw new Problem("Not a real number"); return Math.log(x);
      case "log": if (x <= 0) throw new Problem("Not a real number"); return Math.log10(x);
      case "sqrt": if (x < 0) throw new Problem("Not a real number"); return Math.sqrt(x);
      case "exp": return Math.exp(x);
      case "abs": return Math.abs(x);
      default: throw new Problem("Unknown function " + name);
    }
  };

  // expression = term (("+" | "-") term)*; term = unary (("*" | "/" | nothing) unary)*;
  // unary = ("-" | "+") unary | power; power = primary ("^" signed power)?
  const evaluate = (text, { degrees = true, previous = 0 } = {}) => {
    const tokens = tokenise(normalise(text));
    if (!tokens.length) throw new Problem("Nothing to work out");
    let at = 0;
    const peek = () => tokens[at];
    const isSymbol = (token, ...values) => token && token.type === "symbol" && values.includes(token.value);

    const startsPrimary = (token) =>
      token && (token.type === "number" || token.type === "word" || isSymbol(token, "("));

    const primary = () => {
      const token = tokens[at++];
      if (!token) throw new Problem("The sum is unfinished");
      if (token.type === "number") return token.value;
      if (isSymbol(token, "(")) {
        const inside = expression();
        if (isSymbol(peek(), ")")) at++;   // A missing closing bracket at the end is closed for you.
        return inside;
      }
      if (token.type === "word") {
        if (token.value in CONSTANTS) return CONSTANTS[token.value];
        if (token.value === "ans") return previous;
        if (token.value in FUNCTIONS) {
          let argument;
          if (isSymbol(peek(), "(")) {
            at++;
            argument = expression();
            if (isSymbol(peek(), ")")) at++;
          } else {
            argument = power();
          }
          return apply(token.value, argument, degrees, previous);
        }
        throw new Problem("Cannot read “" + token.value + "”");
      }
      throw new Problem("Unexpected “" + token.value + "”");
    };

    const power = () => {
      const base = primary();
      if (isSymbol(peek(), "^")) {
        at++;
        let sign = 1;
        while (isSymbol(peek(), "-", "+")) sign *= tokens[at++].value === "-" ? -1 : 1;
        return Math.pow(base, sign * power());
      }
      return base;
    };

    const unary = () => {
      if (isSymbol(peek(), "-")) { at++; return -unary(); }
      if (isSymbol(peek(), "+")) { at++; return unary(); }
      return power();
    };

    const term = () => {
      let value = unary();
      for (;;) {
        const token = peek();
        if (isSymbol(token, "*")) { at++; value *= unary(); }
        else if (isSymbol(token, "/")) { at++; value /= unary(); }
        else if (startsPrimary(token)) value *= unary();   // 2π, 3(4+1), 5sin(30)
        else return value;
      }
    };

    const expression = () => {
      let value = term();
      for (;;) {
        const token = peek();
        if (isSymbol(token, "+")) { at++; value += term(); }
        else if (isSymbol(token, "-")) { at++; value -= term(); }
        else return value;
      }
    };

    const value = expression();
    if (at < tokens.length) throw new Problem(isSymbol(peek(), ")") ? "Too many closing brackets" : "Unexpected “" + peek().value + "”");
    if (Number.isNaN(value)) throw new Problem("Not a real number");
    if (!Number.isFinite(value)) throw new Problem(Math.abs(value) === Infinity && /\//.test(text) ? "Cannot divide by zero" : "Too large");
    return value;
  };

  // Ten significant figures, in standard form outside 10⁻⁴ to 10¹⁰.
  const present = (value) => {
    if (value === 0) return { plain: "0" };
    const [mantissa, power] = value.toExponential(9).split("e");
    const exponent = Number(power);
    if (exponent >= -4 && exponent < 10) return { plain: String(Number(value.toPrecision(10))) };
    return { mantissa: String(Number(mantissa)), exponent };
  };

  const root = document.querySelector("[data-calculator]");
  if (!root) {
    window.styk = Object.assign(window.styk || {}, { calculate: evaluate, present, Problem });
    return;
  }

  const field = root.querySelector("[data-calc-input]");
  const out = root.querySelector("[data-calc-out]");
  const panel = root.querySelector("[data-calc-panel]");
  const toggle = root.querySelector("[data-calc-toggle]");
  const modeButton = root.querySelector("[data-calc-mode]");
  const closer = root.querySelector("[data-calc-close]");
  // Beside the page, not inside it, so that on a phone the page behind can be switched off while it is open.
  document.body.append(root);
  const phone = window.matchMedia("(max-width: 40rem), (max-height: 30rem)");
  const behind = () => [...document.body.children].filter((element) => element !== root && element.tagName !== "SCRIPT");
  const log = root.querySelector("[data-calc-log]");
  const saved = (() => { try { return JSON.parse(sessionStorage.getItem("styk.calculator")) || {}; } catch { return {}; } })();
  const state = { open: Boolean(saved.open), degrees: saved.degrees !== false, previous: saved.previous || 0, history: saved.history || [], text: saved.text || "" };
  const keep = () => { try { sessionStorage.setItem("styk.calculator", JSON.stringify(state)); } catch { /* Private browsing: nothing to keep. */ } };

  const show = (value) => {
    out.replaceChildren();
    const shown = present(value);
    const spoken = document.createElement("span");
    spoken.className = "unseen";
    const seen = document.createElement("span");
    seen.setAttribute("aria-hidden", "true");
    if (shown.plain !== undefined) {
      seen.textContent = shown.plain;
      spoken.textContent = shown.plain;
    } else {
      seen.append(shown.mantissa + "×10");
      const sup = document.createElement("sup");
      sup.textContent = String(shown.exponent);
      seen.append(sup);
      spoken.textContent = shown.mantissa + " times 10 to the power " + shown.exponent;
    }
    out.append(seen, spoken);
    out.classList.remove("problem");
  };

  const fail = (message) => {
    out.replaceChildren(message);
    out.classList.add("problem");
  };

  const textOf = (value) => {
    const shown = present(value);
    return shown.plain !== undefined ? shown.plain : shown.mantissa + "×10^" + shown.exponent;
  };

  const drawLog = () => {
    log.replaceChildren();
    for (const line of state.history) {
      const item = document.createElement("li");
      const sum = document.createElement("span");
      sum.textContent = line.text + " =";
      const use = document.createElement("button");
      use.type = "button";
      use.className = "linklike";
      use.textContent = textOf(line.value);
      use.setAttribute("aria-label", "Use " + textOf(line.value).replace("×10^", " times 10 to the power "));
      use.addEventListener("click", () => insert(textOf(line.value)));
      item.append(sum, use);
      log.append(item);
    }
    log.hidden = !state.history.length;
  };

  const insert = (text) => {
    const start = field.selectionStart ?? field.value.length;
    const end = field.selectionEnd ?? field.value.length;
    field.setRangeText(text, start, end, "end");
    state.text = field.value;
    keep();
    field.focus({ preventScroll: true });
  };

  const equals = () => {
    const text = field.value.trim();
    if (!text) return;
    try {
      const value = evaluate(text, { degrees: state.degrees, previous: state.previous });
      state.previous = value;
      state.history = [{ text, value }, ...state.history].slice(0, 5);
      show(value);
      drawLog();
      field.value = "";
      state.text = "";
    } catch (error) {
      if (!(error instanceof Problem)) throw error;
      fail(error.message);
    }
    keep();
  };

  const mode = () => {
    modeButton.textContent = state.degrees ? "DEG" : "RAD";
    modeButton.setAttribute("aria-label", "Angles are in " + (state.degrees ? "degrees" : "radians") + ". Press to change.");
  };

  const open = (wanted, focus) => {
    state.open = wanted;
    panel.hidden = !wanted;
    toggle.setAttribute("aria-expanded", String(wanted));
    document.body.classList.toggle("calculator-open", wanted);
    // Full screen on a phone: nothing behind it can be reached.
    for (const element of behind()) element.inert = wanted && phone.matches;
    if (wanted && focus) field.focus({ preventScroll: true });
    if (!wanted && focus) toggle.focus({ preventScroll: true });
    keep();
  };

  root.addEventListener("click", (event) => {
    const key = event.target.closest("[data-key]");
    if (!key) return;
    const action = key.dataset.key;
    if (action === "=") equals();
    else if (action === "clear") { field.value = ""; state.text = ""; out.replaceChildren(); out.classList.remove("problem"); keep(); field.focus({ preventScroll: true }); }
    else if (action === "delete") {
      const start = field.selectionStart ?? field.value.length;
      const end = field.selectionEnd ?? field.value.length;
      if (start === end && start > 0) field.setRangeText("", start - 1, end, "end");
      else field.setRangeText("", start, end, "end");
      state.text = field.value;
      keep();
      field.focus({ preventScroll: true });
    } else if (action === "mode") { state.degrees = !state.degrees; mode(); keep(); }
    else insert(action);
  });

  field.addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); equals(); }
  });
  root.addEventListener("keydown", (event) => { if (event.key === "Escape" && state.open) open(false, true); });
  field.addEventListener("input", () => { state.text = field.value; keep(); });
  // Typing in the calculator is not copying the question: keep these away from the integrity listeners.
  for (const type of ["copy", "cut", "paste", "drop"]) root.addEventListener(type, (event) => event.stopPropagation());
  toggle.addEventListener("click", () => open(!state.open, true));
  closer.addEventListener("click", () => open(false, true));
  phone.addEventListener("change", () => open(state.open, false));

  field.value = state.text;
  mode();
  drawLog();
  if (state.history.length) show(state.history[0].value);
  open(state.open, false);
  document.body.classList.add("has-calculator");
})();
