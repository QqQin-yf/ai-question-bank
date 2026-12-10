const jsonHeaders = { "Content-Type": "application/json" };
const csrfToken = document.querySelector('meta[name="csrf-token"]');
if (csrfToken) jsonHeaders["X-CSRF-Token"] = csrfToken.content;

const queryDialog = document.getElementById("query-dialog");
document.getElementById("open-query").addEventListener("click", () => {
  if (questionType) queryDialog.querySelector('[name="question_type"]').value = questionType.value;
  queryDialog.showModal();
});
for (const button of document.querySelectorAll("[data-close-dialog]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}

const batchData = document.getElementById("batch-data");
if (batchData) setupBatchActions(JSON.parse(batchData.textContent));

const candidateForm = document.getElementById("candidate-form");
if (candidateForm) setupCandidateForm(candidateForm);

function setupCandidateForm(form) {
  const preview = document.getElementById("candidate-preview");
  const status = document.getElementById("candidate-status");
  const error = document.getElementById("candidate-error");
  const buttons = form.querySelectorAll('button[type="submit"]');
  let candidate;

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (buttons[0].disabled) return;
    const sample = Boolean(event.submitter?.hasAttribute("data-sample"));
    const data = sample ? { sample } : Object.fromEntries(new FormData(form));
    for (const button of buttons) button.disabled = true;
    candidate = undefined;
    preview.hidden = error.hidden = true;
    status.textContent = sample ? "正在载入示例题…" : "正在生成候选题…";
    try {
      const response = await fetch(form.dataset.url, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(data),
      });
      const result = await response.json();
      if (!response.ok) {
        error.textContent = result.error;
        error.hidden = false;
        status.textContent = "";
        return;
      }
      candidate = result.candidate;
      document.getElementById("candidate-stem").textContent = candidate.stem;
      document.getElementById("candidate-options").replaceChildren(...candidate.options.map((option, index) => {
        const item = document.createElement("li");
        item.textContent = index === candidate.correct_position ? `${option}（正确答案）` : option;
        return item;
      }));
      document.getElementById("candidate-explanation").textContent = `解析：${candidate.explanation}`;
      status.textContent = result.sample ? "已载入固定示例题。" : "候选题已生成，请核对后采用。";
      preview.hidden = false;
    } catch {
      status.textContent = "";
      error.textContent = "候选题载入失败，请重试。";
      error.hidden = false;
    } finally {
      for (const button of buttons) button.disabled = false;
    }
  });

  document.getElementById("use-candidate").addEventListener("click", () => {
    const entry = document.getElementById("question-form").elements;
    questionType.value = "single_choice";
    questionType.dispatchEvent(new Event("change"));
    entry.namedItem("stem").value = candidate.stem;
    entry.namedItem("difficulty").value = candidate.difficulty;
    entry.namedItem("knowledge_points").value = candidate.knowledge_point;
    for (const [index, option] of candidate.options.entries()) {
      entry.namedItem(`option_${index}`).value = option;
    }
    entry.namedItem("correct_position").value = String(candidate.correct_position);
    entry.namedItem("stem").focus();
    status.textContent = "已填入录题表单，检查后点击「保存题目」。";
  });
}

const explanationDialog = document.getElementById("explanation-dialog");
if (explanationDialog) {
  const form = document.getElementById("explanation-form");
  const status = document.getElementById("explanation-status");
  const output = document.getElementById("explanation-result");
  const submit = form.querySelector('button[type="submit"]');
  let active;

  for (const button of document.querySelectorAll("[data-explain]")) {
    button.addEventListener("click", () => {
      form.dataset.url = button.dataset.explain;
      form.reset();
      output.textContent = status.textContent = "";
      document.getElementById("explanation-stem").textContent = button.closest("article").querySelector("h3").textContent;
      explanationDialog.showModal();
    });
  }
  explanationDialog.addEventListener("close", () => active?.abort());
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (submit.disabled) return;
    const controller = active = new AbortController();
    submit.disabled = true;
    status.textContent = "正在载入讲解…";
    output.textContent = "";
    try {
      const response = await fetch(form.dataset.url, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(Object.fromEntries(new FormData(form))),
        signal: controller.signal,
      });
      const result = await response.json();
      if (controller.signal.aborted) return;
      status.textContent = response.ok ? (result.local ? "本地提示与参考答案" : "AI 讲解") : result.error;
      if (response.ok) output.textContent = result.text;
    } catch {
      if (!controller.signal.aborted) status.textContent = "讲解载入失败，请重试。";
    } finally {
      submit.disabled = false;
      active = undefined;
    }
  });
}

function setupBatchActions(data) {
  const dialog = document.getElementById("batch-dialog");
  const form = document.getElementById("batch-form");
  const rows = document.getElementById("batch-rows");
  const addRow = document.getElementById("add-batch-row");
  const pageError = document.getElementById("batch-error");
  const formError = document.getElementById("batch-form-error");
  const status = document.getElementById("batch-status");
  const actions = { add: "添加", edit: "修改", delete: "删除" };
  let currentGroup;
  let currentOperation;
  let submitting = false;

  const pageUrl = new URL(location.href);
  const completed = pageUrl.searchParams.get("batch");
  const count = Number(pageUrl.searchParams.get("count"));
  if (Object.hasOwn(actions, completed) && count > 0 && count <= 100) {
    status.textContent = `已${actions[completed]} ${count} 道题。`;
    status.hidden = false;
    pageUrl.searchParams.delete("batch");
    pageUrl.searchParams.delete("count");
    history.replaceState(null, "", pageUrl);
    status.scrollIntoView({ block: "nearest" });
  }

  function selected(group) {
    return Array.from(group.querySelectorAll("[data-select-question]:checked"), box => box.value);
  }

  function showError(element, message) {
    element.textContent = message;
    element.hidden = !message;
    if (message) element.scrollIntoView({ block: "nearest" });
  }

  async function submit(operation, group, items, errorElement) {
    if (submitting) return;
    submitting = true;
    showError(errorElement, "");
    status.hidden = true;
    try {
      const response = await fetch(data.url, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify({ operation, type: group.dataset.kind, items }),
      });
      const result = await response.json();
      if (!response.ok) {
        showError(errorElement, `批量${actions[operation]}失败。${result.error}`);
        return;
      }
      const url = new URL(location.href);
      for (const key of ["saved", "deleted"]) url.searchParams.delete(key);
      url.searchParams.set("question_type", questionType.value);
      url.searchParams.set("group", group.dataset.kind);
      url.searchParams.set("batch", operation);
      url.searchParams.set("count", result.count);
      location.assign(url);
    } catch {
      showError(errorElement, `无法确认批量${actions[operation]}结果，请查看题目列表。`);
    } finally {
      submitting = false;
    }
  }

  function field(parent, text, type, value = "") {
    const label = document.createElement("label");
    const input = document.createElement(type === "textarea" ? "textarea" : "input");
    if (type !== "textarea") input.type = type;
    input.value = value;
    label.append(text, input);
    parent.append(label);
    return input;
  }

  function appendRow(question, id) {
    const kind = currentGroup.dataset.kind;
    const entry = document.createElement("fieldset");
    const rowNumber = rows.children.length + 1;
    const legend = document.createElement("legend");
    legend.textContent = question ? `题目 #${id}` : `第 ${rowNumber} 题`;
    entry.append(legend);
    if (question) entry.dataset.id = id;
    const stem = field(entry, "题干", "textarea", question?.stem);
    stem.className = "batch-stem";
    stem.required = true;
    const difficulty = document.getElementById("question-difficulty").cloneNode(true);
    difficulty.removeAttribute("id");
    difficulty.removeAttribute("name");
    difficulty.className = "batch-difficulty";
    difficulty.value = question?.difficulty ?? "";
    const difficultyLabel = document.createElement("label");
    difficultyLabel.append("难度", difficulty);
    entry.append(difficultyLabel);
    const knowledgePoints = field(entry, "知识点（可选，多个用逗号分隔）", "text", question?.knowledge_points.join("，"));
    knowledgePoints.className = "batch-knowledge-points";

    if (kind === "fill_blank") {
      const answer = field(entry, "参考答案", "text", question?.options[0]?.content);
      answer.className = "batch-option";
      answer.required = true;
    } else {
      const contents = kind === "true_false" ? ["正确", "错误"] : question?.options.map(option => option.content) ?? ["", "", "", ""];
      for (const [position, content] of contents.entries()) {
        const line = document.createElement("div");
        if (kind !== "true_false") {
          const input = field(line, `选项 ${position + 1}`, "text", content);
          input.className = "batch-option";
          input.required = true;
        }
        const correct = field(line, kind === "true_false" ? content : "正确答案", kind === "multiple_choice" ? "checkbox" : "radio", position);
        correct.name = `correct-${rowNumber}`;
        correct.className = "batch-correct";
        correct.required = kind !== "multiple_choice";
        correct.checked = Boolean(question?.options[position]?.is_correct);
        entry.append(line);
      }
    }
    rows.append(entry);
  }

  addRow.addEventListener("click", () => {
    if (rows.children.length < 100) appendRow();
    addRow.disabled = rows.children.length >= 100;
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    const items = Array.from(rows.children, entry => {
      const positions = Array.from(entry.querySelectorAll(".batch-correct:checked"), input => Number(input.value));
      return {
        id: entry.dataset.id,
        stem: entry.querySelector(".batch-stem").value,
        difficulty: entry.querySelector(".batch-difficulty").value,
        knowledge_points: entry.querySelector(".batch-knowledge-points").value.split(/[,，]/),
        options: Array.from(entry.querySelectorAll(".batch-option"), input => input.value),
        correct_position: currentGroup.dataset.kind === "multiple_choice" ? positions : positions[0],
      };
    });
    submit(currentOperation, currentGroup, items, formError);
  });

  for (const group of document.querySelectorAll("[data-kind]")) {
    group.addEventListener("change", () => {
      for (const button of group.querySelectorAll('[data-operation="edit"], [data-operation="delete"]')) {
        button.disabled = !selected(group).length;
      }
    });
    for (const button of group.querySelectorAll("[data-operation]")) {
      button.addEventListener("click", () => {
        const operation = button.dataset.operation;
        const ids = selected(group);
        showError(pageError, "");
        if (operation !== "add" && ids.length > 100) {
          showError(pageError, "每批最多处理 100 道题。");
          return;
        }
        if (operation === "delete") {
          if (window.confirm(`确定删除所选的 ${ids.length} 道题吗？题目、答案及知识点关联将一起删除。`)) {
            submit(operation, group, ids.map(id => ({ id })), pageError);
          }
          return;
        }
        currentGroup = group;
        currentOperation = operation;
        document.getElementById("batch-title").textContent = `批量${actions[operation]} · ${data.types[group.dataset.kind]}`;
        rows.replaceChildren();
        showError(formError, "");
        addRow.hidden = operation !== "add";
        addRow.disabled = false;
        if (operation === "add") appendRow();
        else ids.forEach(id => appendRow(data.questions[id], id));
        dialog.showModal();
      });
    }
  }
}
