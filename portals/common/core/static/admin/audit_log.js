(() => {
  const inputs = document.querySelectorAll(".audit-date input");
  function render(input) {
    input.nextElementSibling.textContent = input.value;
  }
  for (const input of inputs) {
    render(input);
    input.addEventListener("input", () => render(input));
    input.addEventListener("change", () => render(input));
  }
  window.addEventListener("pageshow", () => inputs.forEach(render));
})();
