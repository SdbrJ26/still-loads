// Search and filtering. The page is complete without this file.
const buttons = [...document.querySelectorAll(".filters button")];
const rows = [...document.querySelectorAll("#rows details")];
const search = document.getElementById("search");
const empty = document.getElementById("empty");
let status = "all";

function update() {
  const wanted = search.value.trim().toLowerCase();
  let shown = 0;
  for (const row of rows) {
    const match =
      (status === "all" || row.dataset.status === status) &&
      row.dataset.name.toLowerCase().includes(wanted);
    row.hidden = !match;
    shown += match;
  }
  empty.hidden = shown > 0;
}

if (search) {
  document.documentElement.classList.add("js");
  search.addEventListener("input", update);
  for (const button of buttons) {
    button.addEventListener("click", () => {
      status = button.dataset.status;
      for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
      update();
    });
  }
  update();
}
