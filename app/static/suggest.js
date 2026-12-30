// 자동 완성. 이름을 치면 비슷한 제품을 아래에 띄운다. 이 파일이 없어도 "치약 검색" 버튼은 그대로 동작한다.
// 위쪽 검색 칸은 제품 화면을 열고, 비교 화면의 칸(data-link)은 고른 제품을 넣은 비교 화면을 연다.
for (const form of document.querySelectorAll(".find")) {
  const input = form.querySelector("input[type=text]");
  const box = form.querySelector(".names");
  let timer, request, picked = -1;

  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", box.id);
  input.setAttribute("aria-expanded", "false");

  function close() {
    clearTimeout(timer);
    request?.abort();
    box.hidden = true;
    pick(-1);
    input.setAttribute("aria-expanded", "false");
  }

  // 방향키로 고른 줄을 표시한다. -1이면 아무것도 고르지 않은 상태다.
  function pick(at) {
    picked = at;
    [...box.querySelectorAll("a")].forEach((link, i) => link.setAttribute("aria-selected", i === at));
    const link = box.querySelectorAll("a")[at];
    if (link) {
      input.setAttribute("aria-activedescendant", link.id);
      link.scrollIntoView({ block: "nearest" });
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  function element(tag, text) {
    const made = document.createElement(tag);
    made.textContent = text; // innerHTML을 쓰지 않아 이름에 태그가 있어도 글자로만 보인다.
    return made;
  }

  function show(items) {
    box.replaceChildren(...items.map((item, i) => {
      const link = element("a", "");
      link.id = `${box.id}-${i}`;
      link.href = form.dataset.link ? form.dataset.link + encodeURIComponent(item.key) : item.url;
      link.tabIndex = -1;
      link.setAttribute("role", "option");
      link.append(element("strong", item.name), element("span", item.about + (item.in_ai ? " (AI 답변에 나온 제품)" : "")));
      return link;
    }));
    if (!items.length) box.append(element("p", "비슷한 이름이 없어요. 포장에 적힌 이름을 넣어 보세요."));
    box.hidden = false;
    box.scrollTop = 0;
    pick(-1);
    input.setAttribute("aria-expanded", "true");
  }

  async function load() {
    request?.abort(); // 먼저 보낸 요청이 늦게 도착해 새 목록을 덮지 않게 한다.
    request = new AbortController();
    const signal = request.signal;
    try {
      const response = await fetch("/suggest", { method: "POST", body: new URLSearchParams({ q: input.value }), signal });
      if (!response.ok) return close();
      const items = await response.json();
      if (!signal.aborted) show(items);
    } catch (error) {
      if (error.name !== "AbortError") close(); // 연결이 끊겨도 버튼으로는 검색할 수 있다.
    }
  }

  // input은 한글을 조합하는 중에도 글자가 바뀔 때마다 일어난다.
  input.addEventListener("input", () => {
    clearTimeout(timer);
    if (!input.value.trim()) return close();
    timer = setTimeout(load, 120); // 빨리 칠 때는 멈춘 뒤 한 번만 묻는다.
  });

  input.addEventListener("keydown", (event) => {
    if (event.isComposing || box.hidden) return; // 조합을 끝내는 키는 넘긴다.
    const links = box.querySelectorAll("a");
    if (event.key === "Escape") {
      close();
    } else if (links.length && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      pick(picked < 0 && step < 0 ? links.length - 1 : (picked + step + links.length) % links.length);
    } else if (event.key === "Enter" && links[picked]) {
      event.preventDefault();
      links[picked].click();
    }
  });

  box.addEventListener("mousedown", (event) => event.preventDefault()); // 누르는 동안 칸이 닫히지 않게 한다.
  input.addEventListener("blur", close);
  form.addEventListener("submit", close);
}
