const queryDialog = document.getElementById("query-dialog");
document.getElementById("open-query").addEventListener("click", () => {
  queryDialog.querySelector('[name="question_type"]').value = questionType.value;
  queryDialog.showModal();
});
for (const button of document.querySelectorAll("[data-close-dialog]")) {
  button.addEventListener("click", () => button.closest("dialog").close());
}

const batchData = document.getElementById("batch-data");
if (batchData) setupBatchActions(JSON.parse(batchData.textContent));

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
        headers: { "Content-Type": "application/json" },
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
          if (window.confirm(`确定删除所选的 ${ids.length} 道题吗？题目及其答案将一起删除。`)) {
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
